"""HOD Executive Department Analytics Dashboard (Module F)."""

import pandas as pd
import streamlit as st

from analytics import (
    build_division_comparison_chart,
    build_monthly_attendance_chart,
    build_semester_progress_chart,
    build_subject_pass_chart,
    compute_student_sgpa_table,
    evaluate_student_risks,
    get_department_summary_kpis,
    get_filter_options,
    get_monthly_attendance_df,
    get_performance_records_df,
)
from config.constants import UserRole
from database.connection import get_session
from ui import inject_saas_theme, render_kpi_grid, render_page_header, require_role


def render() -> None:
    theme = inject_saas_theme()
    require_role(UserRole.HOD.value, UserRole.ADMIN.value)

    render_page_header(
        "Department Executive Dashboard",
        "APSIT — Computer Science & Engineering (Data Science) | Real database-driven analytics",
        badge_text="HOD Analytics",
        badge_tone="blue",
    )

    with get_session() as session:
        opts = get_filter_options(session)
        dept_kpis = get_department_summary_kpis(session)

        f1, f2, f3, f4 = st.columns(4)
        year_map = {"All Years": None, **{y["label"]: y["id"] for y in opts["academic_years"]}}
        sel_year_label = f1.selectbox("Academic Year", list(year_map.keys()), index=0)
        sel_year_id = year_map[sel_year_label]

        sem_choices = [
            s for s in opts["semesters"] if sel_year_id is None or s["academic_year_id"] == sel_year_id
        ]
        sem_map = {"All Semesters": None, **{s["label"]: s["id"] for s in sem_choices}}
        sel_sem_label = f2.selectbox("Semester", list(sem_map.keys()), index=0)
        sel_sem_id = sem_map[sel_sem_label]

        div_codes = sorted({d["division_code"] for d in opts["divisions"]})
        sel_div = f3.selectbox("Division", ["All", "Unassigned", *div_codes], index=0)

        sub_choices = [
            sub for sub in opts["subjects"] if sel_sem_id is None or sub["semester_id"] == sel_sem_id
        ]
        sub_map = {"All Subjects": None, **{sub["label"]: sub["id"] for sub in sub_choices}}
        sel_sub_label = f4.selectbox("Subject", list(sub_map.keys()), index=0)
        sel_sub_id = sub_map[sel_sub_label]

        perf_df = get_performance_records_df(
            session,
            academic_year_id=sel_year_id,
            semester_id=sel_sem_id,
            division_code=sel_div,
            subject_id=sel_sub_id,
        )
        all_perf_df = get_performance_records_df(session)
        att_df = get_monthly_attendance_df(
            session, semester_id=sel_sem_id, division_code=sel_div
        )
        risk_df = evaluate_student_risks(session, all_perf_df) if not all_perf_df.empty else pd.DataFrame()

    graded_df = perf_df[perf_df["result_status"].isin(["PASS", "FAIL_KT", "ABSENT"])] if not perf_df.empty else pd.DataFrame()
    total_graded = len(graded_df)
    pass_count = int((graded_df["result_status"] == "PASS").sum()) if total_graded else 0
    pass_pct = round(pass_count / total_graded * 100.0, 1) if total_graded else None
    kt_count = int((graded_df["result_status"] == "FAIL_KT").sum()) if total_graded else 0

    sgpa_df = compute_student_sgpa_table(perf_df) if not perf_df.empty else pd.DataFrame()
    sgpa_series = sgpa_df["sgpa"].dropna() if not sgpa_df.empty else pd.Series(dtype=float)
    avg_sgpa = round(float(sgpa_series.mean()), 2) if not sgpa_series.empty else None

    unassigned = dept_kpis["unassigned_students"]
    div_sub = f"{unassigned} unassigned" if unassigned else "A1 • A2 • A3"
    pass_tone = None
    if pass_pct is not None:
        pass_tone = "green" if pass_pct >= 80 else ("amber" if pass_pct >= 65 else "red")

    render_kpi_grid(
        [
            {"label": "Total Students", "value": str(dept_kpis["total_students"]), "subtext": "Verified PDF roster", "tone": "blue"},
            {"label": "Faculty Members", "value": str(dept_kpis["total_faculty"]), "subtext": "CSE (Data Science)"},
            {"label": "Divisions Configured", "value": str(dept_kpis["active_divisions"]), "subtext": div_sub, "tone": "amber" if unassigned else "green"},
            {"label": "Pass Percentage", "value": f"{pass_pct:.1f}%" if pass_pct is not None else "—", "subtext": f"{pass_count}/{total_graded} cleared" if pass_pct is not None else "Awaiting marks", "tone": pass_tone},
            {"label": "Average SGPA", "value": f"{avg_sgpa:.2f}" if avg_sgpa is not None else "—", "subtext": "Scale of 10.0" if avg_sgpa is not None else "Awaiting grades"},
            {"label": "KT / Backlog Records", "value": str(kt_count), "subtext": "Filtered scope" if total_graded else "No marks yet"},
        ]
    )

    if perf_df.empty or (total_graded == 0 and att_df.empty):
        st.info(
            "All **126 students** from the APSIT CSE-DS roster are loaded with empty academic fields. "
            "Use **Student Management & Import** (Admin) to assign divisions (`A1`/`A2`/`A3`) and semesters, and **Marks & Attendance** (Faculty/Admin) to enter or upload real academic data."
        )
        return

    all_sgpa_df = compute_student_sgpa_table(all_perf_df)

    c1, c2 = st.columns(2)
    with c1:
        if not sgpa_df.empty and (sgpa_df["sgpa"].notna().any() or sgpa_df["attendance_pct"].notna().any()):
            st.plotly_chart(build_division_comparison_chart(sgpa_df, theme), use_container_width=True)
    with c2:
        if total_graded > 0:
            st.plotly_chart(build_subject_pass_chart(graded_df, theme), use_container_width=True)

    c3, c4 = st.columns(2)
    with c3:
        if not att_df.empty:
            st.plotly_chart(build_monthly_attendance_chart(att_df, theme), use_container_width=True)
    with c4:
        if not all_sgpa_df.empty and all_sgpa_df["sgpa"].notna().any():
            st.plotly_chart(build_semester_progress_chart(all_sgpa_df, theme), use_container_width=True)

    tab_top, tab_support = st.tabs(["Top Performing Students", "Students Requiring Academic Support"])
    with tab_top:
        graded_sgpa = sgpa_df[sgpa_df["sgpa"].notna()]
        if graded_sgpa.empty:
            st.info("No graded marks uploaded yet.")
        else:
            top_df = (
                graded_sgpa.sort_values(["sgpa", "avg_percentage"], ascending=False)
                .head(15)[["student_uid", "roll_number", "student_name", "division_code", "sem_number", "sgpa", "avg_percentage", "attendance_pct"]]
                .rename(
                    columns={
                        "student_uid": "Student ID",
                        "roll_number": "Roll No",
                        "student_name": "Name",
                        "division_code": "Division",
                        "sem_number": "Sem",
                        "sgpa": "SGPA",
                        "avg_percentage": "Avg %",
                        "attendance_pct": "Attendance %",
                    }
                )
            )
            st.dataframe(top_df, use_container_width=True, hide_index=True)

    with tab_support:
        if risk_df.empty:
            st.info("No risk evaluations available yet.")
        else:
            flagged = risk_df[risk_df["risk_level"].isin(["Critical", "Watchlist"])]
            if sel_div != "All":
                flagged = flagged[flagged["division_code"] == sel_div]
            if flagged.empty:
                st.success("No students are currently flagged under Critical or Watchlist thresholds.")
            else:
                st.dataframe(
                    flagged[
                        ["student_uid", "roll_number", "student_name", "division_code", "risk_level", "attendance_pct", "latest_sgpa", "total_kts", "reasons"]
                    ].rename(
                        columns={
                            "student_uid": "Student ID",
                            "roll_number": "Roll No",
                            "student_name": "Name",
                            "division_code": "Div",
                            "risk_level": "Risk",
                            "attendance_pct": "Attendance %",
                            "latest_sgpa": "Latest SGPA",
                            "total_kts": "KTs",
                            "reasons": "Triggered Risk Rules",
                        }
                    ),
                    use_container_width=True,
                    hide_index=True,
                )


render()
