"""Reusable SaaS UI components for headers, responsive KPI grids, and status badges."""

from html import escape
from typing import Any
import streamlit as st


def render_status_pill(text: str, tone: str = "blue") -> str:
    """Return an HTML status pill span."""
    safe_tone = tone if tone in ("blue", "green", "amber", "red") else "blue"
    return f'<span class="status-pill pill-{safe_tone}">{escape(text)}</span>'


def render_page_header(
    title: str, subtitle: str, badge_text: str | None = None, badge_tone: str = "blue"
) -> None:
    """Render a clean SaaS header card at the top of a page."""
    badge_html = render_status_pill(badge_text, badge_tone) if badge_text else ""
    st.markdown(
        f"""
        <div class="saas-header">
            <div>
                <h1 class="saas-header-title">{escape(title)}</h1>
                <p class="saas-header-sub">{escape(subtitle)}</p>
            </div>
            <div>{badge_html}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(label: str, value: str, subtext: str = "", accent_tone: str | None = None) -> None:
    """Render a single styled KPI metric card."""
    st.markdown(_build_kpi_card_html(label, value, subtext, accent_tone), unsafe_allow_html=True)


def _build_kpi_card_html(
    label: str, value: str, subtext: str = "", accent_tone: str | None = None
) -> str:
    badge = (
        f'<div style="margin-top:0.35rem;">{render_status_pill(subtext, accent_tone)}</div>'
        if (subtext and accent_tone)
        else f'<div class="kpi-sub">{escape(subtext)}</div>'
    )
    return (
        f'<div class="kpi-card">'
        f'<div class="kpi-label">{escape(label)}</div>'
        f'<div class="kpi-value">{escape(value)}</div>'
        f'{badge}'
        f'</div>'
    )


def render_kpi_grid(cards: list[dict[str, Any]]) -> None:
    """Render a responsive CSS Grid of KPI cards that never wrap mid-word."""
    inner_html = "".join(
        _build_kpi_card_html(
            str(c["label"]),
            str(c["value"]),
            str(c.get("subtext", "")),
            c.get("tone"),
        )
        for c in cards
    )
    st.markdown(f'<div class="kpi-grid">{inner_html}</div>', unsafe_allow_html=True)
