"""Student Personal Academic Dashboard (Module D)."""

import pandas as pd
import streamlit as st
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from analytics import (
    build_monthly_attendance_chart,
    build_semester_progress_chart,
    build_student_subject_bar,
    compute_student_sgpa_table,
    evaluate_student_risks,
    get_monthly_attendance_df,
    get_performance_records_df,
)
from config.constants import UserRole
from database.connection import get_session
from models import Semester, Student
from services.exam_engine import compute_sgpa
from ui import inject_saas_theme, render_kpi_grid, render_page_header, require_role


def render() -> None:
    theme = inject_saas_theme()
    user = require_role(UserRole.STUDENT.value, UserRole.HOD.value, UserRole.ADMIN.value)

    with get_session() as session:
        if user.get("role") == UserRole.STUDENT.value:
            target_student_id = user.get("student_id")
            if not target_student_id:
                st.error("Student profile is not linked to this account.")
                return
        else:
            students = session.scalars(
                select(Student)
                .options(joinedload(Student.current_division))
                .order_by(Student.sr_no.asc().nullslast(), Student.student_uid.asc())
            ).all()
            if not students:
                st.info("No students found in database.")
                return
            options = {
                f"Sr.{s.sr_no or '—'} | {s.student_uid} — {s.full_name} ({s.current_division.division_code if s.current_division else 'Unassigned'})": s.id
                for s in students
            }
            sel_label = st.selectbox("Inspect Student Profile", list(options.keys()))
            target_student_id = int(options[sel_label])

        stu_obj = session.scalar(
            select(Student)
            .options(
                joinedload(Student.current_division),
                joinedload(Student.current_semester).joinedload(Semester.academic_year),
            )
            .where(Student.id == target_student_id)
        )
        if stu_obj is None:
            st.error("Student record not found.")
            return

        all_perf_df = get_performance_records_df(session)
        stu_df = (
            all_perf_df[all_perf_df["student_id"] == target_student_id].copy()
            if not all_perf_df.empty
            else pd.DataFrame()
        )
        risk_df = evaluate_student_risks(session, stu_df) if not stu_df.empty else pd.DataFrame()
        att_trend_df = get_monthly_attendance_df(session, student_id=int(target_student_id))

    div_label = stu_obj.current_division.division_code if stu_obj.current_division else "Unassigned"
    sem_label = (
        f"Sem {stu_obj.current_semester.sem_number}"
        if stu_obj.current_semester
        else "Unassigned"
    )
    render_page_header(
        f"{stu_obj.full_name} — Academic Portal",
        f"Student ID: {stu_obj.student_uid} • Email: {stu_obj.email} • Division: {div_label} • Roll No: {stu_obj.roll_number or '—'} • Semester: {sem_label}",
        badge_text="Student Dashboard",
        badge_tone="blue",
    )

    if stu_df.empty:
        render_kpi_grid(
            [
                {"label": "Enrolled Subjects", "value": "0", "subtext": "Awaiting semester enrollment"},
                {"label": "Average Marks", "value": "—", "subtext": "No marks uploaded"},
                {"label": "Latest SGPA", "value": "—", "subtext": "No graded subjects"},
                {"label": "Cumulative CGPA", "value": "—", "subtext": "No graded subjects"},
                {"label": "Attendance", "value": "—", "subtext": "No attendance recorded"},
                {"label": "Active KTs", "value": "0", "subtext": "Pending real data"},
            ]
        )
        st.info(
            "Your verified profile is active. No semester subjects, marks, or attendance have been uploaded yet — academic fields remain empty until real data is provided."
        )
        return

    sgpa_df = compute_student_sgpa_table(stu_df).sort_values("sem_number")
    latest_sem = int(stu_df["sem_number"].max())
    latest_sgpa_val = sgpa_df.iloc[-1]["sgpa"] if not sgpa_df.empty else None
    pairs = [
        (int(r["credits"]), float(r["grade_point"]))
        for _, r in stu_df.iterrows()
        if pd.notna(r["grade_point"])
    ]
    cgpa_val: float | None = compute_sgpa(pairs) if pairs else None
    avg_pct = (
        round(float(stu_df["percentage"].mean()), 1)
        if stu_df["percentage"].notna().any()
        else None
    )
    cond = int(stu_df["lectures_conducted"].sum())
    att = int(stu_df["lectures_attended"].sum())
    att_pct: float | None = round(att / cond * 100.0, 1) if cond > 0 else None
    kt_count = int((stu_df["result_status"] == "FAIL_KT").sum())

    att_tone = None
    if att_pct is not None:
        att_tone = "green" if att_pct >= 75 else ("amber" if att_pct >= 65 else "red")
    kt_tone = "green" if kt_count == 0 else "red"

    render_kpi_grid(
        [
            {"label": "Total Subjects", "value": str(len(stu_df)), "subtext": f"Across {stu_df['sem_number'].nunique()} sem(s)"},
            {"label": "Average Marks", "value": f"{avg_pct:.1f}%" if avg_pct is not None else "—", "subtext": "Real marks aggregate" if avg_pct is not None else "Awaiting marks"},
            {"label": f"Sem {latest_sem} SGPA", "value": f"{latest_sgpa_val:.2f}" if pd.notna(latest_sgpa_val) else "—", "subtext": "Current term", "tone": "blue" if pd.notna(latest_sgpa_val) else None},
            {"label": "Cumulative CGPA", "value": f"{cgpa_val:.2f}" if cgpa_val is not None else "—", "subtext": "Scale of 10.0" if cgpa_val is not None else "Awaiting grades"},
            {"label": "Attendance", "value": f"{att_pct:.1f}%" if att_pct is not None else "—", "subtext": f"{att}/{cond} lectures" if att_pct is not None else "Awaiting attendance", "tone": att_tone},
            {"label": "Active KTs", "value": str(kt_count), "subtext": "Backlog subjects", "tone": kt_tone},
        ]
    )

    sem_list = sorted(stu_df["sem_number"].unique().tolist(), reverse=True)
    selected_sem = st.selectbox("View Semester Marks", sem_list, format_func=lambda s: f"Semester {s}")
    sem_df = stu_df[stu_df["sem_number"] == selected_sem]

    if sem_df["percentage"].notna().any() or sgpa_df["sgpa"].notna().any():
        c1, c2 = st.columns(2)
        with c1:
            if sem_df["percentage"].notna().any():
                st.plotly_chart(build_student_subject_bar(sem_df, theme), use_container_width=True)
            else:
                st.info("No graded marks uploaded for this semester yet.")
        with c2:
            if sgpa_df["sgpa"].notna().any():
                st.plotly_chart(build_semester_progress_chart(sgpa_df, theme), use_container_width=True)

    c3, c4 = st.columns([1.3, 1.0])
    with c3:
        if not att_trend_df.empty:
            sem_att = att_trend_df[att_trend_df["sem_number"] == selected_sem]
            if not sem_att.empty:
                st.plotly_chart(build_monthly_attendance_chart(sem_att, theme), use_container_width=True)
        else:
            st.info("No monthly attendance uploaded yet.")
    with c4:
        st.subheader("Academic Strengths, Weaknesses & Risk Tips")
        graded_sem = sem_df[sem_df["percentage"].notna()]
        if not graded_sem.empty:
            strong = graded_sem.sort_values("percentage", ascending=False).head(2)
            weak = graded_sem.sort_values("percentage", ascending=True).head(2)
            st.markdown(
                "**Strengths:** "
                + ", ".join(f"{r['subject_code']} ({r['percentage']:.1f}%)" for _, r in strong.iterrows())
            )
            st.markdown(
                "**Focus Areas:** "
                + ", ".join(f"{r['subject_code']} ({r['percentage']:.1f}%)" for _, r in weak.iterrows())
            )
        if not risk_df.empty:
            r_row = risk_df.iloc[0]
            if r_row["risk_level"] == "Critical":
                st.error(f"**Risk Status: Critical** — {r_row['reasons']}\n\n**Guidance:** {r_row['suggestions']}")
            elif r_row["risk_level"] == "Watchlist":
                st.warning(f"**Risk Status: Watchlist** — {r_row['reasons']}\n\n**Guidance:** {r_row['suggestions']}")
            elif r_row["risk_level"] == "Awaiting Data":
                st.info(f"**Risk Status: Awaiting Data** — {r_row['reasons']}")
            else:
                st.success(f"**Risk Status: On Track** — {r_row['reasons']}")

    st.subheader(f"Semester {selected_sem} Enrolled Subjects & Marks")
    st.dataframe(
        sem_df[
            [
                "subject_code",
                "subject_name",
                "credits",
                "ia1_marks",
                "ia2_marks",
                "ia_final",
                "ese_marks",
                "tw_marks",
                "pr_or_marks",
                "total_marks",
                "percentage",
                "grade_letter",
                "grade_point",
                "result_status",
                "attendance_pct",
            ]
        ].rename(
            columns={
                "subject_code": "Code",
                "subject_name": "Subject",
                "credits": "Credits",
                "ia1_marks": "IA1",
                "ia2_marks": "IA2",
                "ia_final": "IA Final",
                "ese_marks": "ESE",
                "tw_marks": "TW",
                "pr_or_marks": "PR/OR",
                "total_marks": "Total",
                "percentage": "%",
                "grade_letter": "Grade",
                "grade_point": "GP",
                "result_status": "Result",
                "attendance_pct": "Attendance %",
            }
        ),
        use_container_width=True,
        hide_index=True,
    )


render()
