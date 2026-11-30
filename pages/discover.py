"""Page 2 & 3: Opportunity Discovery, Filters, Opportunity Fit Engine, and Detail View."""

from __future__ import annotations

import streamlit as st
from sqlalchemy import select

from components.filters import render_discovery_filters
from components.navigation import ensure_session_defaults
from components.opportunity_card import render_opportunity_card, render_opportunity_detail
from config import DEFAULT_MATCH_WEIGHTS
from database.db import session_scope
from database.models import Opportunity, Skill
from services.opportunity_service import (
    get_saved_opportunity_ids,
    get_student_profile_and_skills,
    list_opportunities,
)
from services.recommendation_service import get_recommended_opportunities


def render() -> None:
    with session_scope() as session:
        user_id = ensure_session_defaults(session)
        use_ai = bool(st.session_state.get("use_ai_assist", False))

        # Check if a specific opportunity is open in Detail View
        selected_opp_id = st.session_state.get("selected_opportunity_id")
        if selected_opp_id is not None:
            render_opportunity_detail(session, int(selected_opp_id), user_id, use_ai=use_ai)
            return

        st.markdown("## Opportunity Discovery & Fit Engine")
        st.caption(
            "Search internships, scholarships, hackathons, research roles, workshops, and volunteering with explainable eligibility & compatibility scoring."
        )

        # Configurable Fit Engine weights
        with st.expander("Opportunity Fit Engine Weights (Configurable)", expanded=False):
            st.caption("Adjust how CampusConnect weights compatibility factors. Mandatory eligibility is always evaluated separately.")
            wc1, wc2, wc3, wc4, wc5, wc6 = st.columns(6)
            w_skills = wc1.slider("Skills %", 0, 70, int(DEFAULT_MATCH_WEIGHTS["skills"] * 100), key="w_skills")
            w_field = wc2.slider("Field %", 0, 50, int(DEFAULT_MATCH_WEIGHTS["field"] * 100), key="w_field")
            w_interest = wc3.slider("Interest %", 0, 50, int(DEFAULT_MATCH_WEIGHTS["interest"] * 100), key="w_interest")
            w_exp = wc4.slider("Level %", 0, 40, int(DEFAULT_MATCH_WEIGHTS["experience"] * 100), key="w_exp")
            w_loc = wc5.slider("Location %", 0, 40, int(DEFAULT_MATCH_WEIGHTS["location"] * 100), key="w_loc")
            w_other = wc6.slider("Other %", 0, 30, int(DEFAULT_MATCH_WEIGHTS["other"] * 100), key="w_other")
            custom_weights = {
                "skills": w_skills / 100.0,
                "field": w_field / 100.0,
                "interest": w_interest / 100.0,
                "experience": w_exp / 100.0,
                "location": w_loc / 100.0,
                "other": w_other / 100.0,
            }

        # Gather dynamic filter options from DB
        all_skills = list(session.scalars(select(Skill.name).order_by(Skill.name.asc())).all())
        all_opps_for_fields = session.scalars(select(Opportunity.field_of_study)).all()
        field_set = sorted({f for lst in all_opps_for_fields for f in (lst or [])})

        f = render_discovery_filters(all_skills, field_set, use_ai=use_ai)

        filtered_opps = list_opportunities(
            session,
            search_query=f["search_query"],
            categories=f["categories"],
            fields_of_study=f["fields_of_study"],
            required_skills=f["required_skills"],
            organization=f["organization"],
            location=f["location"],
            work_modes=f["work_modes"],
            compensation_types=f["compensation_types"],
            experience_levels=f["experience_levels"],
            academic_year=f["academic_year"],
            deadline_window=f["deadline_window"],
            status_filter=f["status_filter"],
            verification_filter=f["verification_filter"],
            scope_filter=f["scope_filter"],
            participation_filter=f["participation_filter"],
        )

        ranked_list = get_recommended_opportunities(
            session,
            user_id,
            opportunities=filtered_opps,
            weights=custom_weights,
            sort_by=f["sort_by"],
        )
        saved_ids = get_saved_opportunity_ids(session, user_id)

        profile, student_skills = get_student_profile_and_skills(session, user_id)
        st.caption(
            f"Showing **{len(ranked_list)}** opportunity(ies) · Active profile: **{profile.full_name if profile else 'None'}** "
            f"({len(student_skills)} skill(s) matched)"
        )

        if not ranked_list:
            st.info("No opportunities match your current filters. Try clearing some filters or switching status to 'All'.")
        else:
            for ranked in ranked_list:
                render_opportunity_card(session, ranked, user_id, saved_ids, key_prefix="disc")


render()
