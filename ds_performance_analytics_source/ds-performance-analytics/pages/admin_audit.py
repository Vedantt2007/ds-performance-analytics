"""Admin Configuration, Academic Setup CRUD, User Governance & Audit Logs."""

from datetime import date
import json
import pandas as pd
import streamlit as st
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from analytics import get_faculty_assignments_df, get_filter_options
from config.constants import DEFAULT_RISK_THRESHOLDS, UserRole
from database.connection import get_session
from models import ExamScheme, Faculty, Subject, SystemConfig, User
from repositories.audit_repo import list_audit_logs
from services.admin_setup_service import (
    assign_faculty_subject,
    create_academic_year,
    create_division,
    create_exam_scheme,
    create_faculty_member,
    create_semester,
    create_subject,
    toggle_user_active,
    update_system_config_json,
)
from ui import inject_saas_theme, render_page_header, require_role


def render() -> None:
    inject_saas_theme()
    user = require_role(UserRole.ADMIN.value, UserRole.HOD.value)
    is_admin = user.get("role") == UserRole.ADMIN.value
    actor_id = int(user["user_id"])

    render_page_header(
        "Academic Setup, Governance & Audit Logs",
        "Manage academic years, semesters, divisions, configurable exam schemes, subjects, faculty assignments, users, and audit logs",
        badge_text="Admin & Governance",
        badge_tone="green",
    )

    tab_cal, tab_schemes, tab_faculty, tab_users_cfg, tab_audit = st.tabs(
        [
            "Academic Calendar & Divisions",
            "Exam Schemes & Subjects",
            "Faculty & Assignments",
            "Users & Risk Thresholds",
            "Audit Trail",
        ]
    )

    with get_session() as session:
        opts = get_filter_options(session)
        schemes = session.scalars(select(ExamScheme).order_by(ExamScheme.id)).all()
        subjects = session.scalars(
            select(Subject).options(joinedload(Subject.semester), joinedload(Subject.exam_scheme)).order_by(Subject.semester_id, Subject.subject_code)
        ).all()
        faculty_list = session.scalars(select(Faculty).order_by(Faculty.employee_code)).all()
        fac_df = get_faculty_assignments_df(session)
        users_list = session.scalars(select(User).options(joinedload(User.role)).order_by(User.id)).all()
        configs = session.scalars(select(SystemConfig).order_by(SystemConfig.config_key)).all()
        audit_rows = list_audit_logs(session, limit=200)

    # ------------------------------------------------------------------
    # TAB 1: ACADEMIC YEARS, SEMESTERS & DIVISIONS
    # ------------------------------------------------------------------
    with tab_cal:
        c1, c2 = st.columns(2)
        with c1:
            st.subheader("Academic Years")
            st.dataframe(pd.DataFrame(opts["academic_years"]), use_container_width=True, hide_index=True)
            if is_admin:
                with st.expander("Add Academic Year"):
                    with st.form("add_ay_form"):
                        ay_lbl = st.text_input("Year Label", placeholder="2027-28")
                        d1, d2 = st.columns(2)
                        s_date = d1.date_input("Start Date", value=date(2027, 7, 15))
                        e_date = d2.date_input("End Date", value=date(2028, 5, 30))
                        is_cur = st.checkbox("Set as Current Academic Year", value=False)
                        if st.form_submit_button("Create Academic Year", type="primary"):
                            try:
                                with get_session() as s:
                                    create_academic_year(s, year_label=ay_lbl, start_date=s_date, end_date=e_date, is_current=is_cur, actor_user_id=actor_id)
                                st.success(f"Created academic year {ay_lbl}.")
                                st.rerun()
                            except Exception as exc:
                                st.error(str(exc))
        with c2:
            st.subheader("Semesters & Divisions")
            st.dataframe(pd.DataFrame(opts["semesters"])[["sem_number", "term_type", "year_label", "is_active"]], use_container_width=True, hide_index=True)
            st.dataframe(pd.DataFrame(opts["divisions"])[["division_code", "program_year", "year_label"]], use_container_width=True, hide_index=True)
            if is_admin:
                with st.expander("Add Semester or Division"):
                    ay_map = {y["label"]: y["id"] for y in opts["academic_years"]}
                    with st.form("add_sem_form"):
                        sel_ay_s = st.selectbox("Academic Year", list(ay_map.keys()), key="sem_ay")
                        sc1, sc2 = st.columns(2)
                        s_num = sc1.number_input("Semester Number", 1, 8, 4)
                        t_type = sc2.selectbox("Term Type", ["ODD", "EVEN"])
                        s_act = st.checkbox("Set as Active Semester", value=False)
                        if st.form_submit_button("Create Semester"):
                            try:
                                with get_session() as s:
                                    create_semester(s, academic_year_id=int(ay_map[sel_ay_s]), sem_number=int(s_num), term_type=t_type, is_active=s_act, actor_user_id=actor_id)
                                st.success(f"Created Semester {s_num}.")
                                st.rerun()
                            except Exception as exc:
                                st.error(str(exc))

                    with st.form("add_div_form"):
                        sel_ay_d = st.selectbox("Academic Year", list(ay_map.keys()), key="div_ay")
                        dc1, dc2 = st.columns(2)
                        d_code = dc1.text_input("Division Code", placeholder="A4")
                        p_yr = dc2.number_input("Program Year (1=FE .. 4=BE)", 1, 4, 2)
                        if st.form_submit_button("Create Division"):
                            try:
                                with get_session() as s:
                                    create_division(s, academic_year_id=int(ay_map[sel_ay_d]), division_code=d_code, program_year=int(p_yr), actor_user_id=actor_id)
                                st.success(f"Created Division {d_code.upper()}.")
                                st.rerun()
                            except Exception as exc:
                                st.error(str(exc))

    # ------------------------------------------------------------------
    # TAB 2: EXAM SCHEMES & SUBJECTS
    # ------------------------------------------------------------------
    with tab_schemes:
        st.subheader("Configured Examination Schemes")
        sch_df = pd.DataFrame(
            [
                {
                    "Scheme Name": s.scheme_name,
                    "IA1": s.ia1_max,
                    "IA2": s.ia2_max,
                    "IA Rule": s.ia_agg_rule,
                    "ESE": s.ese_max,
                    "TW": s.tw_max,
                    "PR/OR": s.pr_or_max,
                    "Min Pass %": float(s.min_pass_pct),
                    "Component Pass Req": s.component_pass_req,
                    "Credits": s.credits,
                }
                for s in schemes
            ]
        )
        st.dataframe(sch_df, use_container_width=True, hide_index=True)

        if is_admin:
            with st.expander("Add Configurable Exam Scheme"):
                with st.form("add_scheme_form"):
                    sc_name = st.text_input("Scheme Name", placeholder="MU_THEORY_80_20_PR_50")
                    x1, x2, x3, x4, x5 = st.columns(5)
                    ia1_m = x1.number_input("IA1 Max", 0, 50, 20)
                    ia2_m = x2.number_input("IA2 Max", 0, 50, 20)
                    ese_m = x3.number_input("ESE Max", 0, 100, 80)
                    tw_m = x4.number_input("TW Max", 0, 100, 25)
                    pr_m = x5.number_input("PR/OR Max", 0, 100, 25)
                    y1, y2, y3, y4 = st.columns(4)
                    ia_rule = y1.selectbox("IA Aggregation Rule", ["AVG", "BEST", "SUM", "NONE"])
                    min_p = y2.number_input("Min Pass %", 0.0, 100.0, 40.0)
                    creds = y3.number_input("Credits", 0, 10, 4)
                    comp_req = y4.checkbox("Require Pass Per Component", value=True)
                    if st.form_submit_button("Create Exam Scheme", type="primary"):
                        try:
                            with get_session() as s:
                                create_exam_scheme(
                                    s,
                                    scheme_name=sc_name,
                                    ia1_max=int(ia1_m),
                                    ia2_max=int(ia2_m),
                                    ia_agg_rule=ia_rule,
                                    ese_max=int(ese_m),
                                    tw_max=int(tw_m),
                                    pr_or_max=int(pr_m),
                                    min_pass_pct=float(min_p),
                                    component_pass_req=comp_req,
                                    credits=int(creds),
                                    actor_user_id=actor_id,
                                )
                            st.success(f"Exam scheme '{sc_name}' created.")
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))

        st.subheader("Subjects Catalog")
        sub_df = pd.DataFrame(
            [
                {
                    "Sem": s.semester.sem_number,
                    "Code": s.subject_code,
                    "Subject Name": s.subject_name,
                    "Type": s.subject_type,
                    "Elective": s.is_elective,
                    "Exam Scheme": s.exam_scheme.scheme_name,
                    "Credits": s.exam_scheme.credits,
                }
                for s in subjects
            ]
        )
        st.dataframe(sub_df, use_container_width=True, hide_index=True)

        if is_admin:
            with st.expander("Add Subject"):
                sem_map = {s["label"]: s["id"] for s in opts["semesters"]}
                sch_map = {s.scheme_name: s.id for s in schemes}
                with st.form("add_sub_form"):
                    a1, a2 = st.columns(2)
                    s_code = a1.text_input("Subject Code", placeholder="DSC305")
                    s_name = a2.text_input("Subject Name", placeholder="Linear Algebra for Data Science")
                    b1, b2, b3, b4 = st.columns(4)
                    sel_sem = b1.selectbox("Semester", list(sem_map.keys()))
                    sel_sch = b2.selectbox("Exam Scheme", list(sch_map.keys()))
                    s_type = b3.selectbox("Subject Type", ["THEORY", "THEORY_LAB", "LAB", "PROJECT"])
                    is_el = b4.checkbox("Elective", value=False)
                    if st.form_submit_button("Create Subject", type="primary"):
                        try:
                            with get_session() as s:
                                create_subject(
                                    s,
                                    subject_code=s_code,
                                    subject_name=s_name,
                                    semester_id=int(sem_map[sel_sem]),
                                    exam_scheme_id=int(sch_map[sel_sch]),
                                    subject_type=s_type,
                                    is_elective=is_el,
                                    actor_user_id=actor_id,
                                )
                            st.success(f"Subject '{s_code}' created.")
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))

    # ------------------------------------------------------------------
    # TAB 3: FACULTY & SUBJECT ASSIGNMENTS
    # ------------------------------------------------------------------
    with tab_faculty:
        st.subheader("Faculty Directory")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Employee Code": f.employee_code,
                        "Full Name": f.full_name,
                        "Designation": f.designation,
                        "Email": f.email,
                        "Active": f.is_active,
                    }
                    for f in faculty_list
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )

        st.subheader("Faculty-Subject-Division Mapping")
        st.dataframe(fac_df, use_container_width=True, hide_index=True)

        if is_admin:
            with st.expander("Add Faculty Member or Subject Assignment"):
                with st.form("add_fac_form"):
                    fc1, fc2, fc3 = st.columns(3)
                    emp_c = fc1.text_input("Employee Code", placeholder="FAC-DS-006")
                    f_name = fc2.text_input("Full Name", placeholder="Prof. Neha Verma")
                    f_desig = fc3.text_input("Designation", value="Assistant Professor")
                    fc4, fc5, fc6 = st.columns(3)
                    f_email = fc4.text_input("Email", placeholder="neha.verma@apsit.edu.in")
                    f_uname = fc5.text_input("Username", placeholder="fac_verma")
                    f_pass = fc6.text_input("Initial Password", value="Apsit@2026", type="password")
                    if st.form_submit_button("Create Faculty Account"):
                        try:
                            with get_session() as s:
                                create_faculty_member(
                                    s,
                                    employee_code=emp_c,
                                    full_name=f_name,
                                    designation=f_desig,
                                    email=f_email,
                                    username=f_uname,
                                    password=f_pass,
                                    actor_user_id=actor_id,
                                )
                            st.success(f"Faculty '{f_name}' created.")
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))

                fac_map = {f"{f.employee_code} — {f.full_name}": f.id for f in faculty_list}
                sub_map = {f"Sem {s.semester.sem_number} | {s.subject_code} — {s.subject_name}": (s.id, s.semester_id) for s in subjects}
                div_map = {d["label"]: d["id"] for d in opts["divisions"]}
                with st.form("assign_fsa_form"):
                    g1, g2, g3, g4 = st.columns(4)
                    sel_f = g1.selectbox("Faculty", list(fac_map.keys()))
                    sel_s = g2.selectbox("Subject", list(sub_map.keys()))
                    sel_d = g3.selectbox("Division", list(div_map.keys()))
                    a_type = g4.selectbox("Type", ["THEORY", "LAB", "COORDINATOR"])
                    if st.form_submit_button("Assign Faculty to Subject", type="primary"):
                        try:
                            sub_id, sem_id = sub_map[sel_s]
                            with get_session() as s:
                                assign_faculty_subject(
                                    s,
                                    faculty_id=int(fac_map[sel_f]),
                                    subject_id=int(sub_id),
                                    division_id=int(div_map[sel_d]),
                                    semester_id=int(sem_id),
                                    assignment_type=a_type,
                                    actor_user_id=actor_id,
                                )
                            st.success("Faculty assignment added.")
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))

    # ------------------------------------------------------------------
    # TAB 4: USER ACCOUNTS & CONFIGURABLE THRESHOLDS
    # ------------------------------------------------------------------
    with tab_users_cfg:
        st.subheader("System Thresholds & Grading Scale")
        cfg_map = {c.config_key: json.loads(c.config_value_json) for c in configs}
        if is_admin:
            risk_cur = cfg_map.get("risk_thresholds", dict(DEFAULT_RISK_THRESHOLDS))
            att_cur = cfg_map.get("attendance_threshold_pct", {"min_required_pct": 75.0})
            with st.form("cfg_thresh_form"):
                t1, t2, t3, t4, t5 = st.columns(5)
                min_att = t1.number_input("Min Attendance %", 50.0, 95.0, float(att_cur.get("min_required_pct", 75.0)))
                att_crit = t2.number_input("Critical Att %", 30.0, 80.0, float(risk_cur.get("attendance_critical_pct", 65.0)))
                ia_low = t3.number_input("Low IA %", 10.0, 60.0, float(risk_cur.get("ia_low_pct", 40.0)))
                kt_crit = t4.number_input("Critical KTs", 1, 8, int(risk_cur.get("kt_critical_count", 2)))
                sgpa_drop = t5.number_input("SGPA Drop Alert", 0.25, 3.0, float(risk_cur.get("sgpa_drop_threshold", 0.75)))
                if st.form_submit_button("Save Thresholds", type="primary"):
                    with get_session() as s:
                        update_system_config_json(
                            s,
                            config_key="attendance_threshold_pct",
                            new_value={"min_required_pct": min_att},
                            actor_user_id=actor_id,
                        )
                        update_system_config_json(
                            s,
                            config_key="risk_thresholds",
                            new_value={
                                "attendance_watchlist_pct": min_att,
                                "attendance_critical_pct": att_crit,
                                "ia_low_pct": ia_low,
                                "kt_watchlist_count": 1,
                                "kt_critical_count": int(kt_crit),
                                "sgpa_drop_threshold": sgpa_drop,
                            },
                            actor_user_id=actor_id,
                        )
                    st.success("Thresholds updated and audited.")
                    st.rerun()

        for cfg in configs:
            with st.expander(f"{cfg.config_key} — {cfg.description}"):
                st.json(json.loads(cfg.config_value_json))

        st.subheader("User Accounts Overview (First 30 + Staff)")
        staff_and_sample = [u for u in users_list if u.role.name != "Student"] + [u for u in users_list if u.role.name == "Student"][:15]
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "ID": u.id,
                        "Username": u.username,
                        "Email": u.email,
                        "Role": u.role.name,
                        "Active": u.is_active,
                        "Last Login": u.last_login.strftime("%Y-%m-%d %H:%M") if u.last_login else "Never",
                    }
                    for u in staff_and_sample
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )
        if is_admin:
            with st.expander("Activate / Deactivate User Account"):
                u_map = {f"{u.username} ({u.role.name}) — {'Active' if u.is_active else 'Disabled'}": u for u in users_list}
                sel_u_lbl = st.selectbox("Select User", list(u_map.keys()))
                sel_u = u_map[sel_u_lbl]
                if st.button(f"{'Deactivate' if sel_u.is_active else 'Activate'} {sel_u.username}"):
                    try:
                        with get_session() as s:
                            toggle_user_active(s, target_user_id=sel_u.id, is_active=not sel_u.is_active, actor_user_id=actor_id)
                        st.success("Account status updated.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

    # ------------------------------------------------------------------
    # TAB 5: AUDIT TRAIL
    # ------------------------------------------------------------------
    with tab_audit:
        st.subheader("Immutable Audit Log (Marks, Attendance, Roster & Config Changes)")
        st.dataframe(pd.DataFrame(audit_rows), use_container_width=True, hide_index=True)


render()
