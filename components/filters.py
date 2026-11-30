"""Reusable filter sidebar/panel for Opportunity Discovery."""

from __future__ import annotations

from typing import Any

import streamlit as st

from config import (
    ALLOWED_ACADEMIC_YEARS,
    COMPENSATION_TYPES,
    EXPERIENCE_LEVELS,
    OPPORTUNITY_CATEGORIES,
    PARTICIPATION_TYPES,
    SCOPE_TYPES,
    VERIFICATION_STATUSES,
    WORK_MODES,
)
from services.ai_service import parse_natural_language_search


def render_discovery_filters(
    available_skills: list[str],
    available_fields: list[str],
    use_ai: bool = False,
) -> dict[str, Any]:
    """Render full discovery search, smart NL query parser, filters, and sort options."""
    # Optional Natural-Language Search bar
    with st.container():
        nl_col1, nl_col2 = st.columns([4, 1])
        with nl_col1:
            nl_query = st.text_input(
                "Smart Search (Natural Language or Keyword)",
                placeholder="Try: 'remote paid AI internship for beginners' or 'hackathon'",
                key="discover_nl_input",
            )
        with nl_col2:
            st.markdown("<div style='height: 1.75rem'></div>", unsafe_allow_html=True)
            apply_nl = st.button("Apply Smart Query", key="discover_apply_nl", use_container_width=True)

        if apply_nl and nl_query.strip():
            parsed, used_ai, notice = parse_natural_language_search(nl_query, use_ai=use_ai)
            st.session_state["discover_search_text"] = parsed.get("keyword", "")
            st.session_state["discover_categories"] = parsed.get("categories", [])
            st.session_state["discover_work_modes"] = parsed.get("work_modes", [])
            st.session_state["discover_comp"] = parsed.get("compensation_types", [])
            st.session_state["discover_exp"] = parsed.get("experience_levels", [])
            if used_ai:
                st.toast("Smart search filters applied with Gemini AI.")
            elif notice:
                st.caption(notice)

    c1, c2, c3, c4 = st.columns([2.2, 1.3, 1.2, 1.3])
    with c1:
        search_query = st.text_input(
            "Keyword Search",
            placeholder="Title, organization, location, or description...",
            key="discover_search_text",
        )
    with c2:
        categories = st.multiselect(
            "Category",
            options=OPPORTUNITY_CATEGORIES,
            key="discover_categories",
        )
    with c3:
        status_filter = st.selectbox(
            "Listing Status",
            options=["Open & Closing Soon", "Open Only", "Closing Soon (<=7d)", "Closed / Expired", "All"],
            index=0,
            key="discover_status",
        )
    with c4:
        sort_by = st.selectbox(
            "Sort By",
            options=[
                "Best match",
                "Deadline approaching",
                "Recently added",
                "Highest relevance",
                "Alphabetical",
            ],
            index=0,
            key="discover_sort",
        )

    with st.expander("More Filters (Skills, Eligibility, Location, Verification, Scope)", expanded=False):
        r1c1, r1c2, r1c3, r1c4 = st.columns(4)
        with r1c1:
            fields_of_study = st.multiselect("Field of Study", options=available_fields, key="discover_fields")
        with r1c2:
            required_skills = st.multiselect("Required / Preferred Skills", options=available_skills, key="discover_skills")
        with r1c3:
            organization = st.text_input("University / Organization", key="discover_org")
        with r1c4:
            location = st.text_input("Location", placeholder="e.g. Islamabad, Lahore, Remote", key="discover_loc")

        r2c1, r2c2, r2c3, r2c4 = st.columns(4)
        with r2c1:
            work_modes = st.multiselect("Work Mode", options=WORK_MODES, key="discover_work_modes")
        with r2c2:
            compensation_types = st.multiselect("Compensation", options=COMPENSATION_TYPES, key="discover_comp")
        with r2c3:
            experience_levels = st.multiselect("Experience Level", options=EXPERIENCE_LEVELS, key="discover_exp")
        with r2c4:
            academic_year = st.selectbox(
                "Academic Year", options=["All"] + ALLOWED_ACADEMIC_YEARS, key="discover_acad_year"
            )

        r3c1, r3c2, r3c3, r3c4 = st.columns(4)
        with r3c1:
            deadline_window = st.selectbox(
                "Application Deadline",
                options=["All", "Within 7 days", "Within 14 days", "Within 30 days", "Rolling / No Fixed Deadline"],
                key="discover_deadline_win",
            )
        with r3c2:
            verification_filter = st.selectbox(
                "Verification Status", options=["All"] + VERIFICATION_STATUSES, key="discover_verif"
            )
        with r3c3:
            scope_filter = st.selectbox("Scope", options=["All"] + SCOPE_TYPES, key="discover_scope")
        with r3c4:
            participation_filter = st.selectbox(
                "Participation Type", options=["All"] + PARTICIPATION_TYPES, key="discover_part"
            )

        if st.button("Reset All Filters", key="discover_reset_filters"):
            for k in [
                "discover_nl_input",
                "discover_search_text",
                "discover_categories",
                "discover_fields",
                "discover_skills",
                "discover_org",
                "discover_loc",
                "discover_work_modes",
                "discover_comp",
                "discover_exp",
            ]:
                st.session_state.pop(k, None)
            st.rerun()

    return {
        "search_query": search_query,
        "categories": categories,
        "fields_of_study": fields_of_study,
        "required_skills": required_skills,
        "organization": organization,
        "location": location,
        "work_modes": work_modes,
        "compensation_types": compensation_types,
        "experience_levels": experience_levels,
        "academic_year": academic_year,
        "deadline_window": deadline_window,
        "status_filter": status_filter,
        "verification_filter": verification_filter,
        "scope_filter": scope_filter,
        "participation_filter": participation_filter,
        "sort_by": sort_by,
    }
