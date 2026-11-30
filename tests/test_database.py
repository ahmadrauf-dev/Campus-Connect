"""Tests for SQLAlchemy persistence, seeding, duplicate prevention, moderation, and safety reports."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import select

from database.db import session_scope
from database.models import (
    Application,
    CollaborationPost,
    CollaborationRequest,
    Opportunity,
    Report,
    SavedOpportunity,
    User,
)
from database.seed import seed_demo_data
from services.opportunity_service import (
    add_application,
    approve_submission,
    check_duplicate_submission,
    compute_platform_analytics,
    get_application_metrics,
    list_opportunities,
    remove_saved_opportunity,
    save_opportunity,
    submit_opportunity_for_review,
    verify_opportunity_with_evidence,
)
from services.safety_service import assess_opportunity_trust, submit_report
from utils.dates import now_utc


def _temp_db_url(tmp_path: Path) -> str:
    return f"sqlite:///{tmp_path / 'test_campusconnect.db'}"


def test_seed_is_idempotent_and_populates_15_plus_opportunities(tmp_path: Path):
    db_url = _temp_db_url(tmp_path)
    assert seed_demo_data(db_url) is True
    assert seed_demo_data(db_url) is False

    with session_scope(db_url) as session:
        opps = session.scalars(select(Opportunity)).all()
        students = session.scalars(select(User).where(User.role == "student")).all()
        assert len(opps) >= 15
        assert len(students) >= 5
        assert all(o.is_demo for o in opps)


def test_save_and_application_duplicate_prevention_and_metrics(tmp_path: Path):
    db_url = _temp_db_url(tmp_path)
    seed_demo_data(db_url)

    with session_scope(db_url) as session:
        student = session.scalar(select(User).where(User.username == "bilal_ahmed_demo"))
        opp = session.scalar(select(Opportunity).where(Opportunity.is_active.is_(True)).limit(1))
        assert student is not None and opp is not None

        _, created1 = save_opportunity(session, student.id, opp.id, category_tag="Internships")
        _, created2 = save_opportunity(session, student.id, opp.id, category_tag="Internships")
        assert created1 is True
        assert created2 is False

        saved_count = len(
            session.scalars(select(SavedOpportunity).where(SavedOpportunity.user_id == student.id)).all()
        )
        assert saved_count == 1

        app1, app_created1 = add_application(
            session,
            student.id,
            opportunity_id=opp.id,
            title=opp.title,
            organization=opp.organization,
            status="Applied",
            applied_date=date.today(),
        )
        _, app_created2 = add_application(
            session,
            student.id,
            opportunity_id=opp.id,
            title=opp.title,
            organization=opp.organization,
            status="Applied",
        )
        assert app_created1 is True
        assert app_created2 is False

        metrics = get_application_metrics(session, student.id)
        assert metrics["total"] == 1
        assert metrics["active"] == 1

        assert remove_saved_opportunity(session, student.id, opp.id) is True


def test_submission_moderation_and_evidence_verification(tmp_path: Path):
    db_url = _temp_db_url(tmp_path)
    seed_demo_data(db_url)

    with session_scope(db_url) as session:
        student = session.scalar(select(User).where(User.username == "sara_malik_demo"))
        assert student is not None

        payload = {
            "title": "Karachi Design & Code Sprint",
            "organization": "Karachi Student Designers",
            "category": "Hackathon",
            "description": "24-hour student product design and engineering sprint.",
            "required_skills": ["Figma", "React"],
            "location": "Karachi",
            "work_mode": "Onsite",
            "deadline": now_utc() + timedelta(days=12),
            "official_url": "https://example.org/karachi-sprint",
            "application_url": "https://example.org/karachi-sprint/apply",
            "source_url": "https://example.org/karachi-sprint",
        }
        sub = submit_opportunity_for_review(session, student.id, payload)
        assert sub.status == "Pending review"
        assert check_duplicate_submission(session, "Karachi Design & Code Sprint", "Karachi Student Designers")

        # Approve without full verification -> must stay Unverified
        opp = approve_submission(session, sub.id, reviewer_name="Admin Tester", mark_verified=False)
        assert opp.verification_status == "Unverified"

        # Verify with all 3 evidence checks
        verified_opp = verify_opportunity_with_evidence(
            session,
            opp.id,
            reviewer_name="Admin Tester",
            official_source_checked=True,
            organization_verified=True,
            deadline_checked=True,
            evidence_notes="Checked official domain.",
        )
        assert verified_opp.verification_status == "Verified"
        trust = assess_opportunity_trust(session, verified_opp)
        assert trust.label == "Verified"


def test_safety_report_flags_trust_and_analytics_reflect_db(tmp_path: Path):
    db_url = _temp_db_url(tmp_path)
    seed_demo_data(db_url)

    with session_scope(db_url) as session:
        student = session.scalar(select(User).where(User.username == "ayesha_khan_demo"))
        opp = session.scalar(select(Opportunity).where(Opportunity.verification_status == "Verified").limit(1))
        assert student is not None and opp is not None

        submit_report(
            session,
            opportunity_id=opp.id,
            user_id=student.id,
            reason="Misleading or inaccurate information",
            details="Deadline on official page changed.",
        )
        trust = assess_opportunity_trust(session, opp)
        assert trust.label == "Caution / Flagged"
        assert trust.open_reports_count >= 1

        analytics = compute_platform_analytics(session)
        assert analytics["total_opportunities"] >= 15
        assert analytics["open_reports"] >= 1
        assert analytics["student_profiles"] >= 5

        # Collaboration request persistence
        post = session.scalar(select(CollaborationPost).limit(1))
        assert post is not None
        req = CollaborationRequest(
            sender_user_id=student.id,
            recipient_user_id=post.author_user_id,
            collaboration_post_id=post.id,
            request_type="Recruitment Application",
            proposed_role="ML Engineer",
            message="Interested in joining!",
        )
        session.add(req)
        session.flush()
        assert req.id is not None

        filtered = list_opportunities(session, search_query="Hackathon", status_filter="All")
        assert len(filtered) >= 1
