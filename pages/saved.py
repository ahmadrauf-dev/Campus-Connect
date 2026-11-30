"""Page 4: Saved Opportunities Workspace."""

from __future__ import annotations

import streamlit as st
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from components.navigation import ensure_session_defaults
from database.db import session_scope
from database.models import Application, SavedOpportunity
from services.opportunity_service import add_application, remove_saved_opportunity
from utils.dates import deadline_status, format_date


def render() -> None:
    with session_scope() as session:
        user_id = ensure_session_defaults(session)

        st.markdown("## Saved Opportunities")
        st.caption("Organize bookmarked opportunities with personal notes, category tags, and one-click transfer to your Application Tracker.")

        saved_items = list(
            session.scalars(
                select(SavedOpportunity)
                .options(selectinload(SavedOpportunity.opportunity))
                .where(SavedOpportunity.user_id == user_id)
                .order_by(SavedOpportunity.created_at.desc())
            ).all()
        )

        if not saved_items:
            st.info("You haven't saved any opportunities yet. Browse Discover & Match to bookmark listings.")
            if st.button("Browse Opportunities", key="saved_go_discover", type="primary"):
                st.switch_page("pages/discover.py")
            return

        tags = sorted({s.category_tag for s in saved_items if s.category_tag})
        selected_tag = st.selectbox("Filter by Saved Category Tag", options=["All"] + tags, key="saved_tag_filter")

        visible = [s for s in saved_items if selected_tag == "All" or s.category_tag == selected_tag]
        st.caption(f"Showing {len(visible)} saved item(s).")

        for saved in visible:
            opp = saved.opportunity
            if not opp:
                continue
            dl_label, _ = deadline_status(opp.deadline, opp.is_rolling)

            with st.container(border=True):
                h1, h2 = st.columns([3, 1])
                with h1:
                    st.markdown(f"### {opp.title}")
                    st.caption(f"{opp.organization} · {opp.category} · {opp.work_mode} · {opp.location}")
                with h2:
                    st.markdown(f"**Deadline:** {format_date(opp.deadline)}")
                    st.caption(dl_label)

                with st.form(f"saved_edit_form_{saved.id}"):
                    c1, c2 = st.columns([1, 2.5])
                    new_tag = c1.text_input("Personal Category Tag", value=saved.category_tag, key=f"sv_tag_{saved.id}")
                    new_notes = c2.text_area("Personal Notes", value=saved.notes, height=70, key=f"sv_note_{saved.id}")
                    if st.form_submit_button("Save Notes & Tag"):
                        saved.category_tag = new_tag.strip() or "General"
                        saved.notes = new_notes.strip()
                        session.commit()
                        st.success("Notes updated.")

                b1, b2, b3 = st.columns(3)
                with b1:
                    if st.button("View Full Details", key=f"sv_view_{saved.id}", use_container_width=True):
                        st.session_state["selected_opportunity_id"] = opp.id
                        st.switch_page("pages/discover.py")
                with b2:
                    already_tracked = session.scalar(
                        select(Application.id).where(
                            Application.user_id == user_id,
                            Application.opportunity_id == opp.id,
                        )
                    )
                    if already_tracked:
                        st.button("Already in Tracker", disabled=True, key=f"sv_tracked_{saved.id}", use_container_width=True)
                    elif st.button("Move to Application Tracker", key=f"sv_move_{saved.id}", use_container_width=True, type="primary"):
                        add_application(
                            session,
                            user_id,
                            opportunity_id=opp.id,
                            title=opp.title,
                            organization=opp.organization,
                            opportunity_url=opp.application_url or opp.official_url,
                            status="Preparing",
                            notes=saved.notes,
                        )
                        session.commit()
                        st.toast("Moved to Application Tracker!")
                        st.rerun()
                with b3:
                    if st.button("Remove Saved", key=f"sv_rem_{saved.id}", use_container_width=True):
                        remove_saved_opportunity(session, user_id, opp.id)
                        session.commit()
                        st.toast("Removed from Saved.")
                        st.rerun()


render()
