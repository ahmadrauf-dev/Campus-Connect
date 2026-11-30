"""Page 10: Submit an Opportunity (Enters Pending Moderation Queue)."""

from __future__ import annotations

import streamlit as st
from sqlalchemy import select

from components.navigation import ensure_session_defaults
from config import COMPENSATION_TYPES, OPPORTUNITY_CATEGORIES, WORK_MODES
from database.db import session_scope
from database.models import OpportunitySubmission
from services.opportunity_service import check_duplicate_submission, submit_opportunity_for_review
from utils.dates import format_date
from utils.validators import (
    parse_comma_list,
    parse_deadline_input,
    validate_deadline,
    validate_required_text,
    validate_url,
)


def render() -> None:
    with session_scope() as session:
        user_id = ensure_session_defaults(session)

        st.markdown("## Submit an Opportunity")
        st.caption(
            "Share an internship, scholarship, hackathon, workshop, or research opening with students. "
            "All submissions enter a **Pending review** moderation queue and are never automatically marked verified."
        )

        with st.form("submit_opportunity_form", clear_on_submit=True):
            c1, c2 = st.columns(2)
            title = c1.text_input("Opportunity Title *", placeholder="e.g. Summer Data Science Internship")
            organization = c2.text_input("Organization / University *", placeholder="e.g. NUST AI Lab")

            c3, c4, c5 = st.columns(3)
            category = c3.selectbox("Category *", options=OPPORTUNITY_CATEGORIES)
            work_mode = c4.selectbox("Work Mode *", options=WORK_MODES)
            location = c5.text_input("Location *", placeholder="e.g. Islamabad, Pakistan or Remote")

            description = st.text_area(
                "Description *",
                placeholder="Describe the role, program goals, and what students will learn or build...",
                height=100,
            )
            eligibility = st.text_area(
                "Eligibility Criteria *",
                placeholder="e.g. Open to 2nd-4th year CS/DS undergraduates",
                height=70,
            )

            c6, c7, c8 = st.columns(3)
            req_skills_raw = c6.text_input("Required Skills (comma-separated)", placeholder="Python, SQL, Git")
            comp_type = c7.selectbox("Compensation Type", options=COMPENSATION_TYPES, index=0)
            comp_details = c8.text_input("Compensation Details", placeholder="e.g. PKR 45,000/month or Free")

            c9, c10 = st.columns(2)
            is_rolling = c9.checkbox("Rolling deadline (no fixed closing date)")
            deadline_dt = c10.date_input("Application Deadline", value=None, disabled=is_rolling)

            u1, u2, u3 = st.columns(3)
            official_url = u1.text_input("Official Organization Website *", placeholder="https://...")
            application_url = u2.text_input("Application URL *", placeholder="https://...")
            source_url = u3.text_input("Primary Source URL *", placeholder="https://...")

            o1, o2 = st.columns(2)
            organizer_info = o1.text_input("Organizer / Society Name", placeholder="Your name or society")
            contact_details = o2.text_input("Contact Email / Reference (for moderators)", placeholder="name@university.edu.pk")

            submitted = st.form_submit_button("Submit for Moderation Review", type="primary", use_container_width=True)
            if submitted:
                checks = [
                    validate_required_text(title, "Opportunity Title", min_length=4),
                    validate_required_text(organization, "Organization", min_length=2),
                    validate_required_text(location, "Location", min_length=2),
                    validate_required_text(description, "Description", min_length=20),
                    validate_required_text(eligibility, "Eligibility Criteria", min_length=5),
                    validate_url(official_url, "Official Website", required=True),
                    validate_url(application_url, "Application URL", required=True),
                    validate_url(source_url, "Source URL", required=True),
                ]
                if not is_rolling:
                    checks.append(validate_deadline(deadline_dt, allow_past=False, required=True))

                errors = [msg for ok, msg in checks if not ok]
                if check_duplicate_submission(session, title, organization):
                    errors.append("A listing or pending submission with this title and organization already exists.")

                if errors:
                    for err in errors:
                        st.error(err)
                else:
                    sub = submit_opportunity_for_review(
                        session,
                        user_id,
                        {
                            "title": title,
                            "organization": organization,
                            "category": category,
                            "description": description,
                            "eligibility_summary": eligibility,
                            "required_skills": parse_comma_list(req_skills_raw),
                            "location": location,
                            "work_mode": work_mode,
                            "compensation_type": comp_type,
                            "compensation_details": comp_details or "Not specified",
                            "deadline": None if is_rolling else parse_deadline_input(deadline_dt),
                            "official_url": official_url.strip(),
                            "application_url": application_url.strip(),
                            "source_url": source_url.strip(),
                            "contact_details": contact_details.strip(),
                            "organizer_info": organizer_info.strip(),
                        },
                    )
                    session.commit()
                    st.success(
                        f"Submitted '{sub.title}' (ID #{sub.id}). Status: **{sub.status}**. "
                        "A moderator will review your source links before publishing."
                    )

        st.divider()
        st.subheader("Your Submission History")
        my_subs = list(
            session.scalars(
                select(OpportunitySubmission)
                .where(OpportunitySubmission.submitted_by_user_id == user_id)
                .order_by(OpportunitySubmission.created_at.desc())
            ).all()
        )
        if not my_subs:
            st.caption("You have not submitted any opportunities yet.")
        else:
            for sub in my_subs:
                with st.container(border=True):
                    st.markdown(f"**{sub.title}** — {sub.organization} · Status: **{sub.status}**")
                    st.caption(f"Category: {sub.category} · Submitted {format_date(sub.created_at)}")
                    if sub.reviewer_notes:
                        st.caption(f"Moderator note: {sub.reviewer_notes}")


render()
