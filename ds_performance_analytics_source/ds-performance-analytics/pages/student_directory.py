"""Student Directory & Search (Module A — 126 APSIT CSE-DS Roster)."""

import math
import pandas as pd
import streamlit as st

from analytics import get_student_directory_df
from config.constants import UserRole
from database.connection import get_session
from ui import inject_saas_theme, render_kpi_grid, render_page_header, require_role


def render() -> None:
    inject_saas_theme()
    require_role(UserRole.ADMIN.value, UserRole.HOD.value, UserRole.FACULTY.value)

    render_page_header(
        "Student Directory & Profiles",
        "Centralized roster of APSIT CSE (Data Science) students preserving original IDs and institute emails",
        badge_text="Module A",
        badge_tone="blue",
    )

    f1, f2, f3 = st.columns([2, 1, 1])
    search_q = f1.text_input("Search by Name, Sr. No, Student ID (25107xxx), Roll No, or Email", "")
    div_filter = f2.selectbox("Division", ["All", "Unassigned", "A1", "A2", "A3"])
    page_size = f3.selectbox("Rows per page", [20, 42, 65, 126], index=1)

    with get_session() as session:
        df = get_student_directory_df(session, division_code=div_filter, search=search_q)

    if df.empty:
        st.info("No students match your search criteria.")
        return

    cgpa_series = pd.to_numeric(df["CGPA"], errors="coerce").dropna()
    att_series = pd.to_numeric(df["Attendance %"], errors="coerce").dropna()
    unassigned_cnt = int((df["Division"] == "Unassigned").sum())
    kt_students = int((df["Total KTs"] > 0).sum())

    render_kpi_grid(
        [
            {"label": "Matching Students", "value": str(len(df)), "subtext": f"{unassigned_cnt} division unassigned", "tone": "blue"},
            {"label": "Avg CGPA", "value": f"{cgpa_series.mean():.2f}" if not cgpa_series.empty else "—", "subtext": "Computed from real marks" if not cgpa_series.empty else "Awaiting marks"},
            {"label": "Avg Attendance", "value": f"{att_series.mean():.1f}%" if not att_series.empty else "—", "subtext": "From real attendance" if not att_series.empty else "Awaiting attendance"},
            {"label": "Students with KTs", "value": str(kt_students), "subtext": "Active backlogs", "tone": "amber" if kt_students else "green"},
        ]
    )

    display_df = df.copy()
    display_df["CGPA"] = display_df["CGPA"].apply(lambda v: f"{v:.2f}" if pd.notna(v) else "—")
    display_df["Attendance %"] = display_df["Attendance %"].apply(lambda v: f"{v:.1f}%" if pd.notna(v) else "—")

    total_pages = max(1, math.ceil(len(display_df) / page_size))
    col_p1, col_p2 = st.columns([1, 4])
    page_num = col_p1.number_input("Page", min_value=1, max_value=total_pages, value=1, step=1)
    start_idx = (page_num - 1) * page_size
    end_idx = start_idx + page_size

    st.dataframe(display_df.iloc[start_idx:end_idx], use_container_width=True, hide_index=True)

    csv_bytes = display_df.to_csv(index=False).encode("utf-8")
    col_p2.download_button(
        "Download Filtered Student Roster (CSV)",
        data=csv_bytes,
        file_name="apsit_ds_student_directory.csv",
        mime="text/csv",
    )


render()
