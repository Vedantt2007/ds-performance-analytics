"""Tests for Admin CRUD, bulk marks/attendance imports, PDF/Excel reports, and Streamlit AppTest."""

from datetime import date
from io import BytesIO
from pathlib import Path

import openpyxl
import pandas as pd
import pytest
from sqlalchemy import select
from streamlit.testing.v1 import AppTest

from database.connection import dispose_engines, get_session, init_db
from database.seed import seed_database
from models import AcademicYear, Division, ExamScheme, Faculty, Semester, Student, Subject, User
from reports import export_sheets_to_excel_bytes, generate_institutional_pdf_report
from services.admin_setup_service import (
    assign_faculty_subject,
    create_academic_year,
    create_division,
    create_exam_scheme,
    create_faculty_member,
    create_semester,
    create_subject,
    toggle_user_active,
    update_system_config_json,
)
from services.marks_attendance_import_service import (
    commit_bulk_attendance_import,
    commit_bulk_marks_import,
    generate_attendance_template_csv,
    generate_marks_template_csv,
    preview_bulk_attendance_import,
    preview_bulk_marks_import,
)
from services.student_management_service import assign_division_to_students, assign_semester_and_subjects


@pytest.fixture()
def seeded_db(tmp_path: Path) -> str:
    url = f"sqlite:///{tmp_path / 'test_full.db'}"
    init_db(url_override=url)
    with get_session(url_override=url) as session:
        seed_database(session)
    yield url
    dispose_engines()


def test_admin_crud_and_bulk_marks_attendance_imports(seeded_db: str) -> None:
    """Verify Admin CRUD, bulk marks/attendance preview/conflict/commit, and PDF/Excel exports."""
    with get_session(url_override=seeded_db) as session:
        admin = session.scalar(select(User).where(User.username == "admin"))
        assert admin is not None

        # Admin creates new AY, Sem, Div, ExamScheme, Subject, Faculty, and Assignment
        ay = create_academic_year(
            session,
            year_label="2027-28",
            start_date=date(2027, 7, 15),
            end_date=date(2028, 5, 30),
            is_current=False,
            actor_user_id=admin.id,
        )
        sem = create_semester(
            session,
            academic_year_id=ay.id,
            sem_number=5,
            term_type="ODD",
            is_active=False,
            actor_user_id=admin.id,
        )
        div = create_division(
            session, academic_year_id=ay.id, division_code="A1", program_year=3, actor_user_id=admin.id
        )
        sch = create_exam_scheme(
            session,
            scheme_name="CUSTOM_TEST_100",
            ia1_max=20,
            ia2_max=20,
            ia_agg_rule="BEST",
            ese_max=60,
            tw_max=0,
            pr_or_max=0,
            min_pass_pct=40.0,
            component_pass_req=True,
            credits=4,
            actor_user_id=admin.id,
        )
        sub = create_subject(
            session,
            subject_code="DSC501",
            subject_name="Machine Learning",
            semester_id=sem.id,
            exam_scheme_id=sch.id,
            subject_type="THEORY",
            is_elective=False,
            actor_user_id=admin.id,
        )
        fac = create_faculty_member(
            session,
            employee_code="FAC-DS-099",
            full_name="Prof. Test Faculty",
            designation="Assistant Professor",
            email="test.fac@apsit.edu.in",
            username="fac_test",
            password="Password@123",
            actor_user_id=admin.id,
        )
        assign_faculty_subject(
            session,
            faculty_id=fac.id,
            subject_id=sub.id,
            division_id=div.id,
            semester_id=sem.id,
            assignment_type="THEORY",
            actor_user_id=admin.id,
        )
        update_system_config_json(
            session,
            config_key="attendance_threshold_pct",
            new_value={"min_required_pct": 75.0},
            actor_user_id=admin.id,
        )
        assert fac.user_id is not None
        toggled = toggle_user_active(session, target_user_id=fac.user_id, is_active=False, actor_user_id=admin.id)
        assert not toggled.is_active

        # Assign 2 students to div & sem/sub and test bulk CSV marks + attendance import
        students = list(session.scalars(select(Student).order_by(Student.sr_no).limit(2)).all())
        s_ids = [s.id for s in students]
        assign_division_to_students(
            session, student_ids=s_ids, division_id=div.id, actor_user_id=admin.id, auto_assign_roll_numbers=True
        )
        assign_semester_and_subjects(
            session, student_ids=s_ids, semester_id=sem.id, subject_ids=[sub.id], actor_user_id=admin.id
        )

        tpl_m = generate_marks_template_csv(session, subject_id=sub.id, semester_id=sem.id, division_code="A1")
        assert b"student_uid" in tpl_m
        tpl_a = generate_attendance_template_csv(session, subject_id=sub.id, semester_id=sem.id, division_code="A1")
        assert b"year_month" in tpl_a

        marks_csv = (
            f"student_uid,ia1,ia2,ese\n"
            f"{students[0].student_uid},18,17,48\n"
            f"{students[1].student_uid},25,10,40\n"  # Invalid IA1 > 20
        ).encode("utf-8")
        m_prev = preview_bulk_marks_import(
            session,
            file_name="marks.csv",
            file_bytes=marks_csv,
            subject_id=sub.id,
            semester_id=sem.id,
            division_code="A1",
        )
        assert len(m_prev.new_rows) == 1
        assert len(m_prev.invalid_rows) == 1
        m_res = commit_bulk_marks_import(
            session,
            m_prev,
            actor_user_id=admin.id,
            file_name="marks.csv",
            overwrite_conflicts=False,
            reason="Test upload",
        )
        assert m_res == {"inserted": 1, "updated": 0}

        # Re-upload same valid row -> detected as CONFLICT
        m_prev2 = preview_bulk_marks_import(
            session,
            file_name="marks.csv",
            file_bytes=marks_csv,
            subject_id=sub.id,
            semester_id=sem.id,
            division_code="A1",
        )
        assert len(m_prev2.conflict_rows) == 1

        att_csv = (
            f"student_uid,year_month,lectures_conducted,lectures_attended\n"
            f"{students[0].student_uid},2027-08,15,14\n"
            f"{students[1].student_uid},2027-08,15,18\n"  # Invalid attended > conducted
        ).encode("utf-8")
        a_prev = preview_bulk_attendance_import(
            session,
            file_name="att.csv",
            file_bytes=att_csv,
            subject_id=sub.id,
            semester_id=sem.id,
            division_code="A1",
        )
        assert len(a_prev.new_rows) == 1
        assert len(a_prev.invalid_rows) == 1
        a_res = commit_bulk_attendance_import(
            session,
            a_prev,
            actor_user_id=admin.id,
            file_name="att.csv",
            overwrite_conflicts=False,
            reason="Test att upload",
        )
        assert a_res == {"inserted": 1, "updated": 0}

        # Verify PDF & Excel Report Generation (both non-empty and empty)
        sample_df = pd.DataFrame([{"Student ID": students[0].student_uid, "Name": students[0].full_name, "Marks": 83}])
        pdf_bytes = generate_institutional_pdf_report(
            title="Test Report",
            subtitle="APSIT CSE-DS",
            summary_items=[("Students", "1")],
            df=sample_df,
        )
        assert pdf_bytes.startswith(b"%PDF-")

        empty_pdf = generate_institutional_pdf_report(
            title="Empty Report",
            subtitle="No Data",
            summary_items=[],
            df=pd.DataFrame(),
        )
        assert empty_pdf.startswith(b"%PDF-")

        xlsx_bytes = export_sheets_to_excel_bytes({"Summary": sample_df, "Empty": pd.DataFrame()})
        wb = openpyxl.load_workbook(BytesIO(xlsx_bytes))
        assert wb.sheetnames == ["Summary", "Empty"]


def test_streamlit_app_smoke_login_screen() -> None:
    """Verify app.py boots and renders the login portal with zero exceptions."""
    app_path = str(Path(__file__).resolve().parent.parent / "app.py")
    at = AppTest.from_file(app_path, default_timeout=15)
    at.run()
    assert not at.exception
    assert len(at.button) >= 4


def test_all_pages_render_without_exceptions(seeded_db: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify every role-scoped Streamlit page renders cleanly with zero exceptions."""
    monkeypatch.setenv("DATABASE_URL", seeded_db)
    from config.settings import get_settings

    get_settings.cache_clear()
    dispose_engines()

    with get_session(url_override=seeded_db) as session:
        from services.auth_service import authenticate_user
        from database.seed import DEFAULT_DEMO_PASSWORD

        _, admin_ctx = authenticate_user(session, "admin", DEFAULT_DEMO_PASSWORD)
        _, hod_ctx = authenticate_user(session, "hod_ds", DEFAULT_DEMO_PASSWORD)
        _, fac_ctx = authenticate_user(session, "fac_patil", DEFAULT_DEMO_PASSWORD)
        _, stu_ctx = authenticate_user(session, "25107001", DEFAULT_DEMO_PASSWORD)

    pages_root = Path(__file__).resolve().parent.parent / "pages"
    page_role_matrix = [
        ("student_management.py", admin_ctx),
        ("student_directory.py", admin_ctx),
        ("admin_audit.py", admin_ctx),
        ("hod_dashboard.py", hod_ctx),
        ("comparative_risk.py", hod_ctx),
        ("faculty_dashboard.py", fac_ctx),
        ("marks_attendance.py", fac_ctx),
        ("student_dashboard.py", stu_ctx),
        ("reports_center.py", hod_ctx),
        ("reports_center.py", stu_ctx),
    ]
    try:
        for fname, ctx in page_role_matrix:
            at = AppTest.from_file(str(pages_root / fname), default_timeout=15)
            at.session_state["auth_user"] = ctx
            at.run()
            assert not at.exception, f"Exception in {fname} for {ctx['role']}: {at.exception}"
    finally:
        get_settings.cache_clear()
        dispose_engines()
