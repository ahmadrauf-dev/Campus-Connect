"""Page 9: Structured Student Experience Portfolio & Export."""

from __future__ import annotations

import pandas as pd
import streamlit as st
from sqlalchemy import select

from components.navigation import ensure_session_defaults
from config import EXPERIENCE_SECTIONS
from database.db import session_scope
from database.models import Experience
from services.opportunity_service import get_student_profile_and_skills
from utils.dates import format_date
from utils.formatters import build_portfolio_pdf
from utils.validators import parse_comma_list, validate_required_text, validate_url


def render() -> None:
    with session_scope() as session:
        user_id = ensure_session_defaults(session)
        profile, skills = get_student_profile_and_skills(session, user_id)

        st.markdown("## Experience Portfolio")
        st.caption(
            "Build a structured record of your projects, internships, volunteering, leadership, certifications, competitions, and research. "
            "Entries are self-reported and are never marked as independently verified."
        )

        with st.expander("+ Add New Experience Entry", expanded=False):
            with st.form("add_experience_form", clear_on_submit=True):
                c1, c2, c3 = st.columns([1, 1.5, 1.5])
                section = c1.selectbox("Section *", options=EXPERIENCE_SECTIONS)
                title = c2.text_input("Title / Role *")
                org = c3.text_input("Organization / Institution *")

                description = st.text_area("Description & Impact *", height=85)

                d1, d2, d3 = st.columns([1, 1, 0.8])
                start_dt = d1.date_input("Start Date", value=None)
                end_dt = d2.date_input("End Date", value=None)
                is_current = d3.checkbox("Currently ongoing")

                skills_raw = st.text_input("Skills Demonstrated (comma-separated)", placeholder="Python, Leadership, SQL")
                u1, u2 = st.columns(2)
                rel_url = u1.text_input("Relevant Project / Organization URL (Optional)")
                cert_url = u2.text_input("Certificate / Evidence URL (Optional)")

                if st.form_submit_button("Add to Portfolio", type="primary"):
                    checks = [
                        validate_required_text(title, "Title"),
                        validate_required_text(org, "Organization"),
                        validate_required_text(description, "Description", min_length=10),
                        validate_url(rel_url, "Relevant URL"),
                        validate_url(cert_url, "Certificate URL"),
                    ]
                    errs = [m for ok, m in checks if not ok]
                    if start_dt and end_dt and not is_current and end_dt < start_dt:
                        errs.append("End date cannot be before start date.")
                    if errs:
                        for e in errs:
                            st.error(e)
                    else:
                        session.add(
                            Experience(
                                user_id=user_id,
                                section=section,
                                title=title.strip(),
                                organization=org.strip(),
                                description=description.strip(),
                                start_date=start_dt,
                                end_date=None if is_current else end_dt,
                                is_current=is_current,
                                skills_demonstrated=parse_comma_list(skills_raw),
                                relevant_url=rel_url.strip(),
                                certificate_url=cert_url.strip(),
                                is_demo=False,
                            )
                        )
                        session.commit()
                        st.success("Experience entry added!")
                        st.rerun()

        experiences = list(
            session.scalars(
                select(Experience)
                .where(Experience.user_id == user_id)
                .order_by(Experience.start_date.desc().nullslast(), Experience.created_at.desc())
            ).all()
        )

        # Export actions
        export_records = []
        for e in experiences:
            date_range = (
                f"{format_date(e.start_date)} – {'Present' if e.is_current else format_date(e.end_date)}"
                if e.start_date
                else ("Present" if e.is_current else "Dates not specified")
            )
            export_records.append(
                {
                    "section": e.section,
                    "title": e.title,
                    "organization": e.organization,
                    "description": e.description,
                    "date_range": date_range,
                    "skills_demonstrated": e.skills_demonstrated or [],
                    "relevant_url": e.relevant_url,
                    "certificate_url": e.certificate_url,
                }
            )

        profile_dict = {
            "full_name": profile.full_name if profile else "Student",
            "university": profile.university if profile else "",
            "degree": f"{profile.degree} ({profile.major})" if profile else "",
            "semester": profile.semester if profile else "",
            "bio": profile.bio if profile else "",
            "github_url": profile.github_url if profile else "",
            "linkedin_url": profile.linkedin_url if profile else "",
            "skills": skills,
        }

        ex1, ex2, _ = st.columns([1.2, 1.2, 2])
        pdf_bytes = build_portfolio_pdf(profile_dict, export_records)
        ex1.download_button(
            "Download Portfolio (PDF)",
            data=pdf_bytes,
            file_name="campusconnect_portfolio.pdf",
            mime="application/pdf",
            use_container_width=True,
        )
        csv_bytes = pd.DataFrame(export_records).to_csv(index=False).encode("utf-8")
        ex2.download_button(
            "Download Portfolio (CSV)",
            data=csv_bytes,
            file_name="campusconnect_portfolio.csv",
            mime="text/csv",
            use_container_width=True,
        )

        tab_manage, tab_preview = st.tabs(["Manage Portfolio Entries", "Public-Style Portfolio Preview"])

        with tab_manage:
            sec_filter = st.multiselect("Filter by Section", options=EXPERIENCE_SECTIONS, key="port_sec_filter")
            visible = [e for e in experiences if not sec_filter or e.section in sec_filter]
            if not visible:
                st.info("No portfolio entries yet. Add your first project, internship, or certification above.")
            for e in visible:
                with st.container(border=True):
                    c1, c2 = st.columns([4, 1])
                    date_lbl = (
                        f"{format_date(e.start_date)} – {'Present' if e.is_current else format_date(e.end_date)}"
                        if e.start_date
                        else "Dates not specified"
                    )
                    c1.markdown(f"**[{e.section}] {e.title}** — {e.organization}")
                    c1.caption(f"{date_lbl} · Self-reported")
                    c1.write(e.description)
                    if e.skills_demonstrated:
                        c1.caption("Skills: " + ", ".join(e.skills_demonstrated))
                    if e.relevant_url:
                        c1.caption(f"Link: {e.relevant_url}")
                    if e.certificate_url:
                        c1.caption(f"Certificate Reference: {e.certificate_url} (not independently verified)")
                    confirm = c2.checkbox("Confirm", key=f"conf_exp_{e.id}")
                    if c2.button("Delete", key=f"del_exp_{e.id}", disabled=not confirm, use_container_width=True):
                        session.delete(e)
                        session.commit()
                        st.rerun()

        with tab_preview:
            with st.container(border=True):
                st.markdown(f"## {profile_dict['full_name']}")
                st.caption(f"{profile_dict['degree']} · {profile_dict['university']} · Semester {profile_dict['semester']}")
                if profile_dict["bio"]:
                    st.write(profile_dict["bio"])
                if skills:
                    st.markdown("**Core Skills:** " + " · ".join(skills))
                st.divider()
                for sec in EXPERIENCE_SECTIONS:
                    sec_items = [r for r in export_records if r["section"] == sec]
                    if not sec_items:
                        continue
                    st.markdown(f"### {sec}")
                    for item in sec_items:
                        st.markdown(f"**{item['title']}** · _{item['organization']}_ ({item['date_range']})")
                        st.write(item["description"])
                        if item["skills_demonstrated"]:
                            st.caption("Skills demonstrated: " + ", ".join(item["skills_demonstrated"]))
                st.info(
                    "Transparency Note: All portfolio items and external certificate links shown here are student-provided and have not been independently verified by CampusConnect."
                )


render()
