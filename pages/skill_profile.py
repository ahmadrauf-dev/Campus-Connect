"""Page 8: Student Skills & Profile Management."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from components.navigation import ensure_session_defaults
from config import (
    ALLOWED_ACADEMIC_YEARS,
    EXPERIENCE_LEVELS,
    OPPORTUNITY_CATEGORIES,
    SKILL_PROFICIENCY_LEVELS,
)
from database.db import session_scope
from database.models import Project, Skill, StudentProfile, StudentSkill
from services.recommendation_service import suggest_skills_to_learn
from utils.formatters import calculate_profile_completion
from utils.validators import parse_comma_list, validate_required_text, validate_url

_PROF_POINTS = {"Beginner": 1, "Intermediate": 2, "Advanced": 3, "Expert": 4}


def render() -> None:
    with session_scope() as session:
        user_id = ensure_session_defaults(session)
        profile = session.scalar(
            select(StudentProfile)
            .options(
                selectinload(StudentProfile.student_skills).selectinload(StudentSkill.skill),
                selectinload(StudentProfile.projects),
            )
            .where(StudentProfile.user_id == user_id)
        )
        if not profile:
            st.error("Student profile record not found.")
            return

        skill_names = [ss.skill.name for ss in profile.student_skills if ss.skill]
        completion_pct, missing_items = calculate_profile_completion(
            profile, skill_count=len(skill_names), project_count=len(profile.projects)
        )

        st.markdown("## Skills & Student Profile")
        st.caption("Keep your academic details, technical skills, and preferences updated for accurate Opportunity Fit Engine recommendations.")

        st.progress(completion_pct / 100.0, text=f"Profile Completion: {completion_pct}%")
        if missing_items:
            st.caption("Recommended next additions: " + ", ".join(missing_items))

        col_form, col_skills = st.columns([1.3, 1.0])

        with col_form:
            st.subheader("Academic & Career Profile")
            with st.form("edit_profile_form"):
                c1, c2 = st.columns(2)
                full_name = c1.text_input("Full Name *", value=profile.full_name)
                university = c2.text_input("University *", value=profile.university)

                c3, c4, c5 = st.columns([1.2, 1.2, 0.8])
                degree = c3.text_input("Degree *", value=profile.degree)
                major = c4.text_input("Major / Specialization *", value=profile.major)
                semester = c5.number_input("Semester", min_value=1, max_value=12, value=max(1, profile.semester))

                c6, c7 = st.columns(2)
                year_opts = [y for y in ALLOWED_ACADEMIC_YEARS if y != "All Academic Years"]
                year_idx = year_opts.index(profile.academic_year) if profile.academic_year in year_opts else 0
                academic_year = c6.selectbox("Academic Year", options=year_opts, index=year_idx)

                lvl_opts = [l for l in EXPERIENCE_LEVELS if l != "All Levels"]
                lvl_idx = lvl_opts.index(profile.experience_level) if profile.experience_level in lvl_opts else 0
                exp_level = c7.selectbox("Experience Level", options=lvl_opts, index=lvl_idx)

                c8, c9, c10 = st.columns(3)
                pref_loc = c8.text_input("Preferred Location", value=profile.preferred_location)
                remote_opts = ["Any", "Remote", "Hybrid", "Onsite"]
                rem_idx = remote_opts.index(profile.remote_preference) if profile.remote_preference in remote_opts else 0
                remote_pref = c9.selectbox("Work Mode Preference", options=remote_opts, index=rem_idx)
                comp_opts = ["Any", "Paid", "Stipend", "Funded", "Unpaid"]
                comp_idx = comp_opts.index(profile.preferred_compensation) if profile.preferred_compensation in comp_opts else 0
                comp_pref = c10.selectbox("Preferred Compensation", options=comp_opts, index=comp_idx)

                pref_cats = st.multiselect(
                    "Preferred Opportunity Categories",
                    options=OPPORTUNITY_CATEGORIES,
                    default=[c for c in (profile.preferred_categories or []) if c in OPPORTUNITY_CATEGORIES],
                )
                acad_int = st.text_input(
                    "Academic Interests (comma-separated)",
                    value=", ".join(profile.academic_interests or []),
                )
                career_int = st.text_input(
                    "Career Interests (comma-separated)",
                    value=", ".join(profile.career_interests or []),
                )
                soft_skills = st.text_input(
                    "Soft Skills (comma-separated)",
                    value=", ".join(profile.soft_skills or []),
                )
                career_goals = st.text_area("Career Goals", value=profile.career_goals, height=70)
                bio = st.text_area("Short Biography", value=profile.bio, height=80)

                l1, l2, l3 = st.columns(3)
                github_url = l1.text_input("GitHub URL", value=profile.github_url)
                linkedin_url = l2.text_input("LinkedIn URL", value=profile.linkedin_url)
                portfolio_url = l3.text_input("Portfolio / Website URL", value=profile.portfolio_url)

                a1, a2 = st.columns(2)
                availability = a1.text_input("Weekly Availability (for Team Finder)", value=profile.availability)
                collab_type = a2.text_input("Preferred Collaboration Type", value=profile.preferred_collaboration_type)

                if st.form_submit_button("Save Profile Changes", type="primary", use_container_width=True):
                    checks = [
                        validate_required_text(full_name, "Full Name"),
                        validate_required_text(university, "University"),
                        validate_url(github_url, "GitHub URL"),
                        validate_url(linkedin_url, "LinkedIn URL"),
                        validate_url(portfolio_url, "Portfolio URL"),
                    ]
                    errors = [msg for ok, msg in checks if not ok]
                    if errors:
                        for err in errors:
                            st.error(err)
                    else:
                        profile.full_name = full_name.strip()
                        profile.university = university.strip()
                        profile.degree = degree.strip()
                        profile.major = major.strip()
                        profile.semester = int(semester)
                        profile.academic_year = academic_year
                        profile.experience_level = exp_level
                        profile.preferred_location = pref_loc.strip() or "Any"
                        profile.remote_preference = remote_pref
                        profile.preferred_compensation = comp_pref
                        profile.preferred_categories = pref_cats
                        profile.academic_interests = parse_comma_list(acad_int)
                        profile.career_interests = parse_comma_list(career_int)
                        profile.soft_skills = parse_comma_list(soft_skills)
                        profile.career_goals = career_goals.strip()
                        profile.bio = bio.strip()
                        profile.github_url = github_url.strip()
                        profile.linkedin_url = linkedin_url.strip()
                        profile.portfolio_url = portfolio_url.strip()
                        profile.availability = availability.strip()
                        profile.preferred_collaboration_type = collab_type.strip()
                        if profile.user:
                            profile.user.display_name = full_name.strip()
                        session.commit()
                        st.success("Profile updated and saved to database!")
                        st.rerun()

        with col_skills:
            st.subheader("Technical Skills & Proficiency")
            with st.form("add_skill_form", clear_on_submit=True):
                sc1, sc2 = st.columns([1.4, 1])
                new_skill_name = sc1.text_input("Skill Name", placeholder="e.g. Python, Machine Learning, SQL")
                proficiency = sc2.selectbox("Proficiency", options=SKILL_PROFICIENCY_LEVELS, index=1)
                if st.form_submit_button("Add / Update Skill", use_container_width=True):
                    ok, msg = validate_required_text(new_skill_name, "Skill Name", min_length=1)
                    if not ok:
                        st.error(msg)
                    else:
                        cleaned = new_skill_name.strip()
                        skill_row = session.scalar(select(Skill).where(Skill.name.ilike(cleaned)))
                        if not skill_row:
                            skill_row = Skill(name=cleaned, category="Technical")
                            session.add(skill_row)
                            session.flush()
                        existing_ss = session.scalar(
                            select(StudentSkill).where(
                                StudentSkill.student_profile_id == profile.id,
                                StudentSkill.skill_id == skill_row.id,
                            )
                        )
                        if existing_ss:
                            existing_ss.proficiency = proficiency
                        else:
                            session.add(
                                StudentSkill(
                                    student_profile_id=profile.id,
                                    skill_id=skill_row.id,
                                    proficiency=proficiency,
                                )
                            )
                        session.commit()
                        st.success(f"Saved skill: {skill_row.name} ({proficiency})")
                        st.rerun()

            if profile.student_skills:
                chart_rows = [
                    {
                        "Skill": ss.skill.name,
                        "Level": _PROF_POINTS.get(ss.proficiency, 2),
                        "Proficiency": ss.proficiency,
                    }
                    for ss in profile.student_skills
                    if ss.skill
                ]
                df_sk = pd.DataFrame(chart_rows).sort_values("Level", ascending=True)
                fig = px.bar(
                    df_sk,
                    x="Level",
                    y="Skill",
                    color="Proficiency",
                    orientation="h",
                    title="Your Skills Overview",
                    range_x=[0, 4.5],
                )
                fig.update_layout(height=270, margin=dict(l=12, r=12, t=38, b=12), paper_bgcolor="rgba(0,0,0,0)")
                st.plotly_chart(fig, use_container_width=True)

                for ss in profile.student_skills:
                    if not ss.skill:
                        continue
                    r1, r2 = st.columns([3, 1])
                    r1.write(f"**{ss.skill.name}** — {ss.proficiency}")
                    if r2.button("Remove", key=f"rm_skill_{ss.id}", use_container_width=True):
                        session.delete(ss)
                        session.commit()
                        st.rerun()
            else:
                st.info("Add your skills above to unlock accurate compatibility scores.")

            st.divider()
            st.subheader("Suggested Skills to Learn")
            st.caption(
                "Optional learning recommendations based on your preferred opportunity categories (distinct from mandatory employer requirements)."
            )
            suggested = suggest_skills_to_learn(session, profile, skill_names, top_n=6)
            if not suggested:
                st.caption("No additional skill gaps detected for your preferred categories.")
            else:
                for item in suggested:
                    st.caption(
                        f"• **{item['skill']}** — appears as required in {item['required_in']} listing(s) and preferred in {item['preferred_in']} listing(s)"
                    )

        st.divider()
        st.subheader("Showcase Projects (Visible in Team Finder)")
        with st.form("add_profile_project_form", clear_on_submit=True):
            pc1, pc2 = st.columns(2)
            p_title = pc1.text_input("Project Title *")
            p_role = pc2.text_input("Your Role", value="Developer")
            p_desc = st.text_area("Project Summary *", height=65)
            pc3, pc4, pc5 = st.columns(3)
            p_stack = pc3.text_input("Tech Stack (comma-separated)", placeholder="Python, Streamlit, SQL")
            p_repo = pc4.text_input("GitHub Repo URL (Optional)")
            p_live = pc5.text_input("Live / Demo URL (Optional)")
            if st.form_submit_button("Add Project"):
                ok_t, msg_t = validate_required_text(p_title, "Project Title")
                ok_d, msg_d = validate_required_text(p_desc, "Project Summary", min_length=8)
                ok_r, msg_r = validate_url(p_repo, "Repo URL")
                ok_l, msg_l = validate_url(p_live, "Live URL")
                errs = [m for ok, m in [(ok_t, msg_t), (ok_d, msg_d), (ok_r, msg_r), (ok_l, msg_l)] if not ok]
                if errs:
                    for e in errs:
                        st.error(e)
                else:
                    session.add(
                        Project(
                            student_profile_id=profile.id,
                            title=p_title.strip(),
                            description=p_desc.strip(),
                            tech_stack=parse_comma_list(p_stack),
                            role=p_role.strip() or "Contributor",
                            repo_url=p_repo.strip(),
                            project_url=p_live.strip(),
                        )
                    )
                    session.commit()
                    st.success("Project added!")
                    st.rerun()

        for proj in profile.projects:
            with st.container(border=True):
                pc1, pc2 = st.columns([4, 1])
                pc1.markdown(f"**{proj.title}** · _{proj.role}_")
                pc1.write(proj.description)
                if proj.tech_stack:
                    pc1.caption("Tech stack: " + ", ".join(proj.tech_stack))
                if pc2.button("Delete", key=f"del_proj_{proj.id}", use_container_width=True):
                    session.delete(proj)
                    session.commit()
                    st.rerun()


render()
