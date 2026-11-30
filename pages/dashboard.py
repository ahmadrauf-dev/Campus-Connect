"""Page 1: Personalized Student Home Dashboard."""

from __future__ import annotations

import streamlit as st
from sqlalchemy import func, select

from components.metrics import render_bar_chart, render_kpi_row
from components.navigation import ensure_session_defaults
from components.opportunity_card import render_opportunity_card
from config import APP_TAGLINE
from database.db import session_scope
from database.models import (
    Event,
    EventBookmark,
    Experience,
    Opportunity,
    Project,
    SavedOpportunity,
)
from services.deadline_service import get_deadline_watch_opportunities
from services.opportunity_service import (
    get_application_metrics,
    get_saved_opportunity_ids,
    get_student_profile_and_skills,
    list_opportunities,
)
from services.recommendation_service import get_recommended_opportunities
from utils.dates import deadline_status, format_date, now_utc
from utils.formatters import calculate_profile_completion


def render() -> None:
    with session_scope() as session:
        user_id = ensure_session_defaults(session)
        profile, skills = get_student_profile_and_skills(session, user_id)
        project_count = (
            session.scalar(
                select(func.count(Project.id)).where(Project.student_profile_id == profile.id)
            )
            if profile
            else 0
        ) or 0

        completion_pct, missing_items = calculate_profile_completion(
            profile, skill_count=len(skills), project_count=project_count
        )
        saved_ids = get_saved_opportunity_ids(session, user_id)
        app_metrics = get_application_metrics(session, user_id)
        recommended = get_recommended_opportunities(session, user_id, sort_by="Best match")
        eligible_recommended = [r for r in recommended if r.match.eligibility_status != "Ineligible"]
        deadline_watch = get_deadline_watch_opportunities(session, within_days=10, limit=5)

        now = now_utc()
        upcoming_events = session.scalars(
            select(Event).where(Event.event_datetime >= now).order_by(Event.event_datetime.asc())
        ).all()
        bookmarked_events = session.scalar(
            select(func.count(EventBookmark.id)).where(EventBookmark.user_id == user_id)
        ) or 0
        completed_experiences = session.scalar(
            select(func.count(Experience.id)).where(Experience.user_id == user_id)
        ) or 0
        recent_opps = list_opportunities(session)[:4]

        student_name = profile.full_name if profile else "Student"
        university = profile.university if profile else "University not set"

        # Hero welcome banner
        st.markdown(
            f"""
            <div class="cc-hero">
                <h2>Welcome back, {student_name}</h2>
                <p>{university} · {APP_TAGLINE} · Centralized verified & community opportunities, team matching, and application tracking.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # Live DB-backed metrics
        render_kpi_row(
            [
                ("Recommended Opportunities", len(eligible_recommended), f"{len(recommended)} total active"),
                ("Saved Opportunities", len(saved_ids), None),
                ("Active Applications", app_metrics["active"], f"{app_metrics['total']} total tracked"),
                ("Deadline Watch (<=10d)", len(deadline_watch), None),
                ("Upcoming Events", len(upcoming_events), f"{bookmarked_events} bookmarked"),
                ("Profile Completion", f"{completion_pct}%", None),
            ]
        )

        if completion_pct < 100 and missing_items:
            st.info(
                f"Complete your profile ({completion_pct}%) to sharpen matches — missing: {', '.join(missing_items[:3])}."
            )

        st.divider()

        main_col, side_col = st.columns([1.6, 1.0])

        with main_col:
            st.subheader("Recommended for You")
            st.caption("Ranked deterministically by skill overlap, degree relevance, eligibility, and preferences.")
            if not eligible_recommended:
                st.info("No matching opportunities found yet. Adjust your skills or explore all listings.")
            else:
                for ranked in eligible_recommended[:4]:
                    render_opportunity_card(
                        session,
                        ranked,
                        user_id,
                        saved_ids,
                        key_prefix="dash_rec",
                        on_view_details_page="pages/discover.py",
                    )

            if st.button("Explore All Opportunities →", key="dash_go_discover", type="secondary"):
                st.session_state["selected_opportunity_id"] = None
                st.switch_page("pages/discover.py")

            st.subheader("Recently Added Opportunities")
            for opp in recent_opps:
                r1, r2 = st.columns([3.5, 1])
                with r1:
                    st.markdown(f"**{opp.title}**")
                    st.caption(f"{opp.organization} · {opp.category} · Posted {format_date(opp.date_posted)}")
                with r2:
                    if st.button("Open", key=f"dash_recent_{opp.id}", use_container_width=True):
                        st.session_state["selected_opportunity_id"] = opp.id
                        st.switch_page("pages/discover.py")

        with side_col:
            st.subheader("Deadline Watch")
            st.caption("Opportunities closing within the next 10 days.")
            if not deadline_watch:
                st.info("No deadlines within the next 10 days.")
            else:
                for opp in deadline_watch:
                    dl_text, _ = deadline_status(opp.deadline, opp.is_rolling)
                    with st.container(border=True):
                        st.markdown(f"**{opp.title}**")
                        st.caption(f"{opp.organization} · {dl_text} ({format_date(opp.deadline)})")
                        if st.button("Inspect", key=f"dash_dl_{opp.id}", use_container_width=True):
                            st.session_state["selected_opportunity_id"] = opp.id
                            st.switch_page("pages/discover.py")

            st.subheader("Your Progress")
            p1, p2 = st.columns(2)
            p1.metric("Completed Experiences", completed_experiences)
            p2.metric("Conversion Rate", f"{app_metrics['conversion_rate']}%")
            render_bar_chart(
                app_metrics["status_counts"],
                title="Application Pipeline",
                x_label="Status",
                y_label="Applications",
                color="#2563EB",
            )


render()
