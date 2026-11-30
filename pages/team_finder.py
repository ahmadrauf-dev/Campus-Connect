"""Page 6: Team Finder, Complementary Matching, Recruitment Board, and Collaboration Requests."""

from __future__ import annotations

import streamlit as st
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from components.navigation import ensure_session_defaults
from database.db import session_scope
from database.models import (
    CollaborationPost,
    CollaborationRequest,
    Skill,
    StudentProfile,
    StudentSkill,
    User,
)
from services.matching_service import find_complementary_teammates
from services.opportunity_service import get_student_profile_and_skills
from utils.dates import format_date
from utils.validators import (
    parse_comma_list,
    parse_deadline_input,
    validate_deadline,
    validate_required_text,
)


def render() -> None:
    with session_scope() as session:
        user_id = ensure_session_defaults(session)
        my_profile, my_skills = get_student_profile_and_skills(session, user_id)

        st.markdown("## Team Finder & Project Collaboration")
        st.caption(
            "Find complementary hackathon & research teammates, browse recruitment posts, and send collaboration requests. "
            "Private student email addresses are hidden by default for privacy."
        )

        all_profiles = list(
            session.scalars(
                select(StudentProfile)
                .options(
                    selectinload(StudentProfile.student_skills).selectinload(StudentSkill.skill),
                    selectinload(StudentProfile.projects),
                    selectinload(StudentProfile.user),
                )
                .order_by(StudentProfile.full_name.asc())
            ).all()
        )
        all_skills = list(session.scalars(select(Skill.name).order_by(Skill.name.asc())).all())

        tab_browse, tab_match, tab_board, tab_requests = st.tabs(
            ["Browse Student Profiles", "Find My Teammate", "Recruitment Board", "Collaboration Requests"]
        )

        # TAB 1: Browse Student Profiles
        with tab_browse:
            fc1, fc2, fc3, fc4, fc5 = st.columns([1.4, 1.2, 1.3, 0.9, 1.2])
            name_q = fc1.text_input("Search by Name", placeholder="e.g. Bilal, Sara", key="tf_name_q")
            skill_f = fc2.multiselect("Filter by Skills", options=all_skills, key="tf_skill_f")
            unis = sorted({p.university for p in all_profiles if p.university})
            uni_f = fc3.selectbox("University", options=["All"] + unis, key="tf_uni_f")
            sem_f = fc4.selectbox("Semester", options=["All"] + list(range(1, 13)), key="tf_sem_f")
            interest_q = fc5.text_input("Interest Keyword", placeholder="e.g. NLP, UI/UX", key="tf_int_q")

            skill_f_lower = {s.lower() for s in skill_f}
            filtered_profiles = []
            for p in all_profiles:
                p_skills = [ss.skill.name for ss in p.student_skills if ss.skill]
                if name_q.strip() and name_q.strip().lower() not in p.full_name.lower():
                    continue
                if skill_f_lower and not ({s.lower() for s in p_skills} & skill_f_lower):
                    continue
                if uni_f != "All" and p.university != uni_f:
                    continue
                if sem_f != "All" and p.semester != int(sem_f):
                    continue
                if interest_q.strip():
                    blob = " ".join((p.academic_interests or []) + (p.career_interests or []) + [p.bio]).lower()
                    if interest_q.strip().lower() not in blob:
                        continue
                filtered_profiles.append((p, p_skills))

            st.caption(f"Showing {len(filtered_profiles)} student profile(s) (demo profiles clearly labeled).")
            if not filtered_profiles:
                st.info("No student profiles match those filters.")
            for p, p_skills in filtered_profiles:
                demo_tag = " [Demo Profile]" if p.is_demo else ""
                with st.container(border=True):
                    c1, c2 = st.columns([2.5, 1])
                    with c1:
                        st.markdown(f"### {p.full_name}{demo_tag}")
                        st.caption(
                            f"{p.university} · {p.degree} ({p.major}) · Semester {p.semester} · Availability: {p.availability}"
                        )
                        st.write(p.bio or "No bio provided.")
                        st.write(f"**Skills:** {', '.join(p_skills) if p_skills else 'Not specified'}")
                        st.write(
                            f"**Interests:** {', '.join((p.academic_interests or []) + (p.career_interests or [])) or 'Not specified'}"
                        )
                        st.caption(f"Collaboration focus: {p.preferred_collaboration_type}")
                    with c2:
                        if p.github_url:
                            st.link_button("GitHub Profile", p.github_url, use_container_width=True)
                        if p.linkedin_url:
                            st.link_button("LinkedIn Profile", p.linkedin_url, use_container_width=True)

                    if p.projects:
                        with st.expander(f"Project Portfolio ({len(p.projects)})", expanded=False):
                            for proj in p.projects:
                                st.markdown(f"**{proj.title}** — _{proj.role}_")
                                st.caption(proj.description)
                                if proj.tech_stack:
                                    st.caption("Stack: " + ", ".join(proj.tech_stack))

                    if p.user_id != user_id:
                        with st.expander(f"Express Interest in Collaborating with {p.full_name}", expanded=False):
                            with st.form(f"invite_form_{p.id}", clear_on_submit=True):
                                role_in = st.text_input(
                                    "Proposed Role / Project",
                                    placeholder="e.g. Frontend Lead for AI Hackathon",
                                    key=f"inv_role_{p.id}",
                                )
                                msg_in = st.text_area(
                                    "Introductory Message *",
                                    placeholder="Share your project idea, timeline, and what you're building...",
                                    key=f"inv_msg_{p.id}",
                                )
                                if st.form_submit_button("Send Collaboration Request", type="primary"):
                                    ok, err = validate_required_text(msg_in, "Message", min_length=6)
                                    if not ok:
                                        st.error(err)
                                    else:
                                        session.add(
                                            CollaborationRequest(
                                                sender_user_id=user_id,
                                                recipient_user_id=p.user_id,
                                                request_type="Teammate Invite",
                                                proposed_role=role_in.strip(),
                                                message=msg_in.strip(),
                                                status="Pending",
                                            )
                                        )
                                        session.commit()
                                        st.success(f"Collaboration request sent to {p.full_name}!")

        # TAB 2: Find My Teammate (Complementary Skill Matcher)
        with tab_match:
            st.subheader("Find My Teammate — Complementary Skill Matcher")
            st.caption(
                "Specify the roles or skills your project needs (e.g., React, UI/UX Design, Figma, Python). "
                "CampusConnect ranks students whose skills fill your gaps."
            )
            desired = st.multiselect(
                "Skills Needed for Your Team",
                options=sorted(set(all_skills + ["Python", "React", "UI/UX Design", "Figma", "FastAPI", "SQL", "Machine Learning"])),
                default=["React", "UI/UX Design", "Figma"],
                key="tf_desired_skills",
            )
            custom_desired = st.text_input(
                "Or add extra needed skills (comma-separated)",
                placeholder="e.g. Flutter, Docker",
                key="tf_custom_desired",
            )
            needed_list = list(dict.fromkeys(desired + parse_comma_list(custom_desired)))

            if my_profile is None:
                st.warning("Complete your profile first to run complementary teammate matching.")
            else:
                candidates = [
                    (p, [ss.skill.name for ss in p.student_skills if ss.skill])
                    for p in all_profiles
                ]
                ranked = find_complementary_teammates(my_profile, my_skills, needed_list, candidates)
                if not ranked:
                    st.info("No other student profiles available yet.")
                for item in ranked:
                    cand = item["profile"]
                    with st.container(border=True):
                        mc1, mc2 = st.columns([3, 1])
                        mc1.markdown(f"**{cand.full_name}** · {cand.university} · Semester {cand.semester}")
                        mc1.caption(item["reason"])
                        mc1.write(
                            f"**Covers Requested Skills:** {', '.join(item['covered_desired']) or 'None'} | "
                            f"**Complementary Skills:** {', '.join(item['complementary_skills']) or 'None'}"
                        )
                        mc2.metric("Team Fit", f"{item['fit_score']}%")
                        with st.form(f"quick_req_match_{cand.id}", clear_on_submit=True):
                            qmsg = st.text_input(
                                "Quick message",
                                value=f"Hi {cand.full_name.split()[0]}, looking for {', '.join(needed_list[:3])} on a project—interested in teaming up?",
                                key=f"qm_{cand.id}",
                            )
                            if st.form_submit_button("Send Teammate Request", use_container_width=True):
                                session.add(
                                    CollaborationRequest(
                                        sender_user_id=user_id,
                                        recipient_user_id=cand.user_id,
                                        request_type="Teammate Invite",
                                        proposed_role=", ".join(needed_list[:3]),
                                        message=qmsg.strip(),
                                        status="Pending",
                                    )
                                )
                                session.commit()
                                st.success(f"Request sent to {cand.full_name}!")

        # TAB 3: Recruitment Board
        with tab_board:
            st.subheader("Project & Hackathon Recruitment Board")
            with st.expander("+ Publish a New Recruitment Post", expanded=False):
                with st.form("create_collab_post_form", clear_on_submit=True):
                    pc1, pc2 = st.columns(2)
                    p_name = pc1.text_input("Project Name *")
                    p_members = pc2.number_input("Team Members Needed *", min_value=1, max_value=10, value=2)
                    p_desc = st.text_area("Project Description *", height=80)
                    pc3, pc4, pc5 = st.columns(3)
                    p_skills = pc3.text_input("Required Skills (comma-separated) *", placeholder="Python, React, Figma")
                    p_commit = pc4.text_input("Commitment Level", value="Part-time (8-12 hrs/week)")
                    p_deadline = pc5.date_input("Application / Team Formation Deadline", value=None)
                    p_contact = st.text_input("Contact Method", value="CampusConnect In-App Request")

                    if st.form_submit_button("Publish Recruitment Post", type="primary"):
                        ok_n, msg_n = validate_required_text(p_name, "Project Name")
                        ok_d, msg_d = validate_required_text(p_desc, "Project Description", min_length=10)
                        ok_dl, msg_dl = validate_deadline(p_deadline, allow_past=False, required=False)
                        req_sk = parse_comma_list(p_skills)
                        errs = [m for ok, m in [(ok_n, msg_n), (ok_d, msg_d), (ok_dl, msg_dl)] if not ok]
                        if not req_sk:
                            errs.append("Please list at least one required skill.")
                        if errs:
                            for e in errs:
                                st.error(e)
                        else:
                            session.add(
                                CollaborationPost(
                                    author_user_id=user_id,
                                    project_name=p_name.strip(),
                                    description=p_desc.strip(),
                                    required_skills=req_sk,
                                    members_needed=int(p_members),
                                    commitment_level=p_commit.strip() or "Flexible",
                                    deadline=parse_deadline_input(p_deadline),
                                    contact_method=p_contact.strip() or "CampusConnect In-App Request",
                                    status="Open",
                                    is_demo=False,
                                )
                            )
                            session.commit()
                            st.success("Recruitment post published!")
                            st.rerun()

            posts = list(
                session.scalars(
                    select(CollaborationPost).order_by(CollaborationPost.created_at.desc())
                ).all()
            )
            users_map = {u.id: u for u in session.scalars(select(User)).all()}

            for post in posts:
                author = users_map.get(post.author_user_id)
                author_name = author.display_name if author else "Student"
                with st.container(border=True):
                    rc1, rc2 = st.columns([3, 1])
                    rc1.markdown(f"### {post.project_name}")
                    rc1.caption(
                        f"Posted by {author_name} · Needed: {post.members_needed} member(s) · "
                        f"Commitment: {post.commitment_level} · Deadline: {format_date(post.deadline)}"
                    )
                    rc2.markdown(f"**Status:** {post.status}")
                    st.write(post.description)
                    st.write("**Required Skills:** " + (", ".join(post.required_skills) or "Not specified"))
                    st.caption(f"Contact method: {post.contact_method}")

                    if post.author_user_id != user_id and post.status == "Open":
                        with st.form(f"apply_post_{post.id}", clear_on_submit=True):
                            ac1, ac2 = st.columns([1.2, 2.3])
                            role_app = ac1.text_input("Role You're Applying For", placeholder="e.g. UI/UX Designer", key=f"pa_r_{post.id}")
                            msg_app = ac2.text_input("Why you'd be a great fit *", placeholder="Share relevant skills or links...", key=f"pa_m_{post.id}")
                            if st.form_submit_button("Express Interest / Apply to Team"):
                                ok, err = validate_required_text(msg_app, "Message", min_length=5)
                                if not ok:
                                    st.error(err)
                                else:
                                    session.add(
                                        CollaborationRequest(
                                            sender_user_id=user_id,
                                            recipient_user_id=post.author_user_id,
                                            collaboration_post_id=post.id,
                                            request_type="Recruitment Application",
                                            proposed_role=role_app.strip(),
                                            message=msg_app.strip(),
                                            status="Pending",
                                        )
                                    )
                                    session.commit()
                                    st.success("Application sent to project lead!")

        # TAB 4: Collaboration Requests Inbox & Outbox
        with tab_requests:
            users_map = {u.id: u for u in session.scalars(select(User)).all()}
            incoming = list(
                session.scalars(
                    select(CollaborationRequest)
                    .where(CollaborationRequest.recipient_user_id == user_id)
                    .order_by(CollaborationRequest.created_at.desc())
                ).all()
            )
            outgoing = list(
                session.scalars(
                    select(CollaborationRequest)
                    .where(CollaborationRequest.sender_user_id == user_id)
                    .order_by(CollaborationRequest.created_at.desc())
                ).all()
            )

            ic, oc = st.columns(2)
            with ic:
                st.subheader(f"Incoming Requests ({len(incoming)})")
                if not incoming:
                    st.info("No incoming collaboration requests yet.")
                for req in incoming:
                    sender = users_map.get(req.sender_user_id)
                    with st.container(border=True):
                        st.markdown(f"**From {sender.display_name if sender else 'Student'}** · [{req.status}]")
                        st.caption(f"Type: {req.request_type} · Role: {req.proposed_role or 'General Teammate'}")
                        st.write(req.message)
                        if req.status == "Pending":
                            b1, b2 = st.columns(2)
                            if b1.button("Accept", key=f"req_acc_{req.id}", use_container_width=True, type="primary"):
                                req.status = "Accepted"
                                session.commit()
                                st.rerun()
                            if b2.button("Decline", key=f"req_dec_{req.id}", use_container_width=True):
                                req.status = "Declined"
                                session.commit()
                                st.rerun()

            with oc:
                st.subheader(f"Sent Requests ({len(outgoing)})")
                if not outgoing:
                    st.info("You haven't sent any collaboration requests yet.")
                for req in outgoing:
                    recip = users_map.get(req.recipient_user_id)
                    with st.container(border=True):
                        st.markdown(f"**To {recip.display_name if recip else 'Student'}** · [{req.status}]")
                        st.caption(f"Type: {req.request_type} · Role: {req.proposed_role or 'General Teammate'} · {format_date(req.created_at)}")
                        st.write(req.message)


render()
