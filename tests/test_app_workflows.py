"""End-to-end acceptance workflow tests covering all 7 CampusConnect user journeys."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select

from database.db import session_scope
from database.models import (
    Application,
    CollaborationPost,
    CollaborationRequest,
    Opportunity,
    Report,
    SavedOpportunity,
    StudentProfile,
    User,
)
from database.seed import seed_demo_data
from services.ai_service import (
    compare_resume_to_opportunity,
    explain_opportunity_match,
    parse_natural_language_search,
    summarize_opportunity,
)
from services.deadline_service import build_user_notifications, set_notification_state
from services.matching_service import find_complementary_teammates, score_opportunity_match
from services.opportunity_service import (
    add_application,
    approve_submission,
    compute_platform_analytics,
    get_application_metrics,
    get_saved_opportunity_ids,
    get_student_profile_and_skills,
    list_opportunities,
    save_opportunity,
    submit_opportunity_for_review,
)
from services.safety_service import assess_opportunity_trust, submit_report
from utils.dates import now_utc
from utils.formatters import build_portfolio_pdf


def test_workflow_1_discover_search_and_save(tmp_path: Path):
    """WORKFLOW 1: Browse, search AI/ML internships, apply filters, open, save, confirm persisted."""
    db_url = f"sqlite:///{tmp_path / 'wf1.db'}"
    seed_demo_data(db_url)

    with session_scope(db_url) as session:
        user = session.scalar(select(User).where(User.username == "bilal_ahmed_demo"))
        assert user is not None

        results = list_opportunities(
            session,
            search_query="Machine Learning",
            categories=["Internship"],
            work_modes=["Hybrid"],
        )
        assert len(results) >= 1
        target = results[0]

        _, created = save_opportunity(session, user.id, target.id, category_tag="AI Internships")
        assert created is True
        assert target.id in get_saved_opportunity_ids(session, user.id)


def test_workflow_2_matching_and_eligibility_separation(tmp_path: Path):
    """WORKFLOW 2: Matching explains skills & gaps, never overrides mandatory eligibility."""
    db_url = f"sqlite:///{tmp_path / 'wf2.db'}"
    seed_demo_data(db_url)

    with session_scope(db_url) as session:
        ayesha = session.scalar(select(User).where(User.username == "ayesha_khan_demo"))
        zainab = session.scalar(select(User).where(User.username == "zainab_raza_demo"))
        assert ayesha is not None and zainab is not None

        ml_intern = session.scalar(
            select(Opportunity).where(Opportunity.title.ilike("%Machine Learning%")).limit(1)
        )
        assert ml_intern is not None

        prof_a, skills_a = get_student_profile_and_skills(session, ayesha.id)
        match_a = score_opportunity_match(prof_a, skills_a, ml_intern)
        assert match_a.eligibility_status == "Eligible"
        assert match_a.score >= 70
        assert "Python" in match_a.matching_skills

        # Freshman student with min_semester=5 opp must be Ineligible with capped score
        prof_z, _ = get_student_profile_and_skills(session, zainab.id)
        match_z = score_opportunity_match(prof_z, ["Python", "Machine Learning", "SQL", "Pandas"], ml_intern)
        assert match_z.eligibility_status == "Ineligible"
        assert match_z.score <= 35


def test_workflow_3_application_tracking_and_notifications(tmp_path: Path):
    """WORKFLOW 3: Add application, move to Applied with note & follow-up, confirm metrics & notifications."""
    db_url = f"sqlite:///{tmp_path / 'wf3.db'}"
    seed_demo_data(db_url)

    with session_scope(db_url) as session:
        user = session.scalar(select(User).where(User.username == "sara_malik_demo"))
        opp = session.scalar(select(Opportunity).where(Opportunity.is_active.is_(True)).limit(1))
        assert user is not None and opp is not None

        app, created = add_application(
            session,
            user.id,
            opportunity_id=opp.id,
            title=opp.title,
            organization=opp.organization,
            status="Interested",
        )
        assert created is True

        app.status = "Applied"
        app.applied_date = date.today()
        app.follow_up_date = date.today() + timedelta(days=2)
        app.notes = "Submitted design portfolio link."
        session.flush()

        metrics = get_application_metrics(session, user.id)
        assert metrics["total"] == 1
        assert metrics["active"] == 1

        notifs = build_user_notifications(session, user.id)
        assert any(n.category == "Application" for n in notifs)
        first_key = notifs[0].notif_key
        set_notification_state(session, user.id, first_key, is_read=True)


def test_workflow_4_team_finder_and_collaboration_request(tmp_path: Path):
    """WORKFLOW 4: Filter students by skill, find collaborator, persist collaboration request."""
    db_url = f"sqlite:///{tmp_path / 'wf4.db'}"
    seed_demo_data(db_url)

    with session_scope(db_url) as session:
        ayesha_prof = session.scalar(select(StudentProfile).where(StudentProfile.full_name == "Ayesha Khan"))
        assert ayesha_prof is not None
        all_profs = session.scalars(select(StudentProfile)).all()
        candidates = [
            (p, [ss.skill.name for ss in p.student_skills if ss.skill])
            for p in all_profs
        ]
        ranked = find_complementary_teammates(
            ayesha_prof,
            ["Python", "Machine Learning"],
            ["Figma", "UI/UX Design"],
            candidates,
        )
        assert ranked[0]["profile"].full_name == "Sara Malik"

        req = CollaborationRequest(
            sender_user_id=ayesha_prof.user_id,
            recipient_user_id=ranked[0]["profile"].user_id,
            request_type="Teammate Invite",
            proposed_role="UI/UX Lead",
            message="Would love to collaborate on the AI hackathon!",
        )
        session.add(req)
        session.flush()
        saved_req = session.get(CollaborationRequest, req.id)
        assert saved_req is not None and saved_req.status == "Pending"


def test_workflow_5_and_6_submission_moderation_and_safety(tmp_path: Path):
    """WORKFLOW 5 & 6: Submit opportunity -> Pending review -> Admin approve -> Report suspicious listing."""
    db_url = f"sqlite:///{tmp_path / 'wf56.db'}"
    seed_demo_data(db_url)

    with session_scope(db_url) as session:
        user = session.scalar(select(User).where(User.username == "bilal_ahmed_demo"))
        assert user is not None

        sub = submit_opportunity_for_review(
            session,
            user.id,
            {
                "title": "National Student FinTech Buildathon",
                "organization": "FinTech Youth PK",
                "category": "Hackathon",
                "description": "48-hour student buildathon on inclusive digital payments.",
                "required_skills": ["Python", "React"],
                "location": "Islamabad",
                "work_mode": "Hybrid",
                "deadline": now_utc() + timedelta(days=18),
                "official_url": "https://example.org/fintech",
                "application_url": "https://example.org/fintech/apply",
                "source_url": "https://example.org/fintech",
            },
        )
        assert sub.status == "Pending review"

        opp = approve_submission(
            session,
            sub.id,
            reviewer_name="Admin Demo",
            mark_verified=True,
            official_source_checked=True,
            organization_verified=True,
            deadline_checked=True,
            evidence_notes="Verified official website.",
        )
        assert opp.verification_status == "Verified"

        submit_report(
            session,
            opportunity_id=opp.id,
            user_id=user.id,
            reason="Misleading or inaccurate information",
            details="Application link requires review.",
        )
        trust = assess_opportunity_trust(session, opp)
        assert trust.label == "Caution / Flagged"
        analytics = compute_platform_analytics(session)
        assert analytics["open_reports"] >= 1


def test_deterministic_fallbacks_without_ai_key_and_pdf_export(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """WORKFLOW 7 check: Full AI fallback without GEMINI_API_KEY + PDF portfolio export."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    db_url = f"sqlite:///{tmp_path / 'wf7.db'}"
    seed_demo_data(db_url)

    with session_scope(db_url) as session:
        ayesha = session.scalar(select(User).where(User.username == "ayesha_khan_demo"))
        opp = session.scalar(select(Opportunity).limit(1))
        assert ayesha is not None and opp is not None

        prof, skills = get_student_profile_and_skills(session, ayesha.id)
        match = score_opportunity_match(prof, skills, opp)

        exp = explain_opportunity_match(prof, opp, match, use_ai=True)
        assert exp.used_ai is False
        assert "Compatibility Score" in exp.content

        summary = summarize_opportunity(opp, use_ai=True)
        assert summary.used_ai is False

        filters, used_ai, _ = parse_natural_language_search("remote paid AI internship", use_ai=True)
        assert used_ai is False
        assert "Internship" in filters["categories"]

        comp = compare_resume_to_opportunity("Experienced in Python, SQL, and Git.", opp, use_ai=True)
        assert comp["used_ai"] is False
        assert "disclaimer" in comp

        pdf_bytes = build_portfolio_pdf(
            {"full_name": "Ayesha Khan", "university": "NUST", "skills": ["Python", "SQL"]},
            [{"section": "Project", "title": "CampusAid", "organization": "NUST", "description": "Built MVP.", "date_range": "2026", "skills_demonstrated": ["Python"]}],
        )
        assert pdf_bytes.startswith(b"%PDF")
