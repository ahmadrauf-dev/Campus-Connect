"""Page 5: Application Tracker (Kanban & Table, Timeline, CSV Export)."""

from __future__ import annotations

from datetime import date

import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import select

from components.metrics import render_kpi_row
from components.navigation import ensure_session_defaults
from config import APPLICATION_STATUSES
from database.db import session_scope
from database.models import Application, Opportunity
from services.opportunity_service import add_application, get_application_metrics
from utils.dates import format_date, generate_ics_calendar
from utils.validators import validate_required_text, validate_url


def render() -> None:
    with session_scope() as session:
        user_id = ensure_session_defaults(session)

        st.markdown("## Application Tracker")
        st.caption("Track every internship, scholarship, and hackathon from Interested to Accepted, with follow-up reminders and CSV/ICS export.")

        metrics = get_application_metrics(session, user_id)
        render_kpi_row(
            [
                ("Total Applications", metrics["total"], None),
                ("Active Pipeline", metrics["active"], None),
                ("Interviews", metrics["interviews"], None),
                ("Accepted", metrics["accepted"], None),
                ("Conversion Rate", f"{metrics['conversion_rate']}%", None),
            ]
        )

        # Add new application form
        with st.expander("+ Add New Application (from Platform or External)", expanded=False):
            active_opps = list(
                session.scalars(select(Opportunity).where(Opportunity.is_active.is_(True)).order_by(Opportunity.title.asc())).all()
            )
            opp_options = {0: "Manual / External Opportunity"} | {o.id: f"{o.title} ({o.organization})" for o in active_opps}
            selected_opp_id = st.selectbox(
                "Link Existing Opportunity (Optional)",
                options=list(opp_options.keys()),
                format_func=lambda oid: opp_options[oid],
                key="app_add_opp_link",
            )
            linked_opp = next((o for o in active_opps if o.id == selected_opp_id), None)

            with st.form("add_application_form", clear_on_submit=True):
                c1, c2 = st.columns(2)
                title = c1.text_input(
                    "Opportunity Title *",
                    value=linked_opp.title if linked_opp else "",
                    key="app_new_title",
                )
                org = c2.text_input(
                    "Organization *",
                    value=linked_opp.organization if linked_opp else "",
                    key="app_new_org",
                )
                c3, c4, c5 = st.columns(3)
                status = c3.selectbox("Initial Status", options=APPLICATION_STATUSES, index=0, key="app_new_status")
                applied_dt = c4.date_input("Application Date (Optional)", value=None, key="app_new_applied_dt")
                follow_dt = c5.date_input("Follow-up Date (Optional)", value=None, key="app_new_follow_dt")

                url = st.text_input(
                    "Opportunity URL (Optional)",
                    value=(linked_opp.application_url or linked_opp.official_url) if linked_opp else "",
                    key="app_new_url",
                )
                next_action = st.text_input("Next Action", placeholder="e.g. Tailored resume & email recruiter", key="app_new_next")
                notes = st.text_area("Personal Notes", height=70, key="app_new_notes")

                if st.form_submit_button("Add to Tracker", type="primary"):
                    ok_t, msg_t = validate_required_text(title, "Opportunity Title")
                    ok_o, msg_o = validate_required_text(org, "Organization")
                    ok_u, msg_u = validate_url(url, "Opportunity URL", required=False)
                    if not (ok_t and ok_o and ok_u):
                        for ok, msg in [(ok_t, msg_t), (ok_o, msg_o), (ok_u, msg_u)]:
                            if not ok:
                                st.error(msg)
                    else:
                        _, created = add_application(
                            session,
                            user_id,
                            opportunity_id=linked_opp.id if linked_opp else None,
                            title=title,
                            organization=org,
                            opportunity_url=url,
                            status=status,
                            applied_date=applied_dt,
                            follow_up_date=follow_dt,
                            next_action=next_action,
                            notes=notes,
                        )
                        session.commit()
                        if created:
                            st.success("Application added to tracker!")
                            st.rerun()
                        else:
                            st.warning("This opportunity is already in your Application Tracker.")

        apps = list(
            session.scalars(
                select(Application).where(Application.user_id == user_id).order_by(Application.updated_at.desc())
            ).all()
        )

        if not apps:
            st.info("No applications tracked yet. Add one above or click 'Track App' on any listing in Discover & Match.")
            return

        # Export buttons (CSV + ICS)
        export_rows = [
            {
                "Title": a.title,
                "Organization": a.organization,
                "Status": a.status,
                "Applied Date": a.applied_date.isoformat() if a.applied_date else "",
                "Interview Date": a.interview_date.isoformat() if a.interview_date else "",
                "Follow-up Date": a.follow_up_date.isoformat() if a.follow_up_date else "",
                "Next Action": a.next_action,
                "Notes": a.notes,
                "URL": a.opportunity_url,
            }
            for a in apps
        ]
        csv_bytes = pd.DataFrame(export_rows).to_csv(index=False).encode("utf-8")

        ics_items = []
        for a in apps:
            if a.follow_up_date:
                ics_items.append(
                    {
                        "uid": f"app-followup-{a.id}@campusconnect.local",
                        "title": f"Follow up: {a.title} ({a.organization})",
                        "datetime": a.follow_up_date,
                        "description": a.next_action or a.notes,
                        "location": a.opportunity_url,
                    }
                )
            if a.interview_date:
                ics_items.append(
                    {
                        "uid": f"app-interview-{a.id}@campusconnect.local",
                        "title": f"Interview: {a.title} ({a.organization})",
                        "datetime": a.interview_date,
                        "description": a.notes,
                        "location": a.opportunity_url,
                    }
                )
        ics_str = generate_ics_calendar(ics_items, "CampusConnect Application Dates")

        ex1, ex2, _ = st.columns([1.2, 1.2, 2])
        ex1.download_button(
            "Download History (CSV)",
            data=csv_bytes,
            file_name="campusconnect_applications.csv",
            mime="text/csv",
            use_container_width=True,
        )
        ex2.download_button(
            "Export Dates (ICS)",
            data=ics_str.encode("utf-8"),
            file_name="campusconnect_application_dates.ics",
            mime="text/calendar",
            use_container_width=True,
        )

        tab_board, tab_manage, tab_timeline = st.tabs(["Kanban Overview", "Manage & Edit Applications", "Timeline View"])

        with tab_board:
            stage_groups = [
                ("Early Stage", ["Interested", "Saved", "Preparing"]),
                ("Submitted & Active", ["Applied", "Assessment", "Interview"]),
                ("Outcomes", ["Accepted", "Rejected", "Withdrawn"]),
            ]
            cols = st.columns(3)
            for col, (group_title, statuses) in zip(cols, stage_groups):
                with col:
                    group_apps = [a for a in apps if a.status in statuses]
                    st.markdown(f"#### {group_title} ({len(group_apps)})")
                    if not group_apps:
                        st.caption("No applications in this stage.")
                    for a in group_apps:
                        with st.container(border=True):
                            st.markdown(f"**{a.title}**")
                            st.caption(f"{a.organization} · **{a.status}**")
                            if a.follow_up_date:
                                st.caption(f"Follow-up: {format_date(a.follow_up_date)}")
                            if a.next_action:
                                st.caption(f"Next: {a.next_action}")

        with tab_manage:
            status_filter = st.multiselect(
                "Filter by Status",
                options=APPLICATION_STATUSES,
                default=[],
                key="app_manage_filter",
            )
            filtered_apps = [a for a in apps if not status_filter or a.status in status_filter]
            for a in filtered_apps:
                with st.expander(f"{a.title} — {a.organization} [{a.status}]", expanded=False):
                    with st.form(f"edit_app_form_{a.id}"):
                        ec1, ec2 = st.columns(2)
                        new_status = ec1.selectbox(
                            "Status",
                            options=APPLICATION_STATUSES,
                            index=APPLICATION_STATUSES.index(a.status) if a.status in APPLICATION_STATUSES else 0,
                            key=f"ed_st_{a.id}",
                        )
                        new_url = ec2.text_input("Opportunity URL", value=a.opportunity_url, key=f"ed_url_{a.id}")

                        dc1, dc2, dc3 = st.columns(3)
                        new_applied = dc1.date_input("Applied Date", value=a.applied_date, key=f"ed_ap_{a.id}")
                        new_interview = dc2.date_input("Interview Date", value=a.interview_date, key=f"ed_int_{a.id}")
                        new_follow = dc3.date_input("Follow-up Date", value=a.follow_up_date, key=f"ed_fol_{a.id}")

                        new_next = st.text_input("Next Action", value=a.next_action, key=f"ed_nx_{a.id}")
                        new_notes = st.text_area("Notes", value=a.notes, height=75, key=f"ed_nt_{a.id}")

                        if st.form_submit_button("Update Application", type="primary"):
                            ok_u, msg_u = validate_url(new_url, "Opportunity URL", required=False)
                            if not ok_u:
                                st.error(msg_u)
                            else:
                                a.status = new_status
                                a.opportunity_url = new_url.strip()
                                a.applied_date = new_applied
                                a.interview_date = new_interview
                                a.follow_up_date = new_follow
                                a.next_action = new_next.strip()
                                a.notes = new_notes.strip()
                                session.commit()
                                st.success("Application updated.")
                                st.rerun()

                    # Confirmation before destructive delete
                    confirm_del = st.checkbox(
                        "Confirm permanent deletion of this application",
                        key=f"confirm_del_app_{a.id}",
                    )
                    if st.button(
                        "Delete Entry",
                        key=f"del_app_{a.id}",
                        disabled=not confirm_del,
                    ):
                        session.delete(a)
                        session.commit()
                        st.toast("Application deleted.")
                        st.rerun()

        with tab_timeline:
            tl_rows = []
            for a in apps:
                if a.applied_date:
                    tl_rows.append({"Date": a.applied_date, "Event": f"Applied: {a.title}", "Status": a.status})
                if a.interview_date:
                    tl_rows.append({"Date": a.interview_date, "Event": f"Interview: {a.title}", "Status": "Interview"})
                if a.follow_up_date:
                    tl_rows.append({"Date": a.follow_up_date, "Event": f"Follow-up: {a.title}", "Status": a.status})
            if not tl_rows:
                st.info("Add application, interview, or follow-up dates to view your timeline.")
            else:
                df_tl = pd.DataFrame(tl_rows).sort_values("Date")
                fig = px.scatter(
                    df_tl,
                    x="Date",
                    y="Event",
                    color="Status",
                    title="Application Milestones & Follow-ups",
                )
                fig.update_traces(marker=dict(size=12))
                fig.update_layout(height=340, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
                st.plotly_chart(fig, use_container_width=True)


render()
