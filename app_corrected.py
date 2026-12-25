"""Main Streamlit entry point for DS Performance Analytics System (APSIT)."""

from pathlib import Path
import sys

import streamlit as st

# Make the directory containing app.py the import root on Streamlit Cloud.
PROJECT_ROOT = Path(__file__).resolve().parent
project_root_str = str(PROJECT_ROOT)
if project_root_str not in sys.path:
    sys.path.insert(0, project_root_str)

# Fail with a useful message when the source folders were not uploaded to GitHub.
REQUIRED_SOURCE_FILES = (
    "config/__init__.py",
    "config/constants.py",
    "database/__init__.py",
    "database/connection.py",
    "database/seed.py",
    "models/__init__.py",
    "services/auth_service.py",
    "ui/__init__.py",
)
missing_source_files = [
    rel_path for rel_path in REQUIRED_SOURCE_FILES
    if not (PROJECT_ROOT / rel_path).is_file()
]
if missing_source_files:
    st.set_page_config(
        page_title="DS Performance Analytics - Setup Required",
        page_icon="⚙️",
        layout="centered",
    )
    st.error("The application source folders are incomplete.")
    st.markdown(
        "Upload the **complete extracted project contents** to the same GitHub "
        "directory as `app.py`. Do not upload only the ZIP file."
    )
    st.markdown("**Missing files:**")
    for rel_path in missing_source_files:
        st.code(rel_path)
    st.info(
        "When the files are present in the GitHub repository root, keep the "
        "Streamlit Main file path set to `app.py` and reboot the app."
    )
    st.stop()

from config.constants import UserRole
from database.connection import get_session, health_check, init_db
from database.seed import DEFAULT_DEMO_PASSWORD, seed_database
from models import Role
from services.auth_service import authenticate_user
from ui import get_current_user, inject_saas_theme, render_status_pill, render_theme_toggle
from sqlalchemy import func, select


@st.cache_resource
def bootstrap_database() -> tuple[bool, str]:
    """Initialize schema and auto-seed the 126-student roster if empty."""
    init_db()
    ok, msg = health_check()
    if not ok:
        return False, msg
    with get_session() as session:
        role_count = session.scalar(select(func.count(Role.id))) or 0
        if role_count == 0:
            seed_database(session)
    return True, msg


def _login_user(identifier: str, password: str) -> None:
    with get_session() as session:
        ok, result = authenticate_user(session, identifier, password)
    if ok:
        st.session_state["auth_user"] = result
        st.session_state["navigate_home"] = True
        st.rerun()
    else:
        st.error(str(result))


def render_login_screen(db_ok: bool, db_msg: str) -> None:
    """Render the SaaS login screen with quick-demo role launchers."""
    left, center, right = st.columns([1.05, 1.35, 1.05])
    with center:
        st.markdown(
            """
            <div style="text-align:center; margin-bottom:1.25rem; margin-top:1.5rem;">
                <div style="font-size:0.8rem; font-weight:700; letter-spacing:0.08em; text-transform:uppercase; color:#3B82F6;">
                    A. P. Shah Institute of Technology • Thane
                </div>
                <h1 style="margin:0.35rem 0 0.25rem 0; font-size:1.95rem; font-weight:700;">
                    DS Performance Analytics
                </h1>
                <p style="margin:0; font-size:0.92rem; color:var(--text-muted);">
                    Department of Computer Science & Engineering (Data Science)
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if not db_ok:
            st.error(f"Database Connection Error: {db_msg}")
            return

        with st.container(border=True):
            st.subheader("Sign In")
            with st.form("login_form"):
                identifier = st.text_input(
                    "Username or Institutional Email",
                    placeholder="e.g. hod_ds, 25107001, or 25107001@apsit.edu.in",
                )
                password = st.text_input("Password", type="password", placeholder="Enter password")
                submit = st.form_submit_button("Sign In to Portal", type="primary", use_container_width=True)

            if submit:
                _login_user(identifier, password)

            st.divider()
            st.caption(f"Interactive Demo Access (Default password: `{DEFAULT_DEMO_PASSWORD}`)")
            d1, d2 = st.columns(2)
            if d1.button("Demo: HOD (Dr. Priya Deshmukh)", use_container_width=True):
                _login_user("hod_ds", DEFAULT_DEMO_PASSWORD)
            if d2.button("Demo: Faculty (Dr. Amit Patil)", use_container_width=True):
                _login_user("fac_patil", DEFAULT_DEMO_PASSWORD)

            d3, d4 = st.columns(2)
            if d3.button("Demo: Student (25107001 Nikhil)", use_container_width=True):
                _login_user("25107001", DEFAULT_DEMO_PASSWORD)
            if d4.button("Demo: Admin", use_container_width=True):
                _login_user("admin", DEFAULT_DEMO_PASSWORD)


def build_role_navigation(role: str):
    """Build role-scoped Streamlit st.Page navigation."""
    pages_dir = Path(__file__).resolve().parent / "pages"

    student_mgmt_page = st.Page(
        str(pages_dir / "student_management.py"),
        title="Student Management & Import",
        icon=":material/upload_file:",
        default=(role == UserRole.ADMIN.value),
    )
    hod_page = st.Page(
        str(pages_dir / "hod_dashboard.py"),
        title="Department Overview",
        icon=":material/analytics:",
        default=(role == UserRole.HOD.value),
    )
    comp_risk_page = st.Page(
        str(pages_dir / "comparative_risk.py"),
        title="Comparative & Risk",
        icon=":material/warning:",
    )
    faculty_page = st.Page(
        str(pages_dir / "faculty_dashboard.py"),
        title="Faculty Analytics",
        icon=":material/school:",
        default=(role == UserRole.FACULTY.value),
    )
    marks_page = st.Page(
        str(pages_dir / "marks_attendance.py"),
        title="Marks & Attendance",
        icon=":material/edit_note:",
    )
    student_page = st.Page(
        str(pages_dir / "student_dashboard.py"),
        title="Student Portal",
        icon=":material/person:",
        default=(role == UserRole.STUDENT.value),
    )
    directory_page = st.Page(
        str(pages_dir / "student_directory.py"),
        title="Student Directory (126)",
        icon=":material/groups:",
    )
    admin_page = st.Page(
        str(pages_dir / "admin_audit.py"),
        title="Config & Audit Logs",
        icon=":material/admin_panel_settings:",
    )
    reports_page = st.Page(
        str(pages_dir / "reports_center.py"),
        title="Reports & Exports",
        icon=":material/picture_as_pdf:",
    )

    if role == UserRole.ADMIN.value:
        return {
            "Student Roster & Setup": [student_mgmt_page, directory_page, admin_page],
            "Academics & Analytics": [hod_page, comp_risk_page, faculty_page, marks_page, student_page, reports_page],
        }
    if role == UserRole.HOD.value:
        return {
            "Department Analytics": [hod_page, comp_risk_page, reports_page],
            "Roster & Drill-Downs": [student_mgmt_page, directory_page, faculty_page, student_page, admin_page],
        }
    if role == UserRole.FACULTY.value:
        return {
            "Teaching Workspace": [faculty_page, marks_page, student_mgmt_page, directory_page, reports_page],
        }
    return {
        "My Academics": [student_page, reports_page],
    }


def main() -> None:
    st.set_page_config(
        page_title="DS Performance Analytics | APSIT",
        page_icon=":material/monitoring:",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    inject_saas_theme()
    db_ok, db_msg = bootstrap_database()

    user = get_current_user()
    if user is None:
        with st.sidebar:
            st.markdown(
                """
                <div class="sidebar-brand">
                    <div class="sidebar-brand-title">APSIT CSE (Data Science)</div>
                    <div class="sidebar-brand-sub">Academic Analytics Platform</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            render_theme_toggle()
        render_login_screen(db_ok, db_msg)
        return

    with st.sidebar:
        role = str(user.get("role", ""))
        sub_label = user.get("designation") or (
            f"Div {user.get('division_code')} • {user.get('roll_number')}"
            if user.get("division_code")
            else user.get("email")
        )
        st.markdown(
            f"""
            <div class="sidebar-brand">
                <div class="sidebar-brand-title">{user.get('display_name')}</div>
                <div class="sidebar-brand-sub">{sub_label}</div>
                <div style="margin-top:0.45rem;">{render_status_pill(role, 'blue')}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        render_theme_toggle()
        if st.button("Sign Out", use_container_width=True):
            st.session_state.pop("auth_user", None)
            st.rerun()

    nav_sections = build_role_navigation(str(user.get("role")))
    nav = st.navigation(nav_sections)
    if st.session_state.pop("navigate_home", False):
        first_section = next(iter(nav_sections.values()))
        st.switch_page(first_section[0])
    nav.run()


if __name__ == "__main__":
    main()
