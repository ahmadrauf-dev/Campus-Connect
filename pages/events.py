"""Page 7: Campus & Technical Events Discovery and Personal Schedule."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import select

from components.navigation import ensure_session_defaults
from config import EVENT_CATEGORIES
from database.db import session_scope
from database.models import Event, EventBookmark
from utils.dates import format_datetime, generate_ics_calendar, now_utc


def render() -> None:
    with session_scope() as session:
        user_id = ensure_session_defaults(session)

        st.markdown("## Events & Campus Activities")
        st.caption("Discover technical webinars, AI/ML clinics, workshops, career fairs, and society events—and add them to your personal schedule.")

        c1, c2, c3, c4 = st.columns([1.6, 1.3, 1.0, 1.0])
        search_q = c1.text_input("Search Events", placeholder="Title, organizer, topic...", key="ev_search")
        cat_filter = c2.multiselect("Category", options=EVENT_CATEGORIES, key="ev_cat")
        mode_filter = c3.selectbox("Mode", options=["All", "Online", "Physical", "Hybrid"], key="ev_mode")
        date_filter = c4.selectbox("Timeframe", options=["Upcoming", "Next 7 Days", "All Events"], key="ev_time")

        events = list(session.scalars(select(Event).order_by(Event.event_datetime.asc())).all())
        bookmarks = {
            bm.event_id: bm
            for bm in session.scalars(select(EventBookmark).where(EventBookmark.user_id == user_id)).all()
        }

        now = now_utc()
        filtered: list[Event] = []
        for ev in events:
            if search_q.strip():
                q = search_q.strip().lower()
                if q not in f"{ev.title} {ev.organizer} {ev.description}".lower():
                    continue
            if cat_filter and ev.category not in cat_filter:
                continue
            if mode_filter != "All" and ev.mode != mode_filter:
                continue
            if date_filter == "Upcoming" and ev.event_datetime < now:
                continue
            if date_filter == "Next 7 Days":
                delta = (ev.event_datetime - now).days
                if delta < 0 or delta > 7:
                    continue
            filtered.append(ev)

        tab_feed, tab_schedule, tab_timeline = st.tabs(
            ["Event Feed", "My Personal Schedule", "Upcoming Calendar Timeline"]
        )

        with tab_feed:
            st.caption(f"Showing {len(filtered)} event(s).")
            if not filtered:
                st.info("No events match your current filters.")
            for ev in filtered:
                bm = bookmarks.get(ev.id)
                with st.container(border=True):
                    ec1, ec2 = st.columns([3, 1.2])
                    with ec1:
                        demo_lbl = " [Demo]" if ev.is_demo else ""
                        st.markdown(f"### {ev.title}{demo_lbl}")
                        st.caption(
                            f"{ev.organizer} · {ev.category} · {ev.mode} · {ev.location}"
                        )
                        st.write(ev.description)
                        st.caption(
                            f"**Date & Time:** {format_datetime(ev.event_datetime)} | "
                            f"**Reg. Deadline:** {format_datetime(ev.registration_deadline)} | "
                            f"**Status:** {ev.status}"
                        )
                    with ec2:
                        if ev.registration_link:
                            st.link_button("Registration Link", ev.registration_link, use_container_width=True)

                        intent_opts = ["Saved", "Planning to Attend", "Registered", "Attended"]
                        cur_idx = intent_opts.index(bm.attendance_status) if (bm and bm.attendance_status in intent_opts) else 1
                        intent = st.selectbox(
                            "Attendance Intention",
                            options=intent_opts,
                            index=cur_idx,
                            key=f"ev_int_{ev.id}",
                        )
                        in_sched = st.checkbox(
                            "In My Schedule",
                            value=bm.added_to_schedule if bm else True,
                            key=f"ev_sch_{ev.id}",
                        )
                        if st.button(
                            "Update Bookmark" if bm else "Save Event",
                            key=f"ev_save_{ev.id}",
                            use_container_width=True,
                            type="primary" if not bm else "secondary",
                        ):
                            if bm:
                                bm.attendance_status = intent
                                bm.added_to_schedule = in_sched
                            else:
                                session.add(
                                    EventBookmark(
                                        user_id=user_id,
                                        event_id=ev.id,
                                        attendance_status=intent,
                                        added_to_schedule=in_sched,
                                    )
                                )
                            session.commit()
                            st.toast("Event saved to your schedule!")
                            st.rerun()

                        if bm and st.button("Remove", key=f"ev_rem_{ev.id}", use_container_width=True):
                            session.delete(bm)
                            session.commit()
                            st.rerun()

        with tab_schedule:
            scheduled = [ev for ev in events if ev.id in bookmarks and bookmarks[ev.id].added_to_schedule]
            if not scheduled:
                st.info("Your personal event schedule is empty. Save an event from the Event Feed.")
            else:
                ics_items = [
                    {
                        "uid": f"event-{ev.id}@campusconnect.local",
                        "title": ev.title,
                        "datetime": ev.event_datetime,
                        "description": f"{ev.organizer} — {ev.description}",
                        "location": ev.location,
                    }
                    for ev in scheduled
                ]
                ics_data = generate_ics_calendar(ics_items, "CampusConnect Student Events")
                st.download_button(
                    "Export My Event Schedule (.ICS)",
                    data=ics_data.encode("utf-8"),
                    file_name="campusconnect_events.ics",
                    mime="text/calendar",
                )
                for ev in scheduled:
                    bm = bookmarks[ev.id]
                    with st.container(border=True):
                        st.markdown(f"**{ev.title}** · _{bm.attendance_status}_")
                        st.caption(f"{format_datetime(ev.event_datetime)} · {ev.location} · {ev.organizer}")

        with tab_timeline:
            if not filtered:
                st.info("No events available for timeline chart.")
            else:
                df = pd.DataFrame(
                    [
                        {
                            "Event": ev.title[:45],
                            "Start": ev.event_datetime,
                            "End": ev.end_datetime or ev.event_datetime,
                            "Category": ev.category,
                            "Mode": ev.mode,
                        }
                        for ev in filtered
                    ]
                )
                fig = px.scatter(
                    df,
                    x="Start",
                    y="Event",
                    color="Category",
                    symbol="Mode",
                    title="Upcoming Events Timeline",
                )
                fig.update_traces(marker=dict(size=12))
                fig.update_layout(height=360, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
                st.plotly_chart(fig, use_container_width=True)


render()
