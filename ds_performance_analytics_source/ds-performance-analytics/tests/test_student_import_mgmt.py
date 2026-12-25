"""Verification tests for PDF/CSV/Excel 126-student import, duplicate prevention, and management."""

from io import BytesIO
from pathlib import Path

import pandas as pd
import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from sqlalchemy import func, select

from analytics import evaluate_student_risks, get_performance_records_df, get_student_directory_df
from database.connection import dispose_engines, get_session, init_db
from database.seed import ROSTER_CSV_PATH, seed_database
from models import AcademicYear, Attendance, Division, Enrollment, Mark, Semester, Student, Subject, User
from services.student_import_service import (
    commit_student_import,
    extract_students_from_upload,
    validate_and_preview_student_import,
)
from services.student_management_service import (
    assign_division_to_students,
    assign_semester_and_subjects,
    search_students_df,
)


def _build_ds_dept_sample_pdf_bytes() -> bytes:
    """Build a 3-page PDF matching the exact 126-student DS Dept.pdf layout."""
    df = pd.read_csv(ROSTER_CSV_PATH)
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4

    page_slices = [df.iloc[0:49], df.iloc[49:99], df.iloc[99:126]]
    for page_idx, chunk in enumerate(page_slices):
        y = height - 50
        c.setFont("Helvetica-Bold", 10)
        if page_idx == 0:
            c.drawString(50, y, "Sr. No   First Name   Last Name   Email Address")
            y -= 18
        c.setFont("Helvetica", 9)
        for _, row in chunk.iterrows():
            line = (
                f"{int(row['sr_no'])}  "
                f"{str(row['first_name']).upper()}  "
                f"{str(row['last_name']).upper()}  "
                f"{str(row['email'])}"
            )
            c.drawString(50, y, line)
            y -= 14
        c.showPage()
    c.save()
    return buf.getvalue()


@pytest.fixture()
def clean_db(tmp_path: Path) -> str:
    url = f"sqlite:///{tmp_path / 'test_import_mgmt.db'}"
    init_db(url_override=url)
    with get_session(url_override=url) as session:
        seed_database(session, include_roster=False)
    yield url
    dispose_engines()


def test_pdf_extraction_validation_and_zero_invented_data(clean_db: str) -> None:
    """Extract all 126 records from 3-page PDF, prevent duplicates, and leave academics empty."""
    pdf_bytes = _build_ds_dept_sample_pdf_bytes()
    extracted_df = extract_students_from_upload("DS Dept.pdf", pdf_bytes)
    assert len(extracted_df) == 126

    # Check multi-word name preservation (Sr. No 117: Harman Singh Banwait)
    row_117 = extracted_df[extracted_df["sr_no"] == 117].iloc[0]
    assert row_117["first_name"] == "Harman Singh"
    assert row_117["last_name"] == "Banwait"
    assert row_117["email"] == "25107126@apsit.edu.in"

    with get_session(url_override=clean_db) as session:
        admin = session.scalar(select(User).where(User.username == "admin"))
        ay = session.scalar(select(AcademicYear).where(AcademicYear.year_label == "2025-26"))
        assert admin is not None and ay is not None

        preview = validate_and_preview_student_import(session, extracted_df)
        assert preview.total_rows == 126
        assert len(preview.valid_rows) == 126
        assert preview.duplicate_rows.empty
        assert preview.invalid_rows.empty

        res = commit_student_import(
            session,
            preview,
            admission_year_id=ay.id,
            actor_user_id=admin.id,
            file_name="DS Dept.pdf",
        )
        assert res["inserted"] == 126

    # Verify zero invented divisions, marks, attendance, or enrollments
    with get_session(url_override=clean_db) as session:
        assert session.scalar(select(func.count(Student.id))) == 126
        assert session.scalar(select(func.count(Student.id)).where(Student.current_division_id.is_(None))) == 126
        assert session.scalar(select(func.count(Student.id)).where(Student.current_semester_id.is_(None))) == 126
        assert session.scalar(select(func.count(Enrollment.id))) == 0
        assert session.scalar(select(func.count(Mark.id))) == 0
        assert session.scalar(select(func.count(Attendance.id))) == 0

        # Re-importing the exact same PDF must skip all 126 as duplicates
        dup_preview = validate_and_preview_student_import(session, extracted_df)
        assert dup_preview.valid_rows.empty
        assert len(dup_preview.duplicate_rows) == 126

        # Test invalid + in-file duplicate CSV detection
        bad_csv = (
            "Sr. No,First Name,Last Name,Email Address\n"
            "200,Test,Student,test200@apsit.edu.in\n"
            "200,Test,Student,test200@apsit.edu.in\n"
            "bad,NoName,,invalid-email\n"
        ).encode("utf-8")
        bad_df = extract_students_from_upload("bad.csv", bad_csv)
        bad_preview = validate_and_preview_student_import(session, bad_df)
        assert len(bad_preview.valid_rows) == 1
        assert len(bad_preview.duplicate_rows) == 1
        assert len(bad_preview.invalid_rows) == 1


def test_admin_division_and_semester_assignment_and_search(clean_db: str) -> None:
    """Admin configures A1/A2/A3 divisions and semesters while academics stay empty."""
    pdf_bytes = _build_ds_dept_sample_pdf_bytes()
    extracted_df = extract_students_from_upload("DS Dept.pdf", pdf_bytes)

    with get_session(url_override=clean_db) as session:
        admin = session.scalar(select(User).where(User.username == "admin"))
        ay = session.scalar(select(AcademicYear).where(AcademicYear.year_label == "2025-26"))
        ay_cur = session.scalar(select(AcademicYear).where(AcademicYear.year_label == "2026-27"))
        assert admin is not None and ay is not None and ay_cur is not None

        preview = validate_and_preview_student_import(session, extracted_df)
        commit_student_import(
            session, preview, admission_year_id=ay.id, actor_user_id=admin.id, file_name="DS Dept.pdf"
        )

        # Search unassigned
        unassigned = search_students_df(session, division_filter="Unassigned")
        assert len(unassigned) == 126

        # Admin assigns Sr 1..42 -> A1 with auto roll numbers
        div_a1 = session.scalar(
            select(Division).where(Division.academic_year_id == ay_cur.id, Division.division_code == "A1")
        )
        sem3 = session.scalar(select(Semester).where(Semester.sem_number == 3))
        assert div_a1 is not None and sem3 is not None

        first_42_ids = [int(x) for x in unassigned.iloc[:42]["id"].tolist()]
        updated = assign_division_to_students(
            session,
            student_ids=first_42_ids,
            division_id=div_a1.id,
            actor_user_id=admin.id,
            auto_assign_roll_numbers=True,
            roll_start_index=1,
        )
        assert updated == 42

        sem_subs = list(session.scalars(select(Subject).where(Subject.semester_id == sem3.id)).all())
        res = assign_semester_and_subjects(
            session,
            student_ids=first_42_ids,
            semester_id=sem3.id,
            subject_ids=[s.id for s in sem_subs],
            actor_user_id=admin.id,
        )
        assert res["students_updated"] == 42
        assert res["enrollments_created"] == 42 * len(sem_subs)

        # Directory & Risk handle empty marks/attendance without inventing numbers
        dir_a1 = get_student_directory_df(session, division_code="A1", search="Nikhil")
        assert len(dir_a1) == 1
        assert dir_a1.iloc[0]["Roll No"] == "A1-01"
        assert dir_a1.iloc[0]["CGPA"] is None
        assert dir_a1.iloc[0]["Attendance %"] is None

        perf_df = get_performance_records_df(session)
        risk_df = evaluate_student_risks(session, perf_df)
        assert (risk_df["risk_level"] == "Awaiting Data").all()
