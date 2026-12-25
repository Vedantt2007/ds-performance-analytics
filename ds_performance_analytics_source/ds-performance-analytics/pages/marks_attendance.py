"""Faculty & Admin Marks & Monthly Attendance Management (Single Entry + Bulk Excel/CSV Import)."""

import streamlit as st
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from analytics import get_faculty_assignments_df, get_performance_records_df
from config.constants import UserRole
from database.connection import get_session
from models import ExamScheme, Subject
from services.marks_attendance_import_service import (
    commit_bulk_attendance_import,
    commit_bulk_marks_import,
    generate_attendance_template_csv,
    generate_marks_template_csv,
    preview_bulk_attendance_import,
    preview_bulk_marks_import,
)
from services.marks_attendance_service import update_enrollment_mark, upsert_monthly_attendance
from ui import inject_saas_theme, render_kpi_grid, render_page_header, require_role


def render() -> None:
    inject_saas_theme()
    user = require_role(UserRole.FACULTY.value, UserRole.ADMIN.value)

    render_page_header(
        "Marks & Attendance Management",
        "Enter single-student marks/attendance or bulk-import Excel/CSV sheets with validation, preview, and audit logs",
        badge_text="Audited Write Access",
        badge_tone="blue",
    )

    faculty_scope = user.get("faculty_id") if user.get("role") == UserRole.FACULTY.value else None

    with get_session() as session:
        assign_df = get_faculty_assignments_df(session, faculty_id=faculty_scope)
        if assign_df.empty:
            st.warning("No subject assignments found.")
            return

        assign_df["label"] = (
            "Sem "
            + assign_df["sem_number"].astype(str)
            + " | "
            + assign_df["subject_code"]
            + " ("
            + assign_df["division_code"]
            + ")"
        )
        sel_label = st.selectbox("Select Subject & Division", assign_df["label"].tolist())
        sel_row = assign_df[assign_df["label"] == sel_label].iloc[0]

        subject_id = int(sel_row["subject_id"])
        semester_id = int(sel_row["semester_id"])
        division_code = str(sel_row["division_code"])

        subject_obj = session.scalar(
            select(Subject)
            .options(joinedload(Subject.exam_scheme))
            .where(Subject.id == subject_id)
        )
        scheme: ExamScheme | None = subject_obj.exam_scheme if subject_obj else None

        perf_df = get_performance_records_df(
            session,
            semester_id=semester_id,
            division_code=division_code,
            subject_id=subject_id,
        )
        marks_tpl = generate_marks_template_csv(
            session, subject_id=subject_id, semester_id=semester_id, division_code=division_code
        )
        att_tpl = generate_attendance_template_csv(
            session, subject_id=subject_id, semester_id=semester_id, division_code=division_code
        )

    if scheme is None:
        st.error("Exam scheme configuration missing for this subject.")
        return

    if perf_df.empty:
        st.info(
            f"No students are enrolled in **{sel_row['subject_code']} ({division_code})** yet. "
            "Admin must first assign students to this division and semester in **Student Management & Import**."
        )
        return

    perf_df["student_label"] = (
        perf_df["roll_number"].fillna("—").astype(str)
        + " — "
        + perf_df["student_name"]
        + " ("
        + perf_df["student_uid"]
        + ")"
    )
    selected_student_label = st.selectbox("Select Student (for Single Entry)", perf_df["student_label"].tolist())
    stu_row = perf_df[perf_df["student_label"] == selected_student_label].iloc[0]
    enrollment_id = int(stu_row["enrollment_id"])

    tab_marks, tab_att, tab_bulk_marks, tab_bulk_att = st.tabs(
        [
            "Single Marks Entry",
            "Single Monthly Attendance",
            "Bulk Marks Import (Excel / CSV)",
            "Bulk Attendance Import (Excel / CSV)",
        ]
    )

    with tab_marks:
        st.caption(
            f"Exam Scheme: `{scheme.scheme_name}` • IA Rule: `{scheme.ia_agg_rule}` • Min Pass: `{scheme.min_pass_pct}%` • Credits: `{scheme.credits}`"
        )
        with st.form("marks_update_form"):
            c1, c2, c3, c4, c5 = st.columns(5)
            ia1 = (
                c1.number_input(
                    f"IA 1 (/{scheme.ia1_max})",
                    min_value=0.0,
                    max_value=float(scheme.ia1_max),
                    value=float(stu_row["ia1_marks"]) if stu_row["ia1_marks"] == stu_row["ia1_marks"] else 0.0,
                    step=0.5,
                )
                if scheme.ia1_max > 0
                else None
            )
            ia2 = (
                c2.number_input(
                    f"IA 2 (/{scheme.ia2_max})",
                    min_value=0.0,
                    max_value=float(scheme.ia2_max),
                    value=float(stu_row["ia2_marks"]) if stu_row["ia2_marks"] == stu_row["ia2_marks"] else 0.0,
                    step=0.5,
                )
                if scheme.ia2_max > 0
                else None
            )
            ese = (
                c3.number_input(
                    f"ESE (/{scheme.ese_max})",
                    min_value=0.0,
                    max_value=float(scheme.ese_max),
                    value=float(stu_row["ese_marks"]) if stu_row["ese_marks"] == stu_row["ese_marks"] else 0.0,
                    step=1.0,
                )
                if scheme.ese_max > 0
                else None
            )
            tw = (
                c4.number_input(
                    f"TW (/{scheme.tw_max})",
                    min_value=0.0,
                    max_value=float(scheme.tw_max),
                    value=float(stu_row["tw_marks"]) if stu_row["tw_marks"] == stu_row["tw_marks"] else 0.0,
                    step=0.5,
                )
                if scheme.tw_max > 0
                else None
            )
            pr_or = (
                c5.number_input(
                    f"PR/OR (/{scheme.pr_or_max})",
                    min_value=0.0,
                    max_value=float(scheme.pr_or_max),
                    value=float(stu_row["pr_or_marks"]) if stu_row["pr_or_marks"] == stu_row["pr_or_marks"] else 0.0,
                    step=0.5,
                )
                if scheme.pr_or_max > 0
                else None
            )
            reason = st.text_input("Audit Reason", value="Faculty internal/semester marks update")
            submitted = st.form_submit_button("Save & Recalculate Grade", type="primary")

        if submitted:
            try:
                with get_session() as session:
                    updated = update_enrollment_mark(
                        session,
                        enrollment_id=enrollment_id,
                        actor_user_id=int(user["user_id"]),
                        ia1=ia1,
                        ia2=ia2,
                        ese=ese,
                        tw=tw,
                        pr_or=pr_or,
                        reason=reason,
                    )
                    st.success(
                        f"Saved! Total: {updated.total_marks} | {updated.percentage}% | Grade: {updated.grade_letter} ({updated.result_status})"
                    )
            except Exception as exc:
                st.error(f"Could not save marks: {exc}")

    with tab_att:
        with st.form("attendance_update_form"):
            a1, a2, a3 = st.columns(3)
            ym = a1.selectbox("Month (YYYY-MM)", ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12"])
            conducted = a2.number_input("Lectures Conducted", min_value=0, max_value=120, value=12, step=1)
            attended = a3.number_input("Lectures Attended", min_value=0, max_value=120, value=10, step=1)
            att_reason = st.text_input("Audit Reason", value="Monthly attendance update", key="att_reason")
            att_submit = st.form_submit_button("Save Monthly Attendance", type="primary")

        if att_submit:
            try:
                with get_session() as session:
                    upsert_monthly_attendance(
                        session,
                        enrollment_id=enrollment_id,
                        year_month=ym,
                        lectures_conducted=int(conducted),
                        lectures_attended=int(attended),
                        actor_user_id=int(user["user_id"]),
                        reason=att_reason,
                    )
                st.success(f"Attendance for {ym} saved ({attended}/{conducted}) and audited.")
            except Exception as exc:
                st.error(f"Could not update attendance: {exc}")

    with tab_bulk_marks:
        st.download_button(
            "Download Marks Template (Pre-filled Enrolled Roster CSV)",
            data=marks_tpl,
            file_name=f"{sel_row['subject_code']}_{division_code}_marks_template.csv",
            mime="text/csv",
        )
        m_file = st.file_uploader("Upload Marks Sheet (.xlsx / .csv)", type=["xlsx", "xls", "csv"], key="bulk_marks_up")
        if m_file is not None:
            try:
                with get_session() as session:
                    m_prev = preview_bulk_marks_import(
                        session,
                        file_name=m_file.name,
                        file_bytes=m_file.getvalue(),
                        subject_id=subject_id,
                        semester_id=semester_id,
                        division_code=division_code,
                    )
                render_kpi_grid(
                    [
                        {"label": "Total Rows", "value": str(m_prev.total_rows), "subtext": m_file.name, "tone": "blue"},
                        {"label": "New Marks", "value": str(len(m_prev.new_rows)), "subtext": "Ready to insert", "tone": "green" if len(m_prev.new_rows) else "amber"},
                        {"label": "Conflicts", "value": str(len(m_prev.conflict_rows)), "subtext": "Existing records", "tone": "amber" if len(m_prev.conflict_rows) else "green"},
                        {"label": "Invalid Rows", "value": str(len(m_prev.invalid_rows)), "subtext": "Errors found", "tone": "red" if len(m_prev.invalid_rows) else "green"},
                    ]
                )
                st.dataframe(m_prev.preview_df, use_container_width=True, hide_index=True)
                if not m_prev.invalid_rows.empty:
                    st.download_button(
                        "Download Marks Error Report (CSV)",
                        data=m_prev.invalid_rows.to_csv(index=False).encode("utf-8"),
                        file_name="marks_import_errors.csv",
                        mime="text/csv",
                    )
                allow_ow = st.checkbox("Overwrite conflicting existing marks (audited)", value=False, key="m_ow")
                m_reason = st.text_input("Import Audit Note", value="Faculty marks batch upload", key="m_reason")
                can_commit = (not m_prev.new_rows.empty) or (allow_ow and not m_prev.conflict_rows.empty)
                if st.button("Confirm & Import Validated Marks", type="primary", disabled=not can_commit, key="m_commit"):
                    with get_session() as session:
                        res = commit_bulk_marks_import(
                            session,
                            m_prev,
                            actor_user_id=int(user["user_id"]),
                            file_name=m_file.name,
                            overwrite_conflicts=allow_ow,
                            reason=m_reason,
                        )
                    st.success(f"Marks import complete: {res['inserted']} inserted, {res['updated']} updated.")
                    st.rerun()
            except Exception as exc:
                st.error(f"Marks file validation error: {exc}")

    with tab_bulk_att:
        st.download_button(
            "Download Monthly Attendance Template (CSV)",
            data=att_tpl,
            file_name=f"{sel_row['subject_code']}_{division_code}_attendance_template.csv",
            mime="text/csv",
        )
        a_file = st.file_uploader("Upload Attendance Sheet (.xlsx / .csv)", type=["xlsx", "xls", "csv"], key="bulk_att_up")
        if a_file is not None:
            try:
                with get_session() as session:
                    a_prev = preview_bulk_attendance_import(
                        session,
                        file_name=a_file.name,
                        file_bytes=a_file.getvalue(),
                        subject_id=subject_id,
                        semester_id=semester_id,
                        division_code=division_code,
                    )
                render_kpi_grid(
                    [
                        {"label": "Total Rows", "value": str(a_prev.total_rows), "subtext": a_file.name, "tone": "blue"},
                        {"label": "New Entries", "value": str(len(a_prev.new_rows)), "subtext": "Ready to insert", "tone": "green" if len(a_prev.new_rows) else "amber"},
                        {"label": "Conflicts", "value": str(len(a_prev.conflict_rows)), "subtext": "Existing month rows", "tone": "amber" if len(a_prev.conflict_rows) else "green"},
                        {"label": "Invalid Rows", "value": str(len(a_prev.invalid_rows)), "subtext": "Errors found", "tone": "red" if len(a_prev.invalid_rows) else "green"},
                    ]
                )
                st.dataframe(a_prev.preview_df, use_container_width=True, hide_index=True)
                if not a_prev.invalid_rows.empty:
                    st.download_button(
                        "Download Attendance Error Report (CSV)",
                        data=a_prev.invalid_rows.to_csv(index=False).encode("utf-8"),
                        file_name="attendance_import_errors.csv",
                        mime="text/csv",
                    )
                allow_att_ow = st.checkbox("Overwrite conflicting existing attendance (audited)", value=False, key="a_ow")
                a_reason = st.text_input("Import Audit Note", value="Monthly attendance batch upload", key="a_reason")
                can_att_commit = (not a_prev.new_rows.empty) or (allow_att_ow and not a_prev.conflict_rows.empty)
                if st.button("Confirm & Import Attendance", type="primary", disabled=not can_att_commit, key="a_commit"):
                    with get_session() as session:
                        res = commit_bulk_attendance_import(
                            session,
                            a_prev,
                            actor_user_id=int(user["user_id"]),
                            file_name=a_file.name,
                            overwrite_conflicts=allow_att_ow,
                            reason=a_reason,
                        )
                    st.success(f"Attendance import complete: {res['inserted']} inserted, {res['updated']} updated.")
                    st.rerun()
            except Exception as exc:
                st.error(f"Attendance file validation error: {exc}")


render()
