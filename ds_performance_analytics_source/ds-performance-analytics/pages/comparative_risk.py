"""Comparative Analytics (Module G) & Academic Risk Center (Module H)."""

import pandas as pd
import streamlit as st

from analytics import (
    build_division_comparison_chart,
    build_semester_progress_chart,
    compute_student_sgpa_table,
    evaluate_student_risks,
    get_performance_records_df,
)
from config.constants import UserRole
from database.connection import get_session
from ui import inject_saas_theme, render_kpi_grid, render_page_header, require_role


def render() -> None:
    theme = inject_saas_theme()
    require_role(UserRole.HOD.value, UserRole.ADMIN.value)

    render_page_header(
        "Comparative Analytics & Risk Center",
        "Cross-division (A1 vs A2 vs A3), semester trends, challenging subjects, and transparent rule-based risk flags",
        badge_text="Modules G & H",
        badge_tone="amber",
    )

    with get_session() as session:
        perf_df = get_performance_records_df(session)
        risk_df = evaluate_student_risks(session, perf_df) if not perf_df.empty else pd.DataFrame()

    if perf_df.empty:
        st.info(
            "No semester enrollments, marks, or attendance records exist yet. "
            "Assign semesters & subjects in **Student Management** and enter real marks/attendance first."
        )
        return

    sgpa_df = compute_student_sgpa_table(perf_df)
    graded_df = perf_df[perf_df["result_status"].isin(["PASS", "FAIL_KT", "ABSENT"])]

    tab_comp, tab_risk = st.tabs(["Division & Semester Comparison", "Academic Risk Analysis"])

    with tab_comp:
        if graded_df.empty and not perf_df["attendance_pct"].notna().any():
            st.info("Enrollments exist, but marks and attendance have not been uploaded yet.")
        else:
            c1, c2 = st.columns(2)
            with c1:
                if sgpa_df["sgpa"].notna().any() or sgpa_df["attendance_pct"].notna().any():
                    st.plotly_chart(build_division_comparison_chart(sgpa_df, theme), use_container_width=True)
            with c2:
                if sgpa_df["sgpa"].notna().any():
                    st.plotly_chart(build_semester_progress_chart(sgpa_df, theme), use_container_width=True)

            st.subheader("Division Summary Matrix")
            div_summary = (
                perf_df.assign(is_pass=(perf_df["result_status"] == "PASS").astype(int) * 100.0)
                .groupby("division_code", as_index=False)
                .agg(
                    students=("student_id", "nunique"),
                    avg_marks_pct=("percentage", "mean"),
                    pass_pct=("is_pass", "mean"),
                    total_kts=("result_status", lambda s: int((s == "FAIL_KT").sum())),
                    avg_attendance=("attendance_pct", "mean"),
                )
                .round(2)
                .rename(
                    columns={
                        "division_code": "Division",
                        "students": "Students",
                        "avg_marks_pct": "Avg Marks %",
                        "pass_pct": "Pass %",
                        "total_kts": "Total KTs",
                        "avg_attendance": "Avg Attendance %",
                    }
                )
            )
            st.dataframe(div_summary, use_container_width=True, hide_index=True)

            if not graded_df.empty:
                st.subheader("Consistently Challenging Subjects (Sorted by Pass %)")
                bottleneck = (
                    graded_df.assign(is_pass=(graded_df["result_status"] == "PASS").astype(int) * 100.0)
                    .groupby(["sem_number", "subject_code", "subject_name"], as_index=False)
                    .agg(
                        enrolled=("enrollment_id", "count"),
                        avg_pct=("percentage", "mean"),
                        pass_pct=("is_pass", "mean"),
                        kt_count=("result_status", lambda s: int((s == "FAIL_KT").sum())),
                    )
                    .sort_values(["pass_pct", "avg_pct"])
                    .round(2)
                    .rename(
                        columns={
                            "sem_number": "Sem",
                            "subject_code": "Code",
                            "subject_name": "Subject Name",
                            "enrolled": "Enrolled",
                            "avg_pct": "Avg %",
                            "pass_pct": "Pass %",
                            "kt_count": "KT Count",
                        }
                    )
                )
                st.dataframe(bottleneck, use_container_width=True, hide_index=True)

    with tab_risk:
        crit_cnt = int((risk_df["risk_level"] == "Critical").sum())
        watch_cnt = int((risk_df["risk_level"] == "Watchlist").sum())
        ok_cnt = int((risk_df["risk_level"] == "On Track").sum())
        await_cnt = int((risk_df["risk_level"] == "Awaiting Data").sum())

        render_kpi_grid(
            [
                {"label": "Critical Risk", "value": str(crit_cnt), "subtext": "Immediate mentoring", "tone": "red"},
                {"label": "Watchlist", "value": str(watch_cnt), "subtext": "Early warning", "tone": "amber"},
                {"label": "On Track", "value": str(ok_cnt), "subtext": "Healthy indicators", "tone": "green"},
                {"label": "Awaiting Data", "value": str(await_cnt), "subtext": "No marks/attendance yet", "tone": "blue"},
            ]
        )

        fc1, fc2 = st.columns(2)
        sel_risk = fc1.multiselect(
            "Filter by Risk Level",
            ["Critical", "Watchlist", "On Track", "Awaiting Data"],
            default=["Critical", "Watchlist", "Awaiting Data"],
        )
        divs = sorted(risk_df["division_code"].unique().tolist())
        sel_div_r = fc2.selectbox("Filter by Division", ["All", *divs], key="risk_div_filter")

        filtered_risk = risk_df[risk_df["risk_level"].isin(sel_risk)]
        if sel_div_r != "All":
            filtered_risk = filtered_risk[filtered_risk["division_code"] == sel_div_r]

        st.dataframe(
            filtered_risk[
                [
                    "student_uid",
                    "roll_number",
                    "student_name",
                    "division_code",
                    "risk_level",
                    "attendance_pct",
                    "latest_sgpa",
                    "sgpa_delta",
                    "total_kts",
                    "reasons",
                    "suggestions",
                ]
            ].rename(
                columns={
                    "student_uid": "Student ID",
                    "roll_number": "Roll No",
                    "student_name": "Name",
                    "division_code": "Div",
                    "risk_level": "Risk Tier",
                    "attendance_pct": "Attendance %",
                    "latest_sgpa": "Latest SGPA",
                    "sgpa_delta": "SGPA Delta",
                    "total_kts": "Total KTs",
                    "reasons": "Rule Reasons",
                    "suggestions": "Suggested Support",
                }
            ),
            use_container_width=True,
            hide_index=True,
        )


render()
