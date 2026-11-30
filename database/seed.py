"""Idempotent demo data seeder for CampusConnect."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from config import DATA_DIR
from database.db import init_db, session_scope
from database.models import (
    Application,
    CollaborationPost,
    CollaborationRequest,
    Event,
    EventBookmark,
    Experience,
    Opportunity,
    OpportunitySubmission,
    Project,
    Report,
    SavedOpportunity,
    Skill,
    StudentProfile,
    StudentSkill,
    User,
    VerificationRecord,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _get_or_create_skill(session: Session, name: str, category: str = "Technical") -> Skill:
    normalized = name.strip()
    existing = session.scalar(select(Skill).where(Skill.name == normalized))
    if existing:
        return existing
    skill = Skill(name=normalized, category=category)
    session.add(skill)
    session.flush()
    return skill


def _load_json(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def seed_demo_data(database_url: str | None = None, force: bool = False) -> bool:
    """Seed clearly labeled demo data if database is empty. Returns True if seeded."""
    init_db(database_url)
    with session_scope(database_url) as session:
        existing_users = session.scalar(select(User.id).limit(1))
        existing_opps = session.scalar(select(Opportunity.id).limit(1))
        if not force and (existing_users is not None or existing_opps is not None):
            return False

        now = _utc_now()
        today = date.today()

        # 1. Seed admin user
        admin_user = User(
            username="admin_demo",
            email="admin.demo@campusconnect.local",
            display_name="Platform Moderator (Demo)",
            role="admin",
            is_demo=True,
        )
        session.add(admin_user)
        session.flush()

        # 2. Seed demo students
        students_data = _load_json(DATA_DIR / "demo_students.json")
        users_by_username: dict[str, User] = {"admin_demo": admin_user}
        profiles_by_username: dict[str, StudentProfile] = {}

        for item in students_data:
            user = User(
                username=item["username"],
                email=item["email"],
                display_name=item["display_name"],
                role="student",
                is_demo=True,
            )
            session.add(user)
            session.flush()
            users_by_username[item["username"]] = user

            profile = StudentProfile(
                user_id=user.id,
                full_name=item["full_name"],
                university=item["university"],
                degree=item["degree"],
                major=item["major"],
                semester=item["semester"],
                academic_year=item["academic_year"],
                experience_level=item["experience_level"],
                preferred_location=item["preferred_location"],
                remote_preference=item["remote_preference"],
                preferred_compensation=item["preferred_compensation"],
                preferred_categories=item["preferred_categories"],
                academic_interests=item["academic_interests"],
                career_interests=item["career_interests"],
                career_goals=item["career_goals"],
                soft_skills=item["soft_skills"],
                bio=item["bio"],
                github_url=item["github_url"],
                linkedin_url=item["linkedin_url"],
                portfolio_url=item["portfolio_url"],
                availability=item["availability"],
                preferred_collaboration_type=item["preferred_collaboration_type"],
                is_demo=True,
            )
            session.add(profile)
            session.flush()
            profiles_by_username[item["username"]] = profile

            for skill_entry in item.get("skills", []):
                skill = _get_or_create_skill(
                    session, skill_entry["name"], skill_entry.get("category", "Technical")
                )
                session.add(
                    StudentSkill(
                        student_profile_id=profile.id,
                        skill_id=skill.id,
                        proficiency=skill_entry.get("proficiency", "Intermediate"),
                    )
                )

            for proj in item.get("projects", []):
                session.add(
                    Project(
                        student_profile_id=profile.id,
                        title=proj["title"],
                        description=proj["description"],
                        tech_stack=proj.get("tech_stack", []),
                        role=proj.get("role", "Contributor"),
                        project_url=proj.get("project_url", ""),
                        repo_url=proj.get("repo_url", ""),
                    )
                )

        # 3. Seed demo opportunities
        opps_data = _load_json(DATA_DIR / "demo_opportunities.json")
        seeded_opps: list[Opportunity] = []
        for idx, item in enumerate(opps_data):
            offset = item.get("deadline_offset_days")
            deadline_dt = (now + timedelta(days=int(offset))).replace(hour=23, minute=59, second=0, microsecond=0) if offset is not None else None
            ver_status = item.get("verification_status", "Unverified")
            is_active = ver_status != "Expired"

            opp = Opportunity(
                title=item["title"],
                organization=item["organization"],
                category=item["category"],
                field_of_study=item.get("field_of_study", []),
                description=item["description"],
                responsibilities=item.get("responsibilities", "Not specified"),
                eligibility_summary=item.get("eligibility_summary", "Not specified"),
                required_qualifications=item.get("required_qualifications", "Not specified"),
                required_academic_years=item.get("required_academic_years", ["All Academic Years"]),
                min_semester=item.get("min_semester"),
                required_skills=item.get("required_skills", []),
                preferred_skills=item.get("preferred_skills", []),
                benefits=item.get("benefits", "Not specified"),
                compensation_type=item.get("compensation_type", "Unknown"),
                compensation_details=item.get("compensation_details", "Not specified"),
                location=item.get("location", "Not specified"),
                work_mode=item.get("work_mode", "Remote"),
                experience_level=item.get("experience_level", "All Levels"),
                scope=item.get("scope", "National"),
                participation_type=item.get("participation_type", "Individual"),
                deadline=deadline_dt,
                is_rolling=bool(item.get("is_rolling", False)),
                original_source=item.get("original_source", "Demo Dataset"),
                source_url=item.get("source_url", ""),
                official_url=item.get("official_url", ""),
                application_url=item.get("application_url", ""),
                verification_status=ver_status,
                is_demo=True,
                is_active=is_active,
                created_by_user_id=admin_user.id,
                date_posted=now - timedelta(days=max(1, 18 - idx)),
                last_updated=now - timedelta(days=max(0, 10 - (idx % 10))),
            )
            session.add(opp)
            session.flush()
            seeded_opps.append(opp)

            # Register skills in master skills catalog
            for sk in opp.required_skills + opp.preferred_skills:
                _get_or_create_skill(session, sk)

            if ver_status == "Verified":
                session.add(
                    VerificationRecord(
                        opportunity_id=opp.id,
                        status="Verified",
                        official_source_checked=True,
                        organization_verified=True,
                        deadline_checked=True,
                        evidence_notes=item.get("verification_note", "Demo seed verification record."),
                        reviewer_name="Platform Moderator (Demo)",
                        verified_at=now - timedelta(days=1),
                    )
                )

        # 4. Seed demo events
        demo_events = [
            Event(
                title="Applied AI & RAG Systems Clinic (Demo)",
                organizer="NUST AI & Robotics Society (Demo)",
                category="AI/ML Event",
                description="Demo event: Practical walkthrough on evaluation-driven RAG, prompt engineering, and deterministic fallbacks.",
                event_datetime=now + timedelta(days=2, hours=4),
                end_datetime=now + timedelta(days=2, hours=6),
                mode="Online",
                location="Zoom Webinar (Demo Link)",
                registration_deadline=now + timedelta(days=1, hours=20),
                registration_link="https://example.org/demo/events/ai-rag-clinic",
                status="Registration Closing Soon",
                is_demo=True,
            ),
            Event(
                title="Pakistan Campus Career & Internship Fair (Demo)",
                organizer="Inter-University Placement Consortium (Demo)",
                category="Career Fair",
                description="Demo event: Meet engineering leads, polish your resume, and learn about summer internship cohorts.",
                event_datetime=now + timedelta(days=7, hours=2),
                end_datetime=now + timedelta(days=7, hours=8),
                mode="Hybrid",
                location="Jinnah Convention Center, Islamabad & Virtual Booths",
                registration_deadline=now + timedelta(days=5),
                registration_link="https://example.org/demo/events/career-fair",
                status="Upcoming",
                is_demo=True,
            ),
            Event(
                title="Open Source First Pull Request Workshop (Demo)",
                organizer="PyPakistan Contributors (Demo)",
                category="Workshop",
                description="Demo event: Hands-on session covering Git branching, writing pytest suites, and contributing to open-source Python tools.",
                event_datetime=now + timedelta(days=4, hours=3),
                end_datetime=now + timedelta(days=4, hours=5),
                mode="Online",
                location="Google Meet (Demo)",
                registration_deadline=now + timedelta(days=3, hours=12),
                registration_link="https://example.org/demo/events/first-pr-workshop",
                status="Upcoming",
                is_demo=True,
            ),
            Event(
                title="FAST Computing Society Speed Coding Night (Demo)",
                organizer="FAST Computing Society (Demo)",
                category="Competition",
                description="Demo event: 2-hour algorithmic problem-solving warm-up ahead of national ICPC qualifiers.",
                event_datetime=now + timedelta(days=9, hours=5),
                end_datetime=now + timedelta(days=9, hours=7),
                mode="Physical",
                location="FAST-NUCES Auditorium, Lahore",
                registration_deadline=now + timedelta(days=7),
                registration_link="https://example.org/demo/events/speed-coding",
                status="Upcoming",
                is_demo=True,
            ),
            Event(
                title="Undergraduate Research Paper Writing Seminar (Demo)",
                organizer="LUMS Student Research Council (Demo)",
                category="Technical Webinar",
                description="Demo event: Structuring abstracts, reproducibility checklists, and choosing student workshops.",
                event_datetime=now + timedelta(days=13, hours=1),
                end_datetime=now + timedelta(days=13, hours=2),
                mode="Online",
                location="Microsoft Teams (Demo)",
                registration_deadline=now + timedelta(days=11),
                registration_link="https://example.org/demo/events/research-writing",
                status="Upcoming",
                is_demo=True,
            ),
            Event(
                title="Campus Entrepreneurship & Civic Tech Meetup (Demo)",
                organizer="GIKI Innovation Society (Demo)",
                category="University Society Event",
                description="Demo event: Student founders share lessons from building campus tools and finding technical co-founders.",
                event_datetime=now + timedelta(days=16, hours=4),
                end_datetime=now + timedelta(days=16, hours=6),
                mode="Physical",
                location="GIKI Incubation Hall, Topi",
                registration_deadline=now + timedelta(days=14),
                registration_link="https://example.org/demo/events/civic-meetup",
                status="Upcoming",
                is_demo=True,
            ),
        ]
        session.add_all(demo_events)
        session.flush()

        # 5. Seed initial user interactions for Ayesha (primary demo student)
        ayesha = users_by_username["ayesha_khan_demo"]
        bilal = users_by_username["bilal_ahmed_demo"]
        sara = users_by_username["sara_malik_demo"]
        hamza = users_by_username["hamza_tariq_demo"]

        if len(seeded_opps) >= 7:
            session.add_all(
                [
                    SavedOpportunity(
                        user_id=ayesha.id,
                        opportunity_id=seeded_opps[0].id,
                        category_tag="Hackathons",
                        notes="Forming a 3-person team with Bilal and Sara for the AI track.",
                    ),
                    SavedOpportunity(
                        user_id=ayesha.id,
                        opportunity_id=seeded_opps[3].id,
                        category_tag="Open Source",
                        notes="Check Python mentoring organizations and starter issues.",
                    ),
                    SavedOpportunity(
                        user_id=ayesha.id,
                        opportunity_id=seeded_opps[4].id,
                        category_tag="Scholarships",
                        notes="Request recommendation letters two weeks before deadline.",
                    ),
                ]
            )

            session.add_all(
                [
                    Application(
                        user_id=ayesha.id,
                        opportunity_id=seeded_opps[1].id,
                        title=seeded_opps[1].title,
                        organization=seeded_opps[1].organization,
                        opportunity_url=seeded_opps[1].application_url,
                        status="Applied",
                        applied_date=today - timedelta(days=3),
                        follow_up_date=today + timedelta(days=2),
                        next_action="Send follow-up email with updated NLP GitHub repo",
                        notes="Submitted tailored resume highlighting Urdu FAQ project.",
                    ),
                    Application(
                        user_id=ayesha.id,
                        opportunity_id=seeded_opps[6].id,
                        title=seeded_opps[6].title,
                        organization=seeded_opps[6].organization,
                        opportunity_url=seeded_opps[6].application_url,
                        status="Interview",
                        applied_date=today - timedelta(days=9),
                        interview_date=today + timedelta(days=3),
                        follow_up_date=today + timedelta(days=4),
                        next_action="Review vision transformer fundamentals and PyTorch DataLoader",
                        notes="Shortlisted for faculty technical interview.",
                    ),
                    Application(
                        user_id=ayesha.id,
                        opportunity_id=seeded_opps[2].id,
                        title=seeded_opps[2].title,
                        organization=seeded_opps[2].organization,
                        opportunity_url=seeded_opps[2].application_url,
                        status="Preparing",
                        follow_up_date=today + timedelta(days=5),
                        next_action="Add pytest suite to portfolio repo before applying",
                        notes="Need to brush up on REST API pagination.",
                    ),
                ]
            )

        # Bookmarked events for Ayesha
        session.add_all(
            [
                EventBookmark(
                    user_id=ayesha.id,
                    event_id=demo_events[0].id,
                    attendance_status="Registered",
                    added_to_schedule=True,
                    notes="Prepare questions about evaluation datasets.",
                ),
                EventBookmark(
                    user_id=ayesha.id,
                    event_id=demo_events[2].id,
                    attendance_status="Planning to Attend",
                    added_to_schedule=True,
                    notes="Useful before GSoC proposal period.",
                ),
            ]
        )

        # 6. Seed collaboration posts & requests
        post_ai = CollaborationPost(
            author_user_id=ayesha.id,
            project_name="CampusAid AI — Smart Scholarship & Deadline Copilot (Demo)",
            description="Building an AI + deterministic eligibility matcher for the Pakistan Inter-University AI Hackathon. Looking for a frontend engineer and UI/UX designer.",
            required_skills=["React", "UI/UX Design", "Figma", "REST APIs"],
            members_needed=2,
            commitment_level="Hackathon Sprint (15-20 hrs total)",
            deadline=now + timedelta(days=3),
            contact_method="CampusConnect In-App Request",
            status="Open",
            is_demo=True,
        )
        post_civic = CollaborationPost(
            author_user_id=hamza.id,
            project_name="OpenTransit PK — Bus Route & Delay Tracker (Demo)",
            description="Open-source transit analytics dashboard combining GTFS schedules with student commuter feedback.",
            required_skills=["Python", "SQL", "JavaScript", "Data Visualization"],
            members_needed=2,
            commitment_level="Part-time (6-8 hrs/week)",
            deadline=now + timedelta(days=14),
            contact_method="CampusConnect In-App Request",
            status="Open",
            is_demo=True,
        )
        post_design = CollaborationPost(
            author_user_id=sara.id,
            project_name="StudyCircle Accessibility Toolkit (Demo)",
            description="Designing a distraction-free study planner for neurodivergent university students. Need a Python/FastAPI or React developer.",
            required_skills=["Python", "FastAPI", "React", "HTML/CSS"],
            members_needed=1,
            commitment_level="Weekend Project (5-8 hrs/week)",
            deadline=now + timedelta(days=10),
            contact_method="CampusConnect In-App Request",
            status="Open",
            is_demo=True,
        )
        session.add_all([post_ai, post_civic, post_design])
        session.flush()

        session.add(
            CollaborationRequest(
                sender_user_id=bilal.id,
                recipient_user_id=ayesha.id,
                collaboration_post_id=post_ai.id,
                request_type="Recruitment Application",
                proposed_role="Frontend & API Integration Engineer",
                message="Hi Ayesha! I build React + FastAPI apps and would love to join your hackathon team.",
                status="Pending",
            )
        )

        # 7. Seed portfolio experiences for Ayesha
        session.add_all(
            [
                Experience(
                    user_id=ayesha.id,
                    section="Project",
                    title="Urdu-English Campus FAQ Retriever (Demo)",
                    organization="NUST AI & Robotics Society (Demo)",
                    description="Built an information retrieval assistant indexing 400+ campus handbook entries with Streamlit UI.",
                    start_date=today - timedelta(days=120),
                    end_date=today - timedelta(days=45),
                    is_current=False,
                    skills_demonstrated=["Python", "Streamlit", "Machine Learning", "SQL"],
                    relevant_url="https://github.com/demo-ayesha-khan/campus-faq",
                    certificate_url="",
                    is_demo=True,
                ),
                Experience(
                    user_id=ayesha.id,
                    section="Leadership",
                    title="Technical Workshop Coordinator (Demo)",
                    organization="NUST Women in Computing (Demo)",
                    description="Organized 3 beginner Python and Git sessions for 90+ freshman students.",
                    start_date=today - timedelta(days=200),
                    end_date=None,
                    is_current=True,
                    skills_demonstrated=["Leadership", "Communication", "Python", "Git"],
                    relevant_url="https://example.org/demo/nwic",
                    certificate_url="",
                    is_demo=True,
                ),
                Experience(
                    user_id=ayesha.id,
                    section="Certification",
                    title="Machine Learning Foundations (Demo Sample)",
                    organization="Online MOOC Provider (Demo)",
                    description="Completed supervised learning, evaluation metrics, and scikit-learn lab assignments.",
                    start_date=today - timedelta(days=160),
                    end_date=today - timedelta(days=130),
                    is_current=False,
                    skills_demonstrated=["Python", "Machine Learning", "Pandas"],
                    relevant_url="https://example.org/demo/ml-cert",
                    certificate_url="https://example.org/demo/ml-cert/verify",
                    is_demo=True,
                ),
            ]
        )

        # 8. Seed one pending submission and one safety report for Admin Moderation testing
        session.add(
            OpportunitySubmission(
                submitted_by_user_id=bilal.id,
                title="Lahore Open Civic Data Sprint (Demo Submission)",
                organization="CivicCode Lahore (Demo)",
                category="Hackathon",
                description="Demo pending submission: 24-hour civic data sprint focused on urban air quality and water dashboards.",
                eligibility_summary="Open to undergraduate students in Lahore and remote participants.",
                required_skills=["Python", "Data Visualization", "JavaScript"],
                location="Lahore, Pakistan",
                work_mode="Hybrid",
                compensation_type="Prize / Award",
                compensation_details="PKR 100,000 community prize pool (Demo)",
                deadline=now + timedelta(days=20),
                official_url="https://example.org/demo/civic-data-sprint",
                application_url="https://example.org/demo/civic-data-sprint/apply",
                source_url="https://example.org/demo/civic-data-sprint",
                contact_details="organizer@example.org",
                organizer_info="CivicCode Lahore Student Chapter",
                status="Pending review",
            )
        )

        # Report on the intentionally flagged suspicious demo opportunity
        suspicious_opp = next(
            (o for o in seeded_opps if "Suspicious Example" in o.title),
            None,
        )
        if suspicious_opp:
            session.add(
                Report(
                    opportunity_id=suspicious_opp.id,
                    reported_by_user_id=sara.id,
                    reason="Upfront fee / payment demanded",
                    details="Demo report: Listing requests a PKR 3,500 onboarding fee and uses a shortened link with no official domain.",
                    status="Open",
                )
            )

        return True
