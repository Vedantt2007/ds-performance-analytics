"""Session state and role-based page access guards."""

from typing import Any

import streamlit as st

from services.auth_service import is_authorized


def get_current_user() -> dict[str, Any] | None:
    """Return the authenticated user context dict or None."""
    return st.session_state.get("auth_user")


def require_auth() -> dict[str, Any]:
    """Ensure a user is logged in; otherwise stop page rendering."""
    user = get_current_user()
    if not user:
        st.warning("Please sign in to access this page.")
        st.stop()
    return user


def require_role(*allowed_roles: str) -> dict[str, Any]:
    """Enforce role-based access control at the top of a Streamlit page."""
    user = require_auth()
    if not is_authorized(user, list(allowed_roles)):
        st.error(
            f"Access denied. Role '{user.get('role')}' does not have permission for this module."
        )
        st.stop()
    return user
