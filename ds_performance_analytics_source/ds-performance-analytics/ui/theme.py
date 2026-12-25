"""Dual-theme (Light/Dark) SaaS styling and CSS injection for Streamlit."""

import streamlit as st

from config.settings import get_settings


def get_active_theme() -> str:
    """Return 'light' or 'dark' from session state."""
    if "ui_theme" not in st.session_state:
        default_t = get_settings().default_theme.lower()
        st.session_state["ui_theme"] = "dark" if default_t == "dark" else "light"
    return str(st.session_state["ui_theme"])


def render_theme_toggle() -> None:
    """Render a Light/Dark theme switch inside the sidebar."""
    current = get_active_theme()
    is_dark = st.toggle("Dark Mode", value=(current == "dark"), key="theme_toggle_switch")
    new_theme = "dark" if is_dark else "light"
    if new_theme != current:
        st.session_state["ui_theme"] = new_theme
        st.rerun()


def inject_saas_theme() -> str:
    """Inject modern high-contrast SaaS CSS variables and overrides matching active theme."""
    theme = get_active_theme()
    if theme == "dark":
        palette = {
            "bg_app": "#0B1120",
            "bg_sidebar": "#0F172A",
            "bg_card": "#111C33",
            "bg_elevated": "#1E293B",
            "border": "#334155",
            "text": "#F8FAFC",
            "muted": "#94A3B8",
            "accent": "#3B82F6",
            "accent_soft": "rgba(59, 130, 246, 0.18)",
            "shadow": "0 4px 18px rgba(2, 6, 23, 0.55)",
        }
    else:
        palette = {
            "bg_app": "#F8FAFC",
            "bg_sidebar": "#FFFFFF",
            "bg_card": "#FFFFFF",
            "bg_elevated": "#F1F5F9",
            "border": "#CBD5E1",
            "text": "#0F172A",
            "muted": "#475569",
            "accent": "#2563EB",
            "accent_soft": "rgba(37, 99, 235, 0.09)",
            "shadow": "0 2px 10px rgba(15, 23, 42, 0.05)",
        }

    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

        :root {{
            --bg-app: {palette["bg_app"]};
            --bg-sidebar: {palette["bg_sidebar"]};
            --bg-card: {palette["bg_card"]};
            --bg-elevated: {palette["bg_elevated"]};
            --border-subtle: {palette["border"]};
            --text-primary: {palette["text"]};
            --text-muted: {palette["muted"]};
            --accent: {palette["accent"]};
            --accent-soft: {palette["accent_soft"]};
            --card-shadow: {palette["shadow"]};
        }}

        html, body, [data-testid="stAppViewContainer"], [data-testid="stMain"] {{
            background-color: var(--bg-app) !important;
            color: var(--text-primary) !important;
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
        }}

        [data-testid="stHeader"] {{
            background: transparent !important;
        }}

        /* Sidebar & Navigation High-Contrast Overrides */
        [data-testid="stSidebar"], [data-testid="stSidebarContent"] {{
            background-color: var(--bg-sidebar) !important;
            color: var(--text-primary) !important;
            border-right: 1px solid var(--border-subtle);
        }}

        [data-testid="stSidebar"] p,
        [data-testid="stSidebar"] span,
        [data-testid="stSidebar"] label,
        [data-testid="stSidebarNav"] a,
        [data-testid="stSidebarNav"] span,
        [data-testid="stSidebarNav"] li div {{
            color: var(--text-primary) !important;
        }}

        [data-testid="stSidebarNav"] [aria-current="page"] {{
            background-color: var(--accent-soft) !important;
            border-radius: 10px;
            font-weight: 600;
        }}

        /* Main content text, headings, labels, tabs, expanders */
        [data-testid="stMain"] h1,
        [data-testid="stMain"] h2,
        [data-testid="stMain"] h3,
        [data-testid="stMain"] h4,
        [data-testid="stMain"] label,
        [data-testid="stMain"] p,
        [data-testid="stWidgetLabel"] p,
        [data-testid="stCaptionContainer"] {{
            color: var(--text-primary) !important;
        }}

        [data-testid="stCaptionContainer"] p {{
            color: var(--text-muted) !important;
        }}

        /* Tabs */
        [data-baseweb="tab-list"] button {{
            color: var(--text-muted) !important;
        }}
        [data-baseweb="tab-list"] button[aria-selected="true"] {{
            color: var(--accent) !important;
            font-weight: 600;
        }}

        /* Inputs, Selectboxes, Popovers, File Uploader & Expanders */
        [data-baseweb="select"] > div,
        [data-baseweb="input"] > div,
        [data-baseweb="base-input"],
        [data-testid="stNumberInput"] input,
        [data-testid="stExpander"] {{
            background-color: var(--bg-card) !important;
            color: var(--text-primary) !important;
            border-color: var(--border-subtle) !important;
        }}

        [data-baseweb="popover"],
        [data-baseweb="menu"],
        [role="listbox"],
        [role="listbox"] li {{
            background-color: var(--bg-card) !important;
            color: var(--text-primary) !important;
        }}
        [role="listbox"] li:hover {{
            background-color: var(--accent-soft) !important;
        }}

        [data-baseweb="select"] span,
        [data-baseweb="select"] svg,
        [data-baseweb="input"] input,
        [data-testid="stNumberInput"] button {{
            color: var(--text-primary) !important;
            fill: var(--text-primary) !important;
        }}

        [data-testid="stFileUploaderDropzone"] {{
            background-color: var(--bg-card) !important;
            border: 1px dashed var(--border-subtle) !important;
            color: var(--text-primary) !important;
        }}

        [data-testid="stVerticalBlockBorderWrapper"] {{
            background-color: var(--bg-card) !important;
            border-color: var(--border-subtle) !important;
            border-radius: 14px;
        }}

        .stButton > button[kind="secondary"],
        .stDownloadButton > button {{
            background-color: var(--bg-card) !important;
            color: var(--text-primary) !important;
            border: 1px solid var(--border-subtle) !important;
            border-radius: 10px;
            font-weight: 600;
        }}
        .stButton > button[kind="secondary"]:hover,
        .stDownloadButton > button:hover {{
            border-color: var(--accent) !important;
            background-color: var(--accent-soft) !important;
        }}

        .stButton > button[kind="primary"] {{
            background-color: var(--accent) !important;
            color: #FFFFFF !important;
            border: none !important;
            border-radius: 10px;
            font-weight: 600;
        }}

        .block-container {{
            padding-top: 1.25rem;
            padding-bottom: 2.5rem;
            max-width: 1400px;
        }}

        .saas-header {{
            display: flex;
            flex-wrap: wrap;
            justify-content: space-between;
            align-items: center;
            gap: 1rem;
            padding: 1.15rem 1.4rem;
            background: var(--bg-card);
            border: 1px solid var(--border-subtle);
            border-radius: 14px;
            box-shadow: var(--card-shadow);
            margin-bottom: 1.15rem;
        }}

        .saas-header-title {{
            font-size: 1.45rem;
            font-weight: 700;
            letter-spacing: -0.02em;
            color: var(--text-primary);
            margin: 0;
        }}

        .saas-header-sub {{
            font-size: 0.88rem;
            color: var(--text-muted);
            margin: 0.25rem 0 0 0;
        }}

        .kpi-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(185px, 1fr));
            gap: 0.85rem;
            margin-bottom: 1rem;
        }}

        .kpi-card {{
            background: var(--bg-card);
            border: 1px solid var(--border-subtle);
            border-radius: 14px;
            padding: 1rem 1.15rem;
            box-shadow: var(--card-shadow);
        }}

        .kpi-label {{
            font-size: 0.74rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            color: var(--text-muted);
            margin-bottom: 0.3rem;
        }}

        .kpi-value {{
            font-size: 1.65rem;
            font-weight: 700;
            color: var(--text-primary);
            line-height: 1.2;
            white-space: nowrap;
        }}

        .kpi-sub {{
            font-size: 0.78rem;
            color: var(--text-muted);
            margin-top: 0.35rem;
        }}

        .status-pill {{
            display: inline-block;
            padding: 0.22rem 0.68rem;
            border-radius: 999px;
            font-size: 0.74rem;
            font-weight: 600;
            white-space: nowrap;
        }}
        .pill-blue {{ background: rgba(37, 99, 235, 0.14); color: #3B82F6; }}
        .pill-green {{ background: rgba(16, 185, 129, 0.15); color: #10B981; }}
        .pill-amber {{ background: rgba(245, 158, 11, 0.16); color: #F59E0B; }}
        .pill-red {{ background: rgba(239, 68, 68, 0.16); color: #EF4444; }}

        .sidebar-brand {{
            padding: 0.8rem 0.9rem;
            border-radius: 12px;
            background: var(--accent-soft);
            border: 1px solid var(--border-subtle);
            margin-bottom: 0.9rem;
        }}
        .sidebar-brand-title {{
            font-size: 0.95rem;
            font-weight: 700;
            color: var(--text-primary);
        }}
        .sidebar-brand-sub {{
            font-size: 0.76rem;
            color: var(--text-muted);
            margin-top: 0.15rem;
        }}

        div[data-testid="stDataFrame"] {{
            border: 1px solid var(--border-subtle);
            border-radius: 12px;
            overflow: hidden;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )
    return theme
