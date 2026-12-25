"""UI theming, reusable SaaS components, and RBAC page guards."""

from ui.components import render_kpi_card, render_kpi_grid, render_page_header, render_status_pill
from ui.guards import get_current_user, require_auth, require_role
from ui.theme import get_active_theme, inject_saas_theme, render_theme_toggle

__all__ = [
    "render_kpi_card",
    "render_kpi_grid",
    "render_page_header",
    "render_status_pill",
    "get_current_user",
    "require_auth",
    "require_role",
    "get_active_theme",
    "inject_saas_theme",
    "render_theme_toggle",
]
