"""Opportunity card and full Opportunity Detail View components."""

from __future__ import annotations

import streamlit as st
from sqlalchemy import select
from sqlalchemy.orm import Session

from config import REPORT_REASONS, SAFETY_NOTICES
from database.models import Application, Opportunity
from services.ai_service import (
    compare_resume_to_opportunity,
    explain_opportunity_match,
    generate_preparation_checklist,
    summarize_opportunity,
)
from services.opportunity_service import (
    add_application,
    get_student_profile_and_skills,
    remove_saved_opportunity,
    save_opportunity,
)
from services.recommendation_service import RankedOpportunity
from services.safety_service import submit_report
from utils.dates import deadline_status, format_date
from utils.formatters import (
    display_or_not_specified,
    extract_text_from_resume,
    safe_html_text,
)


def _badge_class(color: str) -> str:
    return {
        "green": "cc-badge-green",
        "amber": "cc-badge-amber",
        "red": "cc-badge-red",
        "blue": "cc-badge-blue",
        "info": "cc-badge-blue",
        "success": "cc-badge-green",
        "warning": "cc-badge-amber",
        "danger": "cc-badge-red",
    }.get(color, "cc-badge-gray")


def render_opportunity_card(
    session: Session,
    ranked: RankedOpportunity,
    user_id: int,
    saved_ids: set[int],
    key_prefix: str = "card",
    on_view_details_page: str | None = None,
) -> None:
    """Render a polished opportunity card with working Save, Track, and View Details actions."""
    opp = ranked.opportunity
    match = ranked.match
    trust = ranked.trust
    is_saved = opp.id in saved_ids

    dl_label, dl_sev = deadline_status(opp.deadline, opp.is_rolling)
    elig_color = {
        "Eligible": "green",
        "Potentially Eligible": "amber",
        "Ineligible": "red",
        "Unknown": "gray",
    }.get(match.eligibility_status, "gray")

    comp_display = opp.compensation_type
    if opp.compensation_details and opp.compensation_details != "Not specified":
        comp_display = f"{opp.compensation_type} ({opp.compensation_details})"

    skills_html = "".join(
        f'<span class="cc-chip">{safe_html_text(sk)}</span>'
        for sk in (opp.required_skills or [])[:5]
    )
    if not skills_html:
        skills_html = '<span class="cc-chip">Skills: Not specified</span>'

    demo_badge = '<span class="cc-badge cc-badge-gray">Demo Data</span>' if opp.is_demo else ""

    st.markdown(
        f"""
        <div class="cc-card">
            <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:0.75rem; flex-wrap:wrap;">
                <div>
                    <div class="cc-card-title">{safe_html_text(opp.title)}</div>
                    <div class="cc-card-sub">{safe_html_text(opp.organization)} · {safe_html_text(opp.work_mode)} · {safe_html_text(opp.location)}</div>
                </div>
                <div style="text-align:right;">
                    <span class="cc-badge cc-badge-blue">{match.score}% Match</span>
                    <span class="cc-badge {_badge_class(elig_color)}">{safe_html_text(match.eligibility_status)}</span>
                </div>
            </div>
            <div style="margin: 0.35rem 0 0.5rem 0;">
                <span class="cc-badge cc-badge-blue">{safe_html_text(opp.category)}</span>
                <span class="cc-badge {_badge_class(trust.badge_color)}">{safe_html_text(trust.label)}</span>
                <span class="cc-badge {_badge_class(dl_sev)}">{safe_html_text(dl_label)}</span>
                <span class="cc-badge cc-badge-gray">{safe_html_text(comp_display)}</span>
                {demo_badge}
            </div>
            <div style="font-size:0.86rem; margin-bottom:0.45rem;">
                <strong>Eligibility:</strong> {safe_html_text(display_or_not_specified(opp.eligibility_summary))}
            </div>
            <div>{skills_html}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    b1, b2, b3, b4 = st.columns([1.4, 1.1, 1.2, 1.5])
    with b1:
        if st.button("View Details", key=f"{key_prefix}_view_{opp.id}", use_container_width=True, type="primary"):
            st.session_state["selected_opportunity_id"] = opp.id
            if on_view_details_page:
                st.switch_page(on_view_details_page)
            else:
                st.rerun()

    with b2:
        save_lbl = "Saved (Remove)" if is_saved else "Save"
        if st.button(save_lbl, key=f"{key_prefix}_save_{opp.id}", use_container_width=True):
            if is_saved:
                remove_saved_opportunity(session, user_id, opp.id)
                session.commit()
                st.toast("Removed from Saved Opportunities.")
            else:
                save_opportunity(session, user_id, opp.id, category_tag=opp.category)
                session.commit()
                st.toast("Saved to your workspace.")
            st.rerun()

    with b3:
        existing_app = session.scalar(
            select(Application.id).where(
                Application.user_id == user_id,
                Application.opportunity_id == opp.id,
            )
        )
        if existing_app:
            st.button("Tracked", key=f"{key_prefix}_tracked_{opp.id}", disabled=True, use_container_width=True)
        else:
            if st.button("Track App", key=f"{key_prefix}_track_{opp.id}", use_container_width=True):
                add_application(
                    session,
                    user_id,
                    opportunity_id=opp.id,
                    title=opp.title,
                    organization=opp.organization,
                    opportunity_url=opp.application_url or opp.official_url,
                    status="Interested",
                )
                session.commit()
                st.toast("Added to Application Tracker as Interested.")
                st.rerun()

    with b4:
        st.caption(f"Deadline: {format_date(opp.deadline)} · {match.why_seeing_this[:62]}")


def render_opportunity_detail(
    session: Session,
    opp_id: int,
    user_id: int,
    use_ai: bool = False,
) -> None:
    """Render the full Opportunity Detail View with intelligence, actions, safety, and resume check."""
    opp = session.get(Opportunity, opp_id)
    if not opp:
        st.error("Opportunity not found.")
        if st.button("Back to Discovery", key="detail_back_missing"):
            st.session_state["selected_opportunity_id"] = None
            st.rerun()
        return

    from services.matching_service import score_opportunity_match
    from services.safety_service import assess_opportunity_trust

    profile, student_skills = get_student_profile_and_skills(session, user_id)
    match = score_opportunity_match(profile, student_skills, opp)
    trust = assess_opportunity_trust(session, opp)
    dl_label, _ = deadline_status(opp.deadline, opp.is_rolling)

    if st.button("← Back to Listings", key="detail_back_btn"):
        st.session_state["selected_opportunity_id"] = None
        st.rerun()

    # Header block
    st.markdown(f"## {opp.title}")
    st.caption(
        f"{opp.organization} · {opp.category} · {opp.work_mode} · {display_or_not_specified(opp.location)}"
        + (" · Demo Seed Data" if opp.is_demo else "")
    )

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Compatibility", f"{match.score}%")
    m2.metric("Eligibility", match.eligibility_status)
    m3.metric("Trust Status", trust.label)
    m4.metric("Deadline", dl_label)

    # Safety warnings if any
    if trust.warnings:
        st.warning("\n\n".join(trust.warnings))

    # Action bar
    existing_saved = opp.id in {
        s for s in session.scalars(select(Opportunity.id).join(Opportunity.saved_entries).where(Opportunity.id == opp.id))
    }
    # Accurate user-scoped check
    from services.opportunity_service import get_saved_opportunity_ids

    saved_ids = get_saved_opportunity_ids(session, user_id)
    is_saved = opp.id in saved_ids
    existing_app = session.scalar(
        select(Application).where(Application.user_id == user_id, Application.opportunity_id == opp.id)
    )

    a1, a2, a3, a4 = st.columns(4)
    with a1:
        if st.button("Remove Save" if is_saved else "Save Opportunity", key=f"det_save_{opp.id}", use_container_width=True):
            if is_saved:
                remove_saved_opportunity(session, user_id, opp.id)
                session.commit()
                st.toast("Removed from Saved.")
            else:
                save_opportunity(session, user_id, opp.id, category_tag=opp.category)
                session.commit()
                st.toast("Opportunity saved.")
            st.rerun()

    with a2:
        if existing_app:
            st.success(f"Tracked: {existing_app.status}")
        else:
            if st.button("Mark Interested & Track", key=f"det_interest_{opp.id}", use_container_width=True, type="primary"):
                add_application(
                    session,
                    user_id,
                    opportunity_id=opp.id,
                    title=opp.title,
                    organization=opp.organization,
                    opportunity_url=opp.application_url or opp.official_url,
                    status="Interested",
                )
                session.commit()
                st.toast("Added to Application Tracker!")
                st.rerun()

    with a3:
        target_url = opp.application_url or opp.official_url
        if target_url:
            st.link_button("Official Application Site", target_url, use_container_width=True)
        else:
            st.button("No URL Provided", disabled=True, key=f"det_nourl_{opp.id}", use_container_width=True)

    with a4:
        if st.button("Share Summary", key=f"det_share_{opp.id}", use_container_width=True):
            st.session_state[f"show_share_{opp.id}"] = not st.session_state.get(f"show_share_{opp.id}", False)

    if st.session_state.get(f"show_share_{opp.id}"):
        share_text = (
            f"{opp.title} — {opp.organization}\n"
            f"Category: {opp.category} | Mode: {opp.work_mode} | Deadline: {format_date(opp.deadline)}\n"
            f"Link: {opp.official_url or opp.application_url or 'Not specified'}"
        )
        st.code(share_text, language="text")

    st.divider()

    # Main 2-column detail layout
    left, right = st.columns([1.45, 1.0])

    with left:
        st.subheader("Opportunity Overview")
        st.write(display_or_not_specified(opp.description))

        st.markdown("**Responsibilities / Event Details**")
        st.write(display_or_not_specified(opp.responsibilities))

        st.markdown("**Eligibility & Required Qualifications**")
        st.write(f"**Eligibility:** {display_or_not_specified(opp.eligibility_summary)}")
        st.write(f"**Qualifications:** {display_or_not_specified(opp.required_qualifications)}")
        if opp.min_semester:
            st.write(f"**Minimum Semester:** {opp.min_semester}")
        if opp.required_academic_years:
            st.write(f"**Target Academic Years:** {', '.join(opp.required_academic_years)}")

        st.markdown("**Required & Preferred Skills**")
        st.write(f"**Required:** {', '.join(opp.required_skills) if opp.required_skills else 'Not specified'}")
        st.write(f"**Preferred:** {', '.join(opp.preferred_skills) if opp.preferred_skills else 'Not specified'}")

        st.markdown("**Compensation & Benefits**")
        st.write(f"**Compensation:** {opp.compensation_type} — {display_or_not_specified(opp.compensation_details)}")
        st.write(f"**Benefits:** {display_or_not_specified(opp.benefits)}")

        st.markdown("**Source & Verification Metadata**")
        st.write(f"**Original Source:** {display_or_not_specified(opp.original_source)}")
        st.write(f"**Official Website:** {display_or_not_specified(opp.official_url)}")
        st.write(f"**Source URL:** {display_or_not_specified(opp.source_url)}")
        st.write(f"**Date Posted:** {format_date(opp.date_posted)} | **Last Updated:** {format_date(opp.last_updated)}")
        st.write(f"**Verification Evidence:** {trust.evidence_summary}")

    with right:
        st.subheader("Why Am I Seeing This?")
        st.info(match.why_seeing_this)

        with st.expander("Compatibility Breakdown & Skill Match", expanded=True):
            st.write(f"**Matching Skills:** {', '.join(match.matching_skills) if match.matching_skills else 'None matched yet'}")
            st.write(
                f"**Missing Required Skills:** {', '.join(match.missing_required_skills) if match.missing_required_skills else 'None'}"
            )
            st.write(
                f"**Missing Preferred Skills:** {', '.join(match.missing_preferred_skills) if match.missing_preferred_skills else 'None'}"
            )
            st.markdown("**Scoring Breakdown (points contributed):**")
            for k, v in match.breakdown.items():
                st.caption(f"• {k.title()}: {v:.1f} pts")
            for r in match.reasons:
                st.caption(f"- {r}")

        with st.expander("Smart Summary & Prep Checklist", expanded=False):
            if st.button("Generate Summary & Checklist", key=f"det_ai_sum_{opp.id}", use_container_width=True):
                sum_res = summarize_opportunity(opp, use_ai=use_ai)
                chk_res = generate_preparation_checklist(opp, match, use_ai=use_ai)
                exp_res = explain_opportunity_match(profile, opp, match, use_ai=use_ai)
                st.session_state[f"det_insights_{opp.id}"] = (sum_res, chk_res, exp_res)

            cached = st.session_state.get(f"det_insights_{opp.id}")
            if cached:
                sum_res, chk_res, exp_res = cached
                if sum_res.notice:
                    st.caption(sum_res.notice)
                st.markdown("**Summary**")
                st.markdown(sum_res.content)
                st.markdown("**Fit Explanation**")
                st.markdown(exp_res.content)
                st.markdown("**Preparation Checklist**")
                st.markdown(chk_res.content)

        with st.expander("Resume-to-Opportunity Comparison (PDF / DOCX)", expanded=False):
            uploaded = st.file_uploader(
                "Upload your resume (PDF or DOCX)",
                type=["pdf", "docx"],
                key=f"det_resume_{opp.id}",
            )
            if uploaded is not None:
                text, err = extract_text_from_resume(uploaded.getvalue(), uploaded.name)
                if err:
                    st.error(err)
                else:
                    comp = compare_resume_to_opportunity(text, opp, use_ai=use_ai)
                    st.metric("Required Skills Keyword Coverage", f"{comp['coverage_pct']}%")
                    st.write(f"**Matched Required:** {', '.join(comp['matched_required']) or 'None'}")
                    st.write(f"**Missing Required:** {', '.join(comp['missing_required']) or 'None'}")
                    for sug in comp["suggestions"]:
                        st.caption(f"• {sug}")
                    if comp["ai_feedback"]:
                        st.markdown("**AI Improvement Suggestions**")
                        st.markdown(comp["ai_feedback"])
                    elif comp["notice"]:
                        st.caption(comp["notice"])
                    st.caption(comp["disclaimer"])

        with st.expander("Trust & Safety / Report Listing", expanded=False):
            st.markdown("**Student Safety Checklist:**")
            for notice in SAFETY_NOTICES:
                st.caption(f"• {notice}")

            with st.form(f"report_form_{opp.id}", clear_on_submit=True):
                reason = st.selectbox("Reason for Report", options=REPORT_REASONS, key=f"rep_reason_{opp.id}")
                details = st.text_area(
                    "Details / Evidence",
                    placeholder="Describe why this listing seems suspicious, misleading, or expired...",
                    key=f"rep_details_{opp.id}",
                )
                rep_submit = st.form_submit_button("Submit Safety Report", use_container_width=True)
                if rep_submit:
                    if len(details.strip()) < 8:
                        st.error("Please provide at least 8 characters of detail for moderators.")
                    else:
                        submit_report(session, opp.id, user_id, reason, details)
                        session.commit()
                        st.success("Report submitted to the moderation queue. Thank you for helping keep students safe.")
