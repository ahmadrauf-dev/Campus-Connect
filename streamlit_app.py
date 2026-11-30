"""CampusConnect — Student Opportunity & Collaboration Platform."""

from __future__ import annotations

import streamlit as st

from components.navigation import (
    apply_design_system,
    bootstrap_database,
    render_sidebar_controls,
)
from config import APP_NAME
from database.db import session_scope

st.set_page_config(
    page_title=f"{APP_NAME} · Student Opportunity Hub",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)

bootstrap_database()

with session_scope() as session:
    render_sidebar_controls(session)

apply_design_system(dark_mode=bool(st.session_state.get("dark_mode", False)))

pages = {
    "Core Workspace": [
        st.Page("pages/dashboard.py", title="Home Dashboard", icon="🏠", default=True),
        st.Page("pages/discover.py", title="Discover & Match", icon="🔍"),
        st.Page("pages/saved.py", title="Saved Opportunities", icon="🔖"),
        st.Page("pages/application_tracker.py", title="Application Tracker", icon="📋"),
    ],
    "Collaboration & Growth": [
        st.Page("pages/team_finder.py", title="Team Finder", icon="🤝"),
        st.Page("pages/events.py", title="Events & Activities", icon="📅"),
        st.Page("pages/skill_profile.py", title="Skills & Profile", icon="🧭"),
        st.Page("pages/portfolio.py", title="Experience Portfolio", icon="🗂️"),
    ],
    "Community & Trust": [
        st.Page("pages/submit_opportunity.py", title="Submit Opportunity", icon="➕"),
        st.Page("pages/admin.py", title="Admin & Moderation", icon="🛡️"),
    ],
}

pg = st.navigation(pages)
pg.run()
