"""Faculty Subject Analytics Dashboard (Module E)."""

import pandas as pd
import streamlit as st

from analytics import (
    build_marks_distribution_chart,
    build_monthly_attendance_chart,
    get_faculty_assignments_df,
    get_monthly_attendance_df,
    get_performance_records_df,
)
from config.constants import UserRole
from database.connection import get_session
from ui import inject_saas_theme, render_kpi_grid, render_page_header, require_role


def render() -> None:
    theme = inject_saas_theme()
    user = require_role(UserRole.FACULTY.value, UserRole.HOD.value, UserRole.ADMIN.value)

    render_page_header(
        "Faculty Subject Workspace",
        "Subject-wise student performance, marks distribution, pass rate, and attendance monitoring",
        badge_text="Faculty Analytics",
        badge_tone="green",
    )

    faculty_scope = user.get("faculty_id") if user.get("role") == UserRole.FACULTY.value else None

    with get_session() as session:
        assign_df = get_faculty_assignments_df(session, faculty_id=faculty_scope)
        if assign_df.empty:
            st.warning("No subjects are currently assigned to your account.")
            return

        assign_df["label"] = (
            "Sem "
            + assign_df["sem_number"].astype(str)
            + " | "
            + assign_df["subject_code"]
            + " ("
            + assign_df["division_code"]
            + ") — "
            + assign_df["subject_name"]
        )
        selected_label = st.selectbox("Select Assigned Subject & Division", assign_df["label"].tolist())
        sel_row = assign_df[assign_df["label"] == selected_label].iloc[0]

        perf_df = get_performance_records_df(
            session,
            semester_id=int(sel_row["semester_id"]),
            division_code=str(sel_row["division_code"]),
            subject_id=int(sel_row["subject_id"]),
        )
        att_df = get_monthly_attendance_df(
            session,
            semester_id=int(sel_row["semester_id"]),
            division_code=str(sel_row["division_code"]),
        )

    if perf_df.empty:
        st.info(
            f"No students are enrolled in **{sel_row['subject_code']} ({sel_row['division_code']})** yet. "
            "Admin must first assign students to this division and semester."
        )
        return

    graded_pct = perf_df["percentage"].dropna()
    avg_pct = round(float(graded_pct.mean()), 1) if not graded_pct.empty else None
    max_pct = round(float(graded_pct.max()), 1) if not graded_pct.empty else None
    min_pct = round(float(graded_pct.min()), 1) if not graded_pct.empty else None

    graded_rows = perf_df[perf_df["result_status"].isin(["PASS", "FAIL_KT", "ABSENT"])]
    pass_cnt = int((graded_rows["result_status"] == "PASS").sum()) if not graded_rows.empty else 0
    pass_rate = round(pass_cnt / len(graded_rows) * 100.0, 1) if not graded_rows.empty else None

    att_valid = perf_df[perf_df["attendance_pct"].notna()]
    defaulters_cnt = int((att_valid["attendance_pct"] < 75.0).sum()) if not att_valid.empty else 0

    pass_tone = None
    if pass_rate is not None:
        pass_tone = "green" if pass_rate >= 80 else ("amber" if pass_rate >= 65 else "red")
    d_tone = "green" if defaulters_cnt == 0 else ("amber" if defaulters_cnt <= 5 else "red")

    render_kpi_grid(
        [
            {"label": "Enrolled Students", "value": str(len(perf_df)), "subtext": f"Div {sel_row['division_code']}"},
            {"label": "Class Average", "value": f"{avg_pct:.1f}%" if avg_pct is not None else "—", "subtext": sel_row["subject_code"], "tone": "blue" if avg_pct is not None else None},
            {"label": "Highest / Lowest", "value": f"{max_pct:.0f}% / {min_pct:.0f}%" if max_pct is not None else "—", "subtext": "Score spread" if max_pct is not None else "Awaiting marks"},
            {"label": "Pass Rate", "value": f"{pass_rate:.1f}%" if pass_rate is not None else "—", "subtext": f"{pass_cnt}/{len(graded_rows)} passed" if pass_rate is not None else "Awaiting marks", "tone": pass_tone},
            {"label": "Attendance < 75%", "value": str(defaulters_cnt) if not att_valid.empty else "—", "subtext": "Defaulters in class" if not att_valid.empty else "Awaiting attendance", "tone": d_tone if not att_valid.empty else None},
        ]
    )

    c1, c2 = st.columns(2)
    with c1:
        if not graded_pct.empty:
            st.plotly_chart(
                build_marks_distribution_chart(
                    perf_df, theme, f"{sel_row['subject_code']} ({sel_row['division_code']}) Score Distribution"
                ),
                use_container_width=True,
            )
        else:
            st.info("No marks entered yet for this subject.")
    with c2:
        sub_att = att_df[att_df["subject_code"] == sel_row["subject_code"]] if not att_df.empty else pd.DataFrame()
        if not sub_att.empty:
            st.plotly_chart(build_monthly_attendance_chart(sub_att, theme), use_container_width=True)
        else:
            st.info("No monthly attendance recorded yet for this subject.")

    st.subheader("Student-Wise Subject Roster")
    st.dataframe(
        perf_df[
            [
                "roll_number",
                "student_uid",
                "student_name",
                "ia1_marks",
                "ia2_marks",
                "ia_final",
                "ese_marks",
                "tw_marks",
                "pr_or_marks",
                "total_marks",
                "percentage",
                "grade_letter",
                "result_status",
                "attendance_pct",
            ]
        ].rename(
            columns={
                "roll_number": "Roll No",
                "student_uid": "Student ID",
                "student_name": "Name",
                "ia1_marks": "IA1",
                "ia2_marks": "IA2",
                "ia_final": "IA Avg",
                "ese_marks": "ESE",
                "tw_marks": "TW",
                "pr_or_marks": "PR/OR",
                "total_marks": "Total",
                "percentage": "%",
                "grade_letter": "Grade",
                "result_status": "Status",
                "attendance_pct": "Attendance %",
            }
        ),
        use_container_width=True,
        hide_index=True,
    )


render()
