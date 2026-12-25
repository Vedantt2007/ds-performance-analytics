"""Phase 2 database schema, connection, constraints, and zero-invented-data seed tests."""

import os
from pathlib import Path
import re

import bcrypt
import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from config.constants import DEFAULT_DIVISIONS, UserRole
from database.connection import dispose_engines, get_session, health_check, init_db
from database.seed import DEFAULT_DEMO_PASSWORD, seed_database
from models import (
    AcademicYear,
    Attendance,
    AuditLog,
    Base,
    Division,
    Enrollment,
    ExamScheme,
    Faculty,
    Mark,
    Role,
    Semester,
    Student,
    Subject,
    SystemConfig,
    User,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_SQL_PATH = PROJECT_ROOT / "database" / "schema.sql"


@pytest.fixture()
def db_url(tmp_path: Path) -> str:
    """Use TEST_DATABASE_URL (MySQL) if provided, otherwise an isolated SQLite file."""
    override = os.getenv("TEST_DATABASE_URL")
    if override:
        return override
    return f"sqlite:///{tmp_path / 'test_phase2.db'}"


@pytest.fixture(autouse=True)
def _cleanup_engines() -> None:
    yield
    dispose_engines()


def test_schema_sql_matches_orm_tables() -> None:
    """Verify database/schema.sql defines the exact same 16 tables as ORM metadata."""
    sql_text = SCHEMA_SQL_PATH.read_text(encoding="utf-8")
    sql_tables = set(
        re.findall(r"CREATE TABLE IF NOT EXISTS `([a-z_]+)`", sql_text, flags=re.IGNORECASE)
    )
    orm_tables = set(Base.metadata.tables.keys())
    assert len(orm_tables) == 16
    assert sql_tables == orm_tables


def test_connection_seed_and_idempotency(db_url: str) -> None:
    """Verify table creation, 126-student roster seeding with empty academics, and idempotency."""
    init_db(url_override=db_url)
    ok, msg = health_check(url_override=db_url)
    assert ok, msg

    with get_session(url_override=db_url) as session:
        summary_first = seed_database(session)

    assert summary_first == {
        "students_created": 126,
        "enrollments_created": 0,
        "marks_created": 0,
        "attendance_created": 0,
    }

    with get_session(url_override=db_url) as session:
        summary_second = seed_database(session)

    assert summary_second == {
        "students_created": 0,
        "enrollments_created": 0,
        "marks_created": 0,
        "attendance_created": 0,
    }

    with get_session(url_override=db_url) as session:
        assert session.scalar(select(func.count(Role.id))) == len(UserRole)
        assert session.scalar(select(func.count(Student.id))) == 126
        assert session.scalar(select(func.count(Faculty.id))) == 5
        assert session.scalar(select(func.count(ExamScheme.id))) == 3
        assert session.scalar(select(func.count(SystemConfig.id))) == 3
        assert session.scalar(select(func.count(AuditLog.id))) >= 1

        # Divisions & academic tables are NOT invented
        assert session.scalar(select(func.count(Student.id)).where(Student.current_division_id.is_(None))) == 126
        assert session.scalar(select(func.count(Mark.id))) == 0
        assert session.scalar(select(func.count(Attendance.id))) == 0

        first_stu = session.scalar(select(Student).where(Student.student_uid == "25107001"))
        last_stu = session.scalar(select(Student).where(Student.student_uid == "25107135"))
        assert first_stu is not None and first_stu.sr_no == 1
        assert first_stu.first_name == "Nikhil" and first_stu.last_name == "Dhormale"
        assert first_stu.email == "25107001@apsit.edu.in"
        assert last_stu is not None and last_stu.sr_no == 126
        assert last_stu.first_name == "Bobby" and last_stu.last_name == "Singh"
        assert last_stu.email == "25107135@apsit.edu.in"

        div_codes = {d.division_code for d in session.scalars(select(Division)).all()}
        assert set(DEFAULT_DIVISIONS).issubset(div_codes)

        admin_user = session.scalar(select(User).where(User.username == "admin"))
        assert admin_user is not None
        assert bcrypt.checkpw(
            DEFAULT_DEMO_PASSWORD.encode("utf-8"), admin_user.password_hash.encode("utf-8")
        )


def test_unique_and_check_constraints_prevent_duplicates(db_url: str) -> None:
    """Ensure DB constraints reject duplicate students, marks, attendance, and bad counts."""
    init_db(url_override=db_url)
    with get_session(url_override=db_url) as session:
        seed_database(session)

    # 1. Duplicate student_uid must fail
    with pytest.raises(IntegrityError):
        with get_session(url_override=db_url) as session:
            existing = session.scalar(select(Student).limit(1))
            assert existing is not None
            session.add(
                Student(
                    student_uid=existing.student_uid,
                    first_name="Duplicate",
                    last_name="Uid",
                    full_name="Duplicate Uid",
                    email="dup.uid@apsit.edu.in",
                    admission_year_id=existing.admission_year_id,
                )
            )

    # 2. Duplicate (division_id, roll_number) must fail when division is assigned
    with pytest.raises(IntegrityError):
        with get_session(url_override=db_url) as session:
            div = session.scalar(select(Division).limit(1))
            existing = session.scalar(select(Student).limit(1))
            assert div is not None and existing is not None
            existing.current_division_id = div.id
            existing.roll_number = "A1-01"
            session.flush()
            session.add(
                Student(
                    student_uid="25107999",
                    roll_number="A1-01",
                    first_name="Duplicate",
                    last_name="Roll",
                    full_name="Duplicate Roll",
                    email="dup.roll@apsit.edu.in",
                    current_division_id=div.id,
                    admission_year_id=existing.admission_year_id,
                )
            )

    # 3. Duplicate Mark & Attendance CHECK constraints
    with get_session(url_override=db_url) as session:
        stu = session.scalar(select(Student).limit(1))
        sem = session.scalar(select(Semester).where(Semester.is_active.is_(True)))
        sub = session.scalar(select(Subject).where(Subject.semester_id == sem.id).limit(1))
        assert stu is not None and sem is not None and sub is not None
        enr = Enrollment(student_id=stu.id, subject_id=sub.id, semester_id=sem.id, attempt_no=1)
        session.add(enr)
        session.flush()
        session.add(Mark(enrollment_id=enr.id, result_status="PENDING"))
        enr_id = enr.id

    with pytest.raises(IntegrityError):
        with get_session(url_override=db_url) as session:
            session.add(Mark(enrollment_id=enr_id, result_status="PENDING"))

    with pytest.raises(IntegrityError):
        with get_session(url_override=db_url) as session:
            session.add(
                Attendance(
                    enrollment_id=enr_id,
                    year_month="2026-01",
                    lectures_conducted=10,
                    lectures_attended=12,
                )
            )
