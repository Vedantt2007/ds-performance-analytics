"""Auth, exam engine, marks/attendance audit, and risk analytics verification tests."""

from pathlib import Path

import pytest
from sqlalchemy import func, select

from analytics import (
    compute_student_sgpa_table,
    evaluate_student_risks,
    get_performance_records_df,
    get_student_directory_df,
)
from database.connection import dispose_engines, get_session, init_db
from database.seed import DEFAULT_DEMO_PASSWORD, seed_database
from models import AuditLog, Division, Enrollment, ExamScheme, Semester, Student, Subject
from repositories.audit_repo import list_audit_logs
from services.auth_service import authenticate_user, is_authorized
from services.exam_engine import compute_sgpa, compute_subject_result, load_grading_scale
from services.marks_attendance_service import update_enrollment_mark, upsert_monthly_attendance
from services.student_management_service import assign_division_to_students, assign_semester_and_subjects


@pytest.fixture()
def seeded_db(tmp_path: Path) -> str:
    url = f"sqlite:///{tmp_path / 'test_phase3.db'}"
    init_db(url_override=url)
    with get_session(url_override=url) as session:
        seed_database(session)
    yield url
    dispose_engines()


def test_authentication_and_rbac_all_roles(seeded_db: str) -> None:
    """All four seeded roles authenticate via bcrypt and invalid credentials fail."""
    with get_session(url_override=seeded_db) as session:
        for identifier, expected_role in [
            ("admin", "Admin"),
            ("hod_ds", "HOD"),
            ("fac_patil", "Faculty"),
            ("25107001", "Student"),
            ("25107135@apsit.edu.in", "Student"),
        ]:
            ok, ctx = authenticate_user(session, identifier, DEFAULT_DEMO_PASSWORD)
            assert ok, f"Failed login for {identifier}: {ctx}"
            assert isinstance(ctx, dict)
            assert ctx["role"] == expected_role
            assert is_authorized(ctx, [expected_role])
            assert not is_authorized(ctx, ["NonExistentRole"])

        bad_ok, bad_msg = authenticate_user(session, "25107001", "WrongPass123")
        assert not bad_ok
        assert "Invalid" in str(bad_msg)


def test_exam_engine_configurable_rules(seeded_db: str) -> None:
    """Verify configurable IA rules and component-level pass criteria."""
    with get_session(url_override=seeded_db) as session:
        scale = load_grading_scale(session)
        scheme_avg = session.scalar(
            select(ExamScheme).where(ExamScheme.scheme_name == "MU_THEORY_100_LAB_50")
        )
        assert scheme_avg is not None

        res_pass = compute_subject_result(
            scheme_avg, scale, ia1=16, ia2=18, ese=60, tw=20, pr_or=21
        )
        assert res_pass["result_status"] == "PASS"
        assert float(res_pass["ia_final"]) == 17.0
        assert res_pass["grade_letter"] in ("O", "A", "B")

        res_kt = compute_subject_result(
            scheme_avg, scale, ia1=18, ia2=18, ese=24, tw=22, pr_or=22
        )
        assert res_kt["result_status"] == "FAIL_KT"
        assert res_kt["grade_letter"] == "F"
        assert float(res_kt["grade_point"]) == 0.0

        assert compute_sgpa([(4, 9.0), (3, 8.0), (2, 10.0)]) == 8.89


def test_analytics_risk_and_audited_updates(seeded_db: str) -> None:
    """Verify empty initial academics, admin assignment, and audited marks/attendance writes."""
    with get_session(url_override=seeded_db) as session:
        dir_df = get_student_directory_df(session)
        assert len(dir_df) == 126
        assert (dir_df["Division"] == "Unassigned").all()
        assert dir_df["CGPA"].isna().all()
        assert dir_df["Attendance %"].isna().all()

        # Assign 1 student to A1 and Sem 3 DSC303, then enter real marks & attendance
        ok_adm, adm_ctx = authenticate_user(session, "admin", DEFAULT_DEMO_PASSWORD)
        ok_fac, fac_ctx = authenticate_user(session, "fac_patil", DEFAULT_DEMO_PASSWORD)
        assert ok_adm and ok_fac and isinstance(adm_ctx, dict) and isinstance(fac_ctx, dict)

        stu = session.scalar(select(Student).where(Student.student_uid == "25107001"))
        sem3 = session.scalar(select(Semester).where(Semester.sem_number == 3))
        div_a1 = session.scalar(
            select(Division).where(
                Division.academic_year_id == sem3.academic_year_id, Division.division_code == "A1"
            )
        )
        sub_303 = session.scalar(
            select(Subject).where(Subject.semester_id == sem3.id, Subject.subject_code == "DSC303")
        )
        assert stu and sem3 and div_a1 and sub_303

        assign_division_to_students(
            session,
            student_ids=[stu.id],
            division_id=div_a1.id,
            actor_user_id=adm_ctx["user_id"],
            auto_assign_roll_numbers=True,
        )
        assign_semester_and_subjects(
            session,
            student_ids=[stu.id],
            semester_id=sem3.id,
            subject_ids=[sub_303.id],
            actor_user_id=adm_ctx["user_id"],
        )

        enr = session.scalar(
            select(Enrollment).where(Enrollment.student_id == stu.id, Enrollment.subject_id == sub_303.id)
        )
        assert enr is not None

        before_audits = session.scalar(select(func.count(AuditLog.id))) or 0
        updated_mark = update_enrollment_mark(
            session,
            enrollment_id=enr.id,
            actor_user_id=fac_ctx["user_id"],
            ia1=19.0,
            ia2=19.0,
            ese=72.0,
            tw=23.0,
            pr_or=23.0,
            reason="Verified unit test update",
        )
        assert updated_mark.result_status == "PASS"

        upsert_monthly_attendance(
            session,
            enrollment_id=enr.id,
            year_month="2026-11",
            lectures_conducted=14,
            lectures_attended=13,
            actor_user_id=fac_ctx["user_id"],
            reason="Nov attendance sync",
        )

        after_audits = session.scalar(select(func.count(AuditLog.id))) or 0
        assert after_audits == before_audits + 2
        logs = list_audit_logs(session, limit=5)
        assert logs[0]["entity_type"] == "ATTENDANCE"
        assert logs[1]["entity_type"] == "MARK"

        perf_df = get_performance_records_df(session)
        sgpa_df = compute_student_sgpa_table(perf_df)
        assert len(sgpa_df) == 1
        assert sgpa_df.iloc[0]["sgpa"] > 8.0

        risk_df = evaluate_student_risks(session, perf_df)
        assert risk_df.iloc[0]["risk_level"] == "On Track"

        with pytest.raises(ValueError):
            update_enrollment_mark(
                session,
                enrollment_id=enr.id,
                actor_user_id=fac_ctx["user_id"],
                ia1=25.0,
                ia2=15.0,
                ese=50.0,
                tw=20.0,
                pr_or=20.0,
                reason="Invalid IA1",
            )
