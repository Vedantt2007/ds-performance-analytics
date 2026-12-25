"""Role-scoped PDF & Excel Reports Center (Module I)."""

import pandas as pd
import streamlit as st
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from analytics import (
    compute_student_sgpa_table,
    evaluate_student_risks,
    get_department_summary_kpis,
    get_faculty_assignments_df,
    get_filter_options,
    get_performance_records_df,
    get_student_directory_df,
)
from config.constants import UserRole
from database.connection import get_session
from models import Student
from reports import export_sheets_to_excel_bytes, generate_institutional_pdf_report
from ui import inject_saas_theme, render_page_header, require_role


def render() -> None:
    inject_saas_theme()
    user = require_role(
        UserRole.ADMIN.value, UserRole.HOD.value, UserRole.FACULTY.value, UserRole.STUDENT.value
    )
    role = str(user.get("role"))

    render_page_header(
        "Reports & Exports Center",
        "Generate and download institutional PDF and Excel (.xlsx) reports scoped to your role",
        badge_text="Module I",
        badge_tone="blue",
    )

    with get_session() as session:
        opts = get_filter_options(session)
        dept_kpis = get_department_summary_kpis(session)

        if role == UserRole.STUDENT.value:
            report_types = ["Individual Student Report"]
        elif role == UserRole.FACULTY.value:
            report_types = ["Subject-Wise Report"]
        else:
            report_types = [
                "Department Performance Report",
                "Division-Wise Report",
                "Semester Report",
                "Subject-Wise Report",
                "Individual Student Report",
            ]

        chosen_type = st.selectbox("Select Report Type", report_types)
        report_df = pd.DataFrame()
        extra_sheets: dict[str, pd.DataFrame] = {}
        summary_items: list[tuple[str, str]] = []
        title = chosen_type
        subtitle = "APSIT CSE (Data Science)"

        if chosen_type == "Individual Student Report":
            if role == UserRole.STUDENT.value:
                stu_id = int(user["student_id"])
            else:
                students = session.scalars(
                    select(Student)
                    .options(joinedload(Student.current_division))
                    .order_by(Student.sr_no.asc().nullslast(), Student.student_uid.asc())
                ).all()
                s_map = {
                    f"Sr.{s.sr_no or '—'} | {s.student_uid} — {s.full_name}": s.id
                    for s in students
                }
                sel_s = st.selectbox("Select Student", list(s_map.keys()))
                stu_id = int(s_map[sel_s])

            stu_obj = session.scalar(
                select(Student).options(joinedload(Student.current_division), joinedload(Student.current_semester)).where(Student.id == stu_id)
            )
            perf_df = get_performance_records_df(session)
            stu_perf = perf_df[perf_df["student_id"] == stu_id] if not perf_df.empty else pd.DataFrame()

            if stu_obj is not None:
                title = f"Student Academic Report — {stu_obj.full_name}"
                subtitle = f"ID: {stu_obj.student_uid} | Email: {stu_obj.email}"
                summary_items = [
                    ("Student ID", stu_obj.student_uid),
                    ("Division", stu_obj.current_division.division_code if stu_obj.current_division else "Unassigned"),
                    ("Roll No", stu_obj.roll_number or "—"),
                    ("Semester", f"Sem {stu_obj.current_semester.sem_number}" if stu_obj.current_semester else "Unassigned"),
                    ("Status", stu_obj.status),
                    ("Subjects Recorded", str(len(stu_perf))),
                ]
            if not stu_perf.empty:
                report_df = stu_perf[
                    ["sem_number", "subject_code", "subject_name", "ia_final", "ese_marks", "tw_marks", "pr_or_marks", "total_marks", "percentage", "grade_letter", "result_status", "attendance_pct"]
                ].rename(
                    columns={
                        "sem_number": "Sem",
                        "subject_code": "Code",
                        "subject_name": "Subject",
                        "ia_final": "IA",
                        "ese_marks": "ESE",
                        "tw_marks": "TW",
                        "pr_or_marks": "PR/OR",
                        "total_marks": "Total",
                        "percentage": "%",
                        "grade_letter": "Grade",
                        "result_status": "Result",
                        "attendance_pct": "Att %",
                    }
                )
            extra_sheets = {"Student_Marks": report_df}

        elif chosen_type == "Subject-Wise Report":
            fac_scope = user.get("faculty_id") if role == UserRole.FACULTY.value else None
            assign_df = get_faculty_assignments_df(session, faculty_id=fac_scope)
            if assign_df.empty:
                st.warning("No subject assignments available.")
                return
            assign_df["lbl"] = (
                "Sem " + assign_df["sem_number"].astype(str) + " | " + assign_df["subject_code"] + " (" + assign_df["division_code"] + ")"
            )
            sel_a = st.selectbox("Select Subject & Division", assign_df["lbl"].tolist())
            row_a = assign_df[assign_df["lbl"] == sel_a].iloc[0]
            perf_df = get_performance_records_df(
                session,
                semester_id=int(row_a["semester_id"]),
                division_code=str(row_a["division_code"]),
                subject_id=int(row_a["subject_id"]),
            )
            title = f"Subject Report — {row_a['subject_code']} ({row_a['division_code']})"
            subtitle = f"{row_a['subject_name']} | Faculty: {row_a['faculty_name']}"
            summary_items = [
                ("Subject", f"{row_a['subject_code']} — {row_a['subject_name']}"),
                ("Division", str(row_a["division_code"])),
                ("Enrolled", str(len(perf_df))),
            ]
            if not perf_df.empty:
                report_df = perf_df[
                    ["student_uid", "roll_number", "student_name", "ia1_marks", "ia2_marks", "ese_marks", "total_marks", "percentage", "grade_letter", "result_status", "attendance_pct"]
                ]
            extra_sheets = {"Subject_Performance": report_df}

        elif chosen_type == "Division-Wise Report":
            div_codes = sorted({d["division_code"] for d in opts["divisions"]})
            sel_div = st.selectbox("Select Division", ["All", "Unassigned", *div_codes])
            dir_df = get_student_directory_df(session, division_code=sel_div)
            title = f"Division Roster & Summary — {sel_div}"
            subtitle = "APSIT CSE (Data Science) Division Report"
            summary_items = [("Division", sel_div), ("Students", str(len(dir_df)))]
            report_df = dir_df
            extra_sheets = {"Division_Students": report_df}

        elif chosen_type == "Semester Report":
            sem_map = {s["label"]: s["id"] for s in opts["semesters"]}
            sel_sem = st.selectbox("Select Semester", list(sem_map.keys()))
            sem_id = int(sem_map[sel_sem])
            perf_df = get_performance_records_df(session, semester_id=sem_id)
            sgpa_df = compute_student_sgpa_table(perf_df)
            title = f"Semester Report — {sel_sem}"
            subtitle = "Semester-wide student performance summary"
            summary_items = [("Semester", sel_sem), ("Students Enrolled", str(sgpa_df["student_id"].nunique() if not sgpa_df.empty else 0))]
            report_df = sgpa_df
            extra_sheets = {"Semester_SGPA": sgpa_df, "Raw_Enrollments": perf_df}

        else:  # Department Performance Report
            dir_df = get_student_directory_df(session)
            perf_df = get_performance_records_df(session)
            risk_df = evaluate_student_risks(session, perf_df) if not perf_df.empty else pd.DataFrame()
            title = "Department Performance Report — CSE (Data Science)"
            subtitle = "Executive summary of student roster, divisions, and academic records"
            summary_items = [
                ("Total Students", str(dept_kpis["total_students"])),
                ("Unassigned Divisions", str(dept_kpis["unassigned_students"])),
                ("Active Faculty", str(dept_kpis["total_faculty"])),
            ]
            report_df = dir_df
            extra_sheets = {
                "Student_Directory": dir_df,
                "Performance_Records": perf_df,
                "Risk_Analysis": risk_df,
            }

    st.subheader("Report Preview")
    st.dataframe(report_df.head(50) if not report_df.empty else pd.DataFrame({"Status": ["No records available yet"]}), use_container_width=True, hide_index=True)

    pdf_bytes = generate_institutional_pdf_report(
        title=title,
        subtitle=subtitle,
        summary_items=summary_items,
        df=report_df,
        landscape_mode=True,
    )
    xlsx_bytes = export_sheets_to_excel_bytes(extra_sheets or {"Report": report_df}, report_title=title)

    c1, c2 = st.columns(2)
    slug = chosen_type.lower().replace(" ", "_")
    c1.download_button(
        "Download PDF Report (.pdf)",
        data=pdf_bytes,
        file_name=f"apsit_ds_{slug}.pdf",
        mime="application/pdf",
        type="primary",
        use_container_width=True,
    )
    c2.download_button(
        "Download Excel Workbook (.xlsx)",
        data=xlsx_bytes,
        file_name=f"apsit_ds_{slug}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )


render()
