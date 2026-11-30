"""Pages 11, 12 & 13: Admin Moderation, Verification Evidence, Trust & Safety, and Platform Analytics."""

from __future__ import annotations

import hmac

import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import func, select

from components.metrics import render_bar_chart, render_horizontal_bar_chart, render_kpi_row
from components.navigation import ensure_session_defaults
from config import OPPORTUNITY_CATEGORIES, VERIFICATION_STATUSES, get_admin_credentials
from database.db import session_scope
from database.models import (
    CollaborationPost,
    Opportunity,
    OpportunitySubmission,
    Report,
    User,
    utcnow,
)
from services.opportunity_service import (
    approve_submission,
    compute_platform_analytics,
    reject_submission,
    verify_opportunity_with_evidence,
)
from utils.dates import format_date
from utils.validators import parse_comma_list


def _render_admin_gate() -> bool:
    """Enforce admin credentials via environment/secrets (never hardcoded)."""
    if st.session_state.get("is_admin_authenticated"):
        return True

    expected_user, expected_pass = get_admin_credentials()
    st.markdown("## Admin & Moderation Console")
    if not expected_pass:
        st.warning(
            "Admin access is disabled because `ADMIN_PASSWORD` is not configured. "
            "Set `ADMIN_PASSWORD` in `.env` or `.streamlit/secrets.toml` and restart or reload."
        )
        return False

    st.info("Sign in with your moderator credentials (configured via environment variables or Streamlit secrets).")
    with st.form("admin_page_login", clear_on_submit=True):
        u = st.text_input("Admin Username", value=expected_user)
        p = st.text_input("Admin Password", type="password")
        if st.form_submit_button("Unlock Admin Console", type="primary"):
            if hmac.compare_digest(u.strip(), expected_user) and hmac.compare_digest(p, expected_pass):
                st.session_state["is_admin_authenticated"] = True
                st.rerun()
            else:
                st.error("Invalid admin credentials.")
    return False


def render() -> None:
    if not _render_admin_gate():
        return

    with session_scope() as session:
        ensure_session_defaults(session)
        reviewer_name, _ = get_admin_credentials()

        st.markdown("## Admin Moderation, Trust & Platform Analytics")
        st.caption(
            "Review community submissions, perform evidence-based verification, resolve safety reports, and monitor platform health."
        )

        analytics = compute_platform_analytics(session)
        render_kpi_row(
            [
                ("Total Opportunities", analytics["total_opportunities"], f"{analytics['verified_opportunities']} verified"),
                ("Pending Submissions", analytics["pending_reviews"], None),
                ("Open Safety Reports", analytics["open_reports"], None),
                ("Student Profiles", analytics["student_profiles"], None),
                ("Applications Tracked", analytics["applications_tracked"], f"{analytics['saved_opportunities']} saved"),
            ]
        )

        tab_subs, tab_opps, tab_reports, tab_analytics = st.tabs(
            [
                f"Moderation Queue ({analytics['pending_reviews']})",
                "Listings & Evidence Verification",
                f"Safety Reports ({analytics['open_reports']})",
                "Platform Analytics",
            ]
        )

        # TAB 1: Submission Queue
        with tab_subs:
            st.subheader("Submitted Opportunities Queue")
            subs = list(
                session.scalars(
                    select(OpportunitySubmission).order_by(OpportunitySubmission.created_at.desc())
                ).all()
            )
            if not subs:
                st.info("No community submissions in the queue.")
            for sub in subs:
                with st.expander(f"[{sub.status}] {sub.title} — {sub.organization}", expanded=(sub.status == "Pending review")):
                    st.write(sub.description)
                    st.write(f"**Category:** {sub.category} | **Mode:** {sub.work_mode} | **Location:** {sub.location}")
                    st.write(f"**Eligibility:** {sub.eligibility_summary}")
                    st.write(f"**Skills:** {', '.join(sub.required_skills) or 'Not specified'}")
                    st.write(
                        f"**Official URL:** {sub.official_url or 'None'} | "
                        f"**App URL:** {sub.application_url or 'None'} | "
                        f"**Source URL:** {sub.source_url or 'None'}"
                    )
                    st.caption(f"Organizer info: {sub.organizer_info or 'Not provided'} · Contact: {sub.contact_details or 'Not provided'}")

                    if sub.status == "Pending review":
                        with st.form(f"mod_sub_{sub.id}"):
                            st.markdown("**Verification Evidence Checklist (Required to mark Verified):**")
                            c1, c2, c3 = st.columns(3)
                            chk_src = c1.checkbox("Official source checked", key=f"ms_src_{sub.id}")
                            chk_org = c2.checkbox("Organization identity verified", key=f"ms_org_{sub.id}")
                            chk_dl = c3.checkbox("Deadline confirmed", key=f"ms_dl_{sub.id}")
                            mark_ver = st.checkbox("Publish as Verified (requires all 3 checks)", key=f"ms_ver_{sub.id}")
                            notes = st.text_input("Reviewer Notes", key=f"ms_notes_{sub.id}")

                            b1, b2 = st.columns(2)
                            if b1.form_submit_button("Approve & Publish", type="primary", use_container_width=True):
                                if mark_ver and not (chk_src and chk_org and chk_dl):
                                    st.error("Check all 3 verification evidence boxes to publish as Verified, or uncheck 'Publish as Verified' to publish as Unverified.")
                                else:
                                    opp = approve_submission(
                                        session,
                                        sub.id,
                                        reviewer_name=reviewer_name,
                                        mark_verified=mark_ver,
                                        official_source_checked=chk_src,
                                        organization_verified=chk_org,
                                        deadline_checked=chk_dl,
                                        evidence_notes=notes,
                                    )
                                    session.commit()
                                    st.success(f"Approved as Opportunity #{opp.id} ({opp.verification_status}).")
                                    st.rerun()

                            if b2.form_submit_button("Reject Submission", use_container_width=True):
                                reject_submission(session, sub.id, reviewer_name=reviewer_name, reason=notes)
                                session.commit()
                                st.warning("Submission rejected.")
                                st.rerun()
                    else:
                        st.caption(f"Reviewed by {sub.reviewed_by} on {format_date(sub.reviewed_at)} · {sub.reviewer_notes}")

        # TAB 2: Listings Management & Evidence-Based Verification
        with tab_opps:
            st.subheader("Manage All Opportunities & Verification Records")
            f1, f2 = st.columns([2, 1])
            q_opp = f1.text_input("Filter listings by title or organization", key="adm_opp_q")
            v_filter = f2.selectbox("Verification Status", options=["All"] + VERIFICATION_STATUSES, key="adm_opp_vf")

            all_opps = list(session.scalars(select(Opportunity).order_by(Opportunity.id.desc())).all())
            filtered_opps = [
                o
                for o in all_opps
                if (not q_opp.strip() or q_opp.strip().lower() in f"{o.title} {o.organization}".lower())
                and (v_filter == "All" or o.verification_status == v_filter)
            ]

            for opp in filtered_opps:
                with st.expander(f"#{opp.id} · {opp.title} ({opp.organization}) — [{opp.verification_status}]"):
                    with st.form(f"adm_edit_opp_{opp.id}"):
                        ec1, ec2 = st.columns(2)
                        e_title = ec1.text_input("Title", value=opp.title, key=f"ae_t_{opp.id}")
                        e_org = ec2.text_input("Organization", value=opp.organization, key=f"ae_o_{opp.id}")
                        ec3, ec4, ec5 = st.columns(3)
                        cat_idx = OPPORTUNITY_CATEGORIES.index(opp.category) if opp.category in OPPORTUNITY_CATEGORIES else 0
                        e_cat = ec3.selectbox("Category", options=OPPORTUNITY_CATEGORIES, index=cat_idx, key=f"ae_c_{opp.id}")
                        e_loc = ec4.text_input("Location", value=opp.location, key=f"ae_l_{opp.id}")
                        e_active = ec5.checkbox("Active Listing", value=opp.is_active, key=f"ae_a_{opp.id}")
                        e_skills = st.text_input(
                            "Required Skills (comma-separated)",
                            value=", ".join(opp.required_skills or []),
                            key=f"ae_sk_{opp.id}",
                        )
                        e_official = st.text_input("Official URL", value=opp.official_url, key=f"ae_u_{opp.id}")
                        if st.form_submit_button("Save Listing Edits"):
                            opp.title = e_title.strip() or opp.title
                            opp.organization = e_org.strip() or opp.organization
                            opp.category = e_cat
                            opp.location = e_loc.strip() or "Not specified"
                            opp.is_active = e_active
                            opp.required_skills = parse_comma_list(e_skills)
                            opp.official_url = e_official.strip()
                            opp.last_updated = utcnow()
                            session.commit()
                            st.success("Listing updated.")
                            st.rerun()

                    st.markdown("**Evidence-Based Verification Check**")
                    with st.form(f"adm_verify_{opp.id}"):
                        vc1, vc2, vc3 = st.columns(3)
                        v_src = vc1.checkbox("Working official/source URL", key=f"av_s_{opp.id}")
                        v_org = vc2.checkbox("Organization identity reviewed", key=f"av_o_{opp.id}")
                        v_dl = vc3.checkbox("Deadline checked", key=f"av_d_{opp.id}")
                        v_note = st.text_input("Evidence Notes *", placeholder="Document what was checked...", key=f"av_n_{opp.id}")

                        vb1, vb2 = st.columns(2)
                        if vb1.form_submit_button("Mark Verified (Requires Evidence)", type="primary"):
                            try:
                                verify_opportunity_with_evidence(
                                    session,
                                    opp.id,
                                    reviewer_name=reviewer_name,
                                    official_source_checked=v_src,
                                    organization_verified=v_org,
                                    deadline_checked=v_dl,
                                    evidence_notes=v_note or "Evidence verified by admin.",
                                )
                                session.commit()
                                st.success("Opportunity verified with audit record!")
                                st.rerun()
                            except ValueError as err:
                                st.error(str(err))

                        if vb2.form_submit_button("Mark Expired"):
                            opp.verification_status = "Expired"
                            opp.is_active = False
                            opp.last_updated = utcnow()
                            session.commit()
                            st.warning("Marked as Expired.")
                            st.rerun()

                    c_del = st.checkbox("Confirm remove duplicate/invalid listing", key=f"adm_cdel_{opp.id}")
                    if st.button("Delete Listing", key=f"adm_del_{opp.id}", disabled=not c_del):
                        session.delete(opp)
                        session.commit()
                        st.toast("Listing deleted.")
                        st.rerun()

        # TAB 3: Trust & Safety Reports
        with tab_reports:
            st.subheader("User Trust & Safety Reports")
            reports = list(session.scalars(select(Report).order_by(Report.created_at.desc())).all())
            users_map = {u.id: u for u in session.scalars(select(User)).all()}

            if not reports:
                st.info("No safety reports submitted.")
            for rep in reports:
                opp = session.get(Opportunity, rep.opportunity_id)
                reporter = users_map.get(rep.reported_by_user_id)
                with st.container(border=True):
                    st.markdown(
                        f"**[{rep.status}] {rep.reason}** — Listing: _{opp.title if opp else f'#{rep.opportunity_id}'}_"
                    )
                    st.caption(f"Reported by {reporter.display_name if reporter else 'User'} on {format_date(rep.created_at)}")
                    st.write(rep.details)

                    with st.form(f"resolve_rep_{rep.id}"):
                        rc1, rc2 = st.columns([1, 2])
                        new_st = rc1.selectbox(
                            "Report Status",
                            options=["Open", "Under Review", "Resolved", "Dismissed"],
                            index=["Open", "Under Review", "Resolved", "Dismissed"].index(rep.status),
                            key=f"rs_st_{rep.id}",
                        )
                        res_notes = rc2.text_input("Resolution Notes", value=rep.resolution_notes, key=f"rs_nt_{rep.id}")
                        deactivate = st.checkbox("Deactivate & mark reported listing as Rejected", key=f"rs_deact_{rep.id}")
                        if st.form_submit_button("Save Resolution"):
                            rep.status = new_st
                            rep.resolution_notes = res_notes.strip()
                            rep.resolved_by = reviewer_name
                            rep.resolved_at = utcnow()
                            if deactivate and opp:
                                opp.is_active = False
                                opp.verification_status = "Rejected"
                            session.commit()
                            st.success("Report updated.")
                            st.rerun()

        # TAB 4: Platform Analytics (Page 13)
        with tab_analytics:
            st.subheader("Platform Analytics (Calculated Live from Database)")
            render_kpi_row(
                [
                    ("New Listings (7d)", analytics["new_listings_7d"], None),
                    ("Expired Listings", analytics["expired_opportunities"], None),
                    ("Active Recruitment Posts", analytics["active_recruitments"], None),
                    ("Saved Total", analytics["saved_opportunities"], None),
                ]
            )

            ch1, ch2 = st.columns(2)
            with ch1:
                render_bar_chart(
                    analytics["category_counts"],
                    title="Opportunities by Category",
                    x_label="Category",
                    y_label="Listings",
                )
            with ch2:
                render_horizontal_bar_chart(
                    analytics["top_skills"],
                    title="Most Requested Skills Across Listings",
                    x_label="Required Count",
                    y_label="Skill",
                )

            # Most active recruitment posts by request count
            posts = list(session.scalars(select(CollaborationPost)).all())
            if posts:
                from database.models import CollaborationRequest

                req_counts = dict(
                    session.execute(
                        select(CollaborationRequest.collaboration_post_id, func.count(CollaborationRequest.id))
                        .where(CollaborationRequest.collaboration_post_id.is_not(None))
                        .group_by(CollaborationRequest.collaboration_post_id)
                    ).all()
                )
                post_rows = [
                    {
                        "Project": p.project_name[:42],
                        "Status": p.status,
                        "Members Needed": p.members_needed,
                        "Interest Requests": req_counts.get(p.id, 0),
                    }
                    for p in posts
                ]
                df_posts = pd.DataFrame(post_rows).sort_values("Interest Requests", ascending=False)
                st.markdown("**Recruitment Posts Activity**")
                st.dataframe(df_posts, use_container_width=True, hide_index=True)


render()
