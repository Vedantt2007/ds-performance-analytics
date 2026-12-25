"""Student Import (PDF/Excel/CSV), Search, Profiles, Division & Semester Management."""

import math
import pandas as pd
import streamlit as st
from sqlalchemy import select
from sqlalchemy.orm import joinedload, selectinload

from analytics import get_filter_options
from config.constants import UserRole
from database.connection import get_session
from models import Enrollment, Mark, Semester, Student, Subject
from services.student_import_service import (
    DEFAULT_STUDENT_PASSWORD,
    commit_student_import,
    extract_students_from_upload,
    validate_and_preview_student_import,
)
from services.student_management_service import (
    assign_division_to_students,
    assign_semester_and_subjects,
    search_students_df,
    update_student_details,
)
from ui import inject_saas_theme, render_kpi_grid, render_page_header, require_role


def render() -> None:
    inject_saas_theme()
    user = require_role(UserRole.ADMIN.value, UserRole.HOD.value, UserRole.FACULTY.value)
    is_admin = user.get("role") == UserRole.ADMIN.value

    render_page_header(
        "Student Import & Management",
        "PDF/Excel/CSV roster import, student search & profiles, Admin division configuration (A1/A2/A3), and semester assignment",
        badge_text="Source of Truth: Roster",
        badge_tone="blue",
    )

    tab_labels = ["Search & Student Profiles"]
    if is_admin:
        tab_labels.extend(
            [
                "Import Roster (PDF / Excel / CSV)",
                "Division Assignment (A1 / A2 / A3)",
                "Semester & Subject Assignment",
            ]
        )

    tabs = st.tabs(tab_labels)

    # ------------------------------------------------------------------
    # TAB 1: SEARCH & PROFILES (Admin, HOD, Faculty)
    # ------------------------------------------------------------------
    with tabs[0]:
        with get_session() as session:
            opts = get_filter_options(session)
            sem_labels = ["All", "Unassigned", *[s["label"] for s in opts["semesters"]]]
            div_codes = sorted({d["division_code"] for d in opts["divisions"]})
            div_labels = ["All", "Unassigned", *div_codes]

            c1, c2, c3, c4 = st.columns([2.2, 1, 1.2, 1])
            q = c1.text_input(
                "Search Student (Name, ID 25107xxx, Sr. No, Roll No, or Email)",
                "",
                key="sm_search_q",
            )
            div_f = c2.selectbox("Division", div_labels, key="sm_div_f")
            sem_f = c3.selectbox("Semester", sem_labels, key="sm_sem_f")
            status_f = c4.selectbox("Status", ["All", "ACTIVE", "GRADUATED", "DROPPED", "YEAR_DOWN"], key="sm_stat_f")

            df = search_students_df(
                session,
                query=q,
                division_filter=div_f,
                semester_filter=sem_f,
                status_filter=status_f,
            )

        total_count = len(df)
        unassigned_div = int((df["Division"] == "Unassigned").sum()) if not df.empty else 0
        assigned_div = total_count - unassigned_div
        unassigned_sem = int((df["Semester"] == "Unassigned").sum()) if not df.empty else 0

        render_kpi_grid(
            [
                {"label": "Matching Students", "value": str(total_count), "subtext": "Preserved original IDs", "tone": "blue"},
                {"label": "Division Assigned", "value": str(assigned_div), "subtext": "A1 / A2 / A3 configured", "tone": "green" if assigned_div else "amber"},
                {"label": "Division Unassigned", "value": str(unassigned_div), "subtext": "Awaiting Admin setup", "tone": "amber" if unassigned_div else "green"},
                {"label": "Semester Unassigned", "value": str(unassigned_sem), "subtext": "Awaiting term setup"},
            ]
        )

        if df.empty:
            st.info("No student records match your current search or filters.")
        else:
            page_size = st.selectbox("Rows per page", [25, 42, 65, 126], index=1, key="sm_page_size")
            total_pages = max(1, math.ceil(len(df) / page_size))
            p_col1, p_col2 = st.columns([1, 4])
            page_num = p_col1.number_input("Page", min_value=1, max_value=total_pages, value=1, step=1, key="sm_page")
            start = (page_num - 1) * page_size
            display_df = df.drop(columns=["id"])
            st.dataframe(display_df.iloc[start : start + page_size], use_container_width=True, hide_index=True)

            p_col2.download_button(
                "Export Filtered Roster (CSV)",
                data=display_df.to_csv(index=False).encode("utf-8"),
                file_name="apsit_ds_students_filtered.csv",
                mime="text/csv",
            )

            # Student Profile Viewer
            st.divider()
            st.subheader("Student Profile Inspector")
            df["picker_label"] = (
                "Sr."
                + df["Sr. No"].astype(str)
                + " | "
                + df["Student ID"]
                + " — "
                + df["Full Name"]
                + " ("
                + df["Division"]
                + ")"
            )
            picked = st.selectbox("Select Student to View Profile", df["picker_label"].tolist(), key="sm_profile_pick")
            picked_id = int(df[df["picker_label"] == picked].iloc[0]["id"])

            with get_session() as session:
                stu = session.scalar(
                    select(Student)
                    .options(
                        joinedload(Student.current_division),
                        joinedload(Student.current_semester).joinedload(Semester.academic_year),
                        joinedload(Student.admission_year),
                        selectinload(Student.enrollments).joinedload(Enrollment.subject),
                        selectinload(Student.enrollments).joinedload(Enrollment.mark),
                    )
                    .where(Student.id == picked_id)
                )

                if stu is not None:
                    p1, p2 = st.columns([1.2, 1.3])
                    with p1:
                        st.markdown(f"**Full Name:** {stu.full_name}")
                        st.markdown(f"**Student ID:** `{stu.student_uid}` &nbsp;|&nbsp; **Sr. No:** `{stu.sr_no or '—'}`")
                        st.markdown(f"**Institute Email:** `{stu.email}`")
                        st.markdown(
                            f"**Division:** `{stu.current_division.division_code if stu.current_division else 'Unassigned'}` &nbsp;|&nbsp; "
                            f"**Roll No:** `{stu.roll_number or '—'}` &nbsp;|&nbsp; **Lab Batch:** `{stu.lab_batch or '—'}`"
                        )
                        sem_txt = (
                            f"Sem {stu.current_semester.sem_number} ({stu.current_semester.academic_year.year_label})"
                            if stu.current_semester and stu.current_semester.academic_year
                            else "Unassigned"
                        )
                        st.markdown(
                            f"**Current Semester:** `{sem_txt}` &nbsp;|&nbsp; **Admission Year:** `{stu.admission_year.year_label}` &nbsp;|&nbsp; **Status:** `{stu.status}`"
                        )
                    with p2:
                        if stu.enrollments:
                            enr_rows = [
                                {
                                    "Subject Code": e.subject.subject_code,
                                    "Subject Name": e.subject.subject_name,
                                    "Total Marks": float(e.mark.total_marks) if e.mark and e.mark.total_marks is not None else "—",
                                    "Grade": e.mark.grade_letter if e.mark and e.mark.grade_letter else "Pending",
                                    "Status": e.mark.result_status if e.mark else "PENDING",
                                }
                                for e in stu.enrollments
                            ]
                            st.dataframe(pd.DataFrame(enr_rows), use_container_width=True, hide_index=True)
                        else:
                            st.info("No semester subjects or marks assigned yet. Academic fields remain empty until real data is provided.")

                    if is_admin:
                        with st.expander("Edit Student Metadata (Audited)"):
                            with st.form(f"edit_stu_form_{stu.id}"):
                                e1, e2, e3 = st.columns(3)
                                fn = e1.text_input("First Name", value=stu.first_name)
                                ln = e2.text_input("Last Name", value=stu.last_name)
                                em = e3.text_input("Institute Email", value=stu.email)
                                e4, e5, e6, e7 = st.columns(4)
                                rn = e4.text_input("Roll Number", value=stu.roll_number or "")
                                lb = e5.text_input("Lab Batch", value=stu.lab_batch or "")
                                st_opt = ["ACTIVE", "GRADUATED", "DROPPED", "YEAR_DOWN"]
                                stat = e6.selectbox("Status", st_opt, index=st_opt.index(stu.status))
                                dse = e7.checkbox("Direct Second Year (DSE)", value=stu.is_dse)
                                reason = st.text_input("Audit Reason", value="Admin student profile update")
                                if st.form_submit_button("Save Profile Changes", type="primary"):
                                    try:
                                        with get_session() as upd_sess:
                                            update_student_details(
                                                upd_sess,
                                                student_id=stu.id,
                                                first_name=fn,
                                                last_name=ln,
                                                email=em,
                                                roll_number=rn,
                                                lab_batch=lb,
                                                status=stat,
                                                is_dse=dse,
                                                actor_user_id=int(user["user_id"]),
                                                reason=reason,
                                            )
                                        st.success("Student profile updated and logged.")
                                        st.rerun()
                                    except Exception as exc:
                                        st.error(f"Update failed: {exc}")

    if not is_admin:
        return

    # ------------------------------------------------------------------
    # TAB 2: IMPORT ROSTER (PDF / EXCEL / CSV)
    # ------------------------------------------------------------------
    with tabs[1]:
        st.info(
            "Upload **DS Dept.pdf**, `.xlsx`, or `.csv`. Existing Student IDs, emails, and Sr. Nos are detected and skipped — existing records are **never** silently overwritten. Divisions and academic fields stay empty until configured."
        )
        uploaded = st.file_uploader(
            "Upload Student Datasheet (.pdf, .xlsx, .csv)",
            type=["pdf", "xlsx", "xls", "csv"],
            key="student_import_uploader",
        )
        if uploaded is not None:
            try:
                raw_df = extract_students_from_upload(uploaded.name, uploaded.getvalue())
                with get_session() as session:
                    opts = get_filter_options(session)
                    preview = validate_and_preview_student_import(session, raw_df)

                render_kpi_grid(
                    [
                        {"label": "Extracted Rows", "value": str(preview.total_rows), "subtext": uploaded.name, "tone": "blue"},
                        {"label": "Valid New Records", "value": str(len(preview.valid_rows)), "subtext": "Ready to import", "tone": "green" if len(preview.valid_rows) else "amber"},
                        {"label": "Duplicates Skipped", "value": str(len(preview.duplicate_rows)), "subtext": "No silent overwrite", "tone": "amber" if len(preview.duplicate_rows) else "green"},
                        {"label": "Invalid Rows", "value": str(len(preview.invalid_rows)), "subtext": "Validation errors", "tone": "red" if len(preview.invalid_rows) else "green"},
                    ]
                )

                pt1, pt2, pt3 = st.tabs(["Preview All Extracted", "Duplicates Skipped", "Validation Errors"])
                with pt1:
                    st.dataframe(preview.raw_preview, use_container_width=True, hide_index=True)
                with pt2:
                    if preview.duplicate_rows.empty:
                        st.success("No duplicate records detected.")
                    else:
                        st.dataframe(preview.duplicate_rows, use_container_width=True, hide_index=True)
                with pt3:
                    if preview.invalid_rows.empty:
                        st.success("Zero validation errors.")
                    else:
                        st.dataframe(preview.invalid_rows, use_container_width=True, hide_index=True)
                        st.download_button(
                            "Download Import Error Report (CSV)",
                            data=preview.invalid_rows.to_csv(index=False).encode("utf-8"),
                            file_name="student_import_errors.csv",
                            mime="text/csv",
                        )

                if not preview.valid_rows.empty:
                    ay_map = {y["label"]: y["id"] for y in opts["academic_years"]}
                    sel_ay = st.selectbox("Admission Academic Year", list(ay_map.keys()), key="imp_ay")
                    if st.button(f"Confirm & Import {len(preview.valid_rows)} Valid Students", type="primary"):
                        with get_session() as session:
                            res = commit_student_import(
                                session,
                                preview,
                                admission_year_id=int(ay_map[sel_ay]),
                                actor_user_id=int(user["user_id"]),
                                file_name=uploaded.name,
                                default_password=DEFAULT_STUDENT_PASSWORD,
                            )
                        st.success(
                            f"Imported {res['inserted']} students (skipped {res['skipped_duplicates']} duplicates, {res['invalid']} invalid)."
                        )
                        st.rerun()
            except Exception as exc:
                st.error(f"Import parsing error: {exc}")

    # ------------------------------------------------------------------
    # TAB 3: ADMIN DIVISION ASSIGNMENT (A1 / A2 / A3)
    # ------------------------------------------------------------------
    with tabs[2]:
        st.info(
            "Divisions (`A1`, `A2`, `A3`) are **not** included in `DS Dept.pdf` and must be explicitly assigned by Admin."
        )
        with get_session() as session:
            opts = get_filter_options(session)
            all_df = search_students_df(session)

        if all_df.empty:
            st.warning("No students imported yet.")
        else:
            div_options = {"Clear Assignment (Unassigned)": None}
            for d in opts["divisions"]:
                div_options[d["label"]] = d["id"]

            d_c1, d_c2, d_c3 = st.columns(3)
            target_div_label = d_c1.selectbox("Target Division", list(div_options.keys()), key="div_assign_target")
            target_div_id = div_options[target_div_label]
            auto_roll = d_c2.checkbox("Auto-generate Roll Numbers (e.g., A1-01)", value=True, disabled=(target_div_id is None))
            roll_start = d_c3.number_input("Starting Roll Sequence", min_value=1, max_value=200, value=1, step=1, disabled=(not auto_roll or target_div_id is None))

            mode = st.radio(
                "Selection Method",
                ["By Sr. No Range (e.g. 1 to 42)", "Manual Student Selection"],
                horizontal=True,
                key="div_select_mode",
            )

            selected_ids: list[int] = []
            if mode.startswith("By Sr. No"):
                r1, r2, r3 = st.columns(3)
                sr_from = r1.number_input("Sr. No From", min_value=1, max_value=500, value=1, step=1)
                sr_to = r2.number_input("Sr. No To", min_value=1, max_value=500, value=42, step=1)
                only_unassigned = r3.checkbox("Only Unassigned Students", value=True)
                numeric_sr = pd.to_numeric(all_df["Sr. No"], errors="coerce")
                mask = (numeric_sr >= sr_from) & (numeric_sr <= sr_to)
                if only_unassigned:
                    mask = mask & (all_df["Division"] == "Unassigned")
                matched = all_df[mask]
                selected_ids = [int(x) for x in matched["id"].tolist()]
                st.caption(f"Matched **{len(selected_ids)}** students in Sr. No range {sr_from}–{sr_to}.")
                if not matched.empty:
                    st.dataframe(matched.drop(columns=["id"]).head(10), use_container_width=True, hide_index=True)
            else:
                all_df["pick"] = all_df["Sr. No"].astype(str) + " | " + all_df["Student ID"] + " — " + all_df["Full Name"] + " (" + all_df["Division"] + ")"
                picked_labels = st.multiselect("Select Students", all_df["pick"].tolist(), key="div_manual_pick")
                selected_ids = [int(x) for x in all_df[all_df["pick"].isin(picked_labels)]["id"].tolist()]

            lab_batch_val = st.text_input("Optional Lab Batch (leave blank if not assigning)", "", key="div_lab_batch")
            div_reason = st.text_input("Audit Reason", value="Admin division assignment", key="div_reason")

            if st.button("Apply Division Configuration", type="primary", disabled=(len(selected_ids) == 0)):
                try:
                    with get_session() as session:
                        cnt = assign_division_to_students(
                            session,
                            student_ids=selected_ids,
                            division_id=target_div_id,
                            actor_user_id=int(user["user_id"]),
                            auto_assign_roll_numbers=auto_roll,
                            roll_start_index=int(roll_start),
                            lab_batch=lab_batch_val or None,
                            reason=div_reason,
                        )
                    st.success(f"Updated division assignment for {cnt} student(s) and recorded audit logs.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Division assignment failed: {exc}")

    # ------------------------------------------------------------------
    # TAB 4: ADMIN SEMESTER & SUBJECT ASSIGNMENT
    # ------------------------------------------------------------------
    with tabs[3]:
        st.info(
            "Assign a Semester and Subjects to students. Enrollments are created with **empty** marks and attendance until faculty upload real data."
        )
        with get_session() as session:
            opts = get_filter_options(session)
            all_df = search_students_df(session)

        if all_df.empty:
            st.warning("No students available.")
        else:
            sem_map = {s["label"]: s["id"] for s in opts["semesters"]}
            sel_sem_lbl = st.selectbox("Target Semester", list(sem_map.keys()), key="sem_assign_target")
            sel_sem_id = int(sem_map[sel_sem_lbl])

            sem_subjects = [sub for sub in opts["subjects"] if sub["semester_id"] == sel_sem_id]
            sub_map = {sub["label"]: sub["id"] for sub in sem_subjects}
            sel_sub_labels = st.multiselect(
                "Enroll in Subjects (optional)",
                list(sub_map.keys()),
                default=list(sub_map.keys()),
                key="sem_assign_subs",
            )
            sel_sub_ids = [int(sub_map[lbl]) for lbl in sel_sub_labels]

            div_scope = st.selectbox(
                "Target Student Group",
                ["All Students", "Unassigned Division Only", "A1", "A2", "A3"],
                key="sem_div_scope",
            )
            if div_scope == "All Students":
                target_df = all_df
            elif div_scope == "Unassigned Division Only":
                target_df = all_df[all_df["Division"] == "Unassigned"]
            else:
                target_df = all_df[all_df["Division"] == div_scope]

            st.caption(f"Target group contains **{len(target_df)}** student(s).")
            sem_reason = st.text_input("Audit Reason", value="Admin semester enrollment assignment", key="sem_reason")

            if st.button("Assign Semester & Enrollments", type="primary", disabled=target_df.empty):
                try:
                    with get_session() as session:
                        res = assign_semester_and_subjects(
                            session,
                            student_ids=[int(x) for x in target_df["id"].tolist()],
                            semester_id=sel_sem_id,
                            subject_ids=sel_sub_ids,
                            actor_user_id=int(user["user_id"]),
                            reason=sem_reason,
                        )
                    st.success(
                        f"Assigned semester to {res['students_updated']} student(s) and created {res['enrollments_created']} empty enrollment record(s)."
                    )
                    st.rerun()
                except Exception as exc:
                    st.error(f"Semester assignment failed: {exc}")


render()
