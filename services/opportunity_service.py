"""Opportunity, SavedOpportunity, Application, Submission, and Admin Analytics services."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from config import ACTIVE_APPLICATION_STATUSES
from database.models import (
    Application,
    CollaborationPost,
    Opportunity,
    OpportunitySubmission,
    Report,
    SavedOpportunity,
    Skill,
    StudentProfile,
    StudentSkill,
    User,
    VerificationRecord,
    utcnow,
)
from utils.dates import days_until


def get_student_profile_and_skills(session: Session, user_id: int) -> tuple[StudentProfile | None, list[str]]:
    """Fetch a user's student profile and list of skill names."""
    profile = session.scalar(
        select(StudentProfile)
        .options(selectinload(StudentProfile.student_skills).selectinload(StudentSkill.skill))
        .where(StudentProfile.user_id == user_id)
    )
    if not profile:
        return None, []
    skills = [ss.skill.name for ss in profile.student_skills if ss.skill]
    return profile, skills


def list_opportunities(
    session: Session,
    *,
    search_query: str = "",
    categories: list[str] | None = None,
    fields_of_study: list[str] | None = None,
    required_skills: list[str] | None = None,
    organization: str = "",
    location: str = "",
    work_modes: list[str] | None = None,
    compensation_types: list[str] | None = None,
    experience_levels: list[str] | None = None,
    academic_year: str = "All",
    deadline_window: str = "All",
    status_filter: str = "Open & Closing Soon",
    verification_filter: str = "All",
    scope_filter: str = "All",
    participation_filter: str = "All",
    include_inactive: bool = False,
) -> list[Opportunity]:
    """Query opportunities with comprehensive multi-attribute filters."""
    stmt = select(Opportunity)
    if not include_inactive:
        stmt = stmt.where(Opportunity.is_active.is_(True))

    if search_query.strip():
        q = f"%{search_query.strip()}%"
        stmt = stmt.where(
            or_(
                Opportunity.title.ilike(q),
                Opportunity.organization.ilike(q),
                Opportunity.description.ilike(q),
                Opportunity.category.ilike(q),
                Opportunity.location.ilike(q),
            )
        )

    if categories:
        stmt = stmt.where(Opportunity.category.in_(categories))
    if organization.strip():
        stmt = stmt.where(Opportunity.organization.ilike(f"%{organization.strip()}%"))
    if location.strip():
        stmt = stmt.where(Opportunity.location.ilike(f"%{location.strip()}%"))
    if work_modes:
        stmt = stmt.where(Opportunity.work_mode.in_(work_modes))
    if compensation_types:
        stmt = stmt.where(Opportunity.compensation_type.in_(compensation_types))
    if experience_levels:
        stmt = stmt.where(Opportunity.experience_level.in_(experience_levels))
    if verification_filter != "All":
        stmt = stmt.where(Opportunity.verification_status == verification_filter)
    if scope_filter != "All":
        stmt = stmt.where(Opportunity.scope == scope_filter)
    if participation_filter != "All":
        stmt = stmt.where(Opportunity.participation_type == participation_filter)

    rows = list(session.scalars(stmt.order_by(Opportunity.date_posted.desc())).all())
    now = utcnow()
    filtered: list[Opportunity] = []

    req_skills_lower = {s.lower() for s in (required_skills or []) if s.strip()}
    fields_lower = {f.lower() for f in (fields_of_study or []) if f.strip()}

    for opp in rows:
        # Field of study JSON match
        if fields_lower:
            opp_fields = {f.lower() for f in (opp.field_of_study or [])}
            if not (opp_fields & fields_lower or any("all" in f for f in opp_fields)):
                continue

        # Required skills JSON match (any of selected skills or search match)
        if req_skills_lower:
            opp_skills = {s.lower() for s in (opp.required_skills or []) + (opp.preferred_skills or [])}
            if not (opp_skills & req_skills_lower):
                continue

        # Academic year filter
        if academic_year != "All":
            years = opp.required_academic_years or []
            if years and "All Academic Years" not in years and academic_year not in years:
                continue

        # Status filter (Open / Closing Soon / Closed)
        rem_days = days_until(opp.deadline, reference=now)
        is_closed = (not opp.is_active) or opp.verification_status == "Expired" or (
            rem_days is not None and rem_days < 0 and not opp.is_rolling
        )
        is_closing_soon = (not is_closed) and (rem_days is not None and 0 <= rem_days <= 7)

        if status_filter == "Open Only" and (is_closed or is_closing_soon):
            continue
        elif status_filter == "Closing Soon (<=7d)" and not is_closing_soon:
            continue
        elif status_filter == "Open & Closing Soon" and is_closed:
            continue
        elif status_filter == "Closed / Expired" and not is_closed:
            continue

        # Deadline window filter
        if deadline_window == "Within 7 days":
            if rem_days is None or rem_days < 0 or rem_days > 7:
                continue
        elif deadline_window == "Within 14 days":
            if rem_days is None or rem_days < 0 or rem_days > 14:
                continue
        elif deadline_window == "Within 30 days":
            if rem_days is None or rem_days < 0 or rem_days > 30:
                continue
        elif deadline_window == "Rolling / No Fixed Deadline":
            if not opp.is_rolling and opp.deadline is not None:
                continue

        filtered.append(opp)

    return filtered


def get_saved_opportunity_ids(session: Session, user_id: int) -> set[int]:
    """Return set of opportunity IDs saved by a user."""
    rows = session.scalars(
        select(SavedOpportunity.opportunity_id).where(SavedOpportunity.user_id == user_id)
    ).all()
    return set(rows)


def save_opportunity(
    session: Session,
    user_id: int,
    opportunity_id: int,
    category_tag: str = "General",
    notes: str = "",
) -> tuple[SavedOpportunity, bool]:
    """Save an opportunity for a user without creating duplicates. Returns (record, created)."""
    existing = session.scalar(
        select(SavedOpportunity).where(
            SavedOpportunity.user_id == user_id,
            SavedOpportunity.opportunity_id == opportunity_id,
        )
    )
    if existing:
        return existing, False

    record = SavedOpportunity(
        user_id=user_id,
        opportunity_id=opportunity_id,
        category_tag=category_tag or "General",
        notes=notes or "",
    )
    session.add(record)
    session.flush()
    return record, True


def remove_saved_opportunity(session: Session, user_id: int, opportunity_id: int) -> bool:
    """Remove a saved opportunity for a user."""
    existing = session.scalar(
        select(SavedOpportunity).where(
            SavedOpportunity.user_id == user_id,
            SavedOpportunity.opportunity_id == opportunity_id,
        )
    )
    if not existing:
        return False
    session.delete(existing)
    session.flush()
    return True


def add_application(
    session: Session,
    user_id: int,
    *,
    opportunity_id: int | None,
    title: str,
    organization: str,
    opportunity_url: str = "",
    status: str = "Interested",
    applied_date: date | None = None,
    interview_date: date | None = None,
    follow_up_date: date | None = None,
    next_action: str = "",
    notes: str = "",
) -> tuple[Application, bool]:
    """Create an application record, preventing duplicates for the same user and opportunity."""
    if opportunity_id is not None:
        existing = session.scalar(
            select(Application).where(
                Application.user_id == user_id,
                Application.opportunity_id == opportunity_id,
            )
        )
        if existing:
            return existing, False
    else:
        existing_manual = session.scalar(
            select(Application).where(
                Application.user_id == user_id,
                func.lower(Application.title) == title.strip().lower(),
                func.lower(Application.organization) == organization.strip().lower(),
            )
        )
        if existing_manual:
            return existing_manual, False

    app = Application(
        user_id=user_id,
        opportunity_id=opportunity_id,
        title=title.strip(),
        organization=organization.strip(),
        opportunity_url=opportunity_url.strip(),
        status=status,
        applied_date=applied_date,
        interview_date=interview_date,
        follow_up_date=follow_up_date,
        next_action=next_action.strip(),
        notes=notes.strip(),
    )
    session.add(app)
    session.flush()
    return app, True


def get_application_metrics(session: Session, user_id: int) -> dict[str, Any]:
    """Calculate live application tracker metrics for a user."""
    apps = list(session.scalars(select(Application).where(Application.user_id == user_id)).all())
    total = len(apps)
    active = sum(1 for a in apps if a.status in ACTIVE_APPLICATION_STATUSES)
    interviews = sum(1 for a in apps if a.status == "Interview")
    accepted = sum(1 for a in apps if a.status == "Accepted")
    submitted_pool = sum(
        1 for a in apps if a.status in {"Applied", "Assessment", "Interview", "Accepted", "Rejected", "Withdrawn"}
    )
    conversion_rate = round((accepted / submitted_pool) * 100, 1) if submitted_pool > 0 else 0.0

    status_counts: dict[str, int] = {}
    for a in apps:
        status_counts[a.status] = status_counts.get(a.status, 0) + 1

    return {
        "total": total,
        "active": active,
        "interviews": interviews,
        "accepted": accepted,
        "conversion_rate": conversion_rate,
        "status_counts": status_counts,
    }


def check_duplicate_submission(session: Session, title: str, organization: str) -> bool:
    """Return True if an opportunity or pending submission already matches title + organization."""
    t_norm = title.strip().lower()
    o_norm = organization.strip().lower()
    opp_match = session.scalar(
        select(Opportunity.id).where(
            func.lower(Opportunity.title) == t_norm,
            func.lower(Opportunity.organization) == o_norm,
        )
    )
    if opp_match is not None:
        return True

    sub_match = session.scalar(
        select(OpportunitySubmission.id).where(
            func.lower(OpportunitySubmission.title) == t_norm,
            func.lower(OpportunitySubmission.organization) == o_norm,
            OpportunitySubmission.status == "Pending review",
        )
    )
    return sub_match is not None


def submit_opportunity_for_review(
    session: Session,
    submitted_by_user_id: int,
    payload: dict[str, Any],
) -> OpportunitySubmission:
    """Persist a user-submitted opportunity into the pending moderation queue (never auto-verified)."""
    submission = OpportunitySubmission(
        submitted_by_user_id=submitted_by_user_id,
        title=payload["title"].strip(),
        organization=payload["organization"].strip(),
        category=payload["category"],
        description=payload["description"].strip(),
        eligibility_summary=payload.get("eligibility_summary", "Not specified") or "Not specified",
        required_skills=payload.get("required_skills", []),
        location=payload.get("location", "Not specified") or "Not specified",
        work_mode=payload.get("work_mode", "Remote"),
        compensation_type=payload.get("compensation_type", "Unknown"),
        compensation_details=payload.get("compensation_details", "Not specified") or "Not specified",
        deadline=payload.get("deadline"),
        official_url=payload.get("official_url", ""),
        application_url=payload.get("application_url", ""),
        source_url=payload.get("source_url", ""),
        contact_details=payload.get("contact_details", ""),
        organizer_info=payload.get("organizer_info", ""),
        status="Pending review",
    )
    session.add(submission)
    session.flush()
    return submission


def approve_submission(
    session: Session,
    submission_id: int,
    reviewer_name: str,
    mark_verified: bool = False,
    official_source_checked: bool = False,
    organization_verified: bool = False,
    deadline_checked: bool = False,
    evidence_notes: str = "",
) -> Opportunity:
    """Approve a pending submission and publish it to opportunities.

    Only marks as Verified if all 3 verification checks are confirmed.
    """
    sub = session.get(OpportunitySubmission, submission_id)
    if not sub:
        raise ValueError("Submission not found.")

    can_verify = mark_verified and official_source_checked and organization_verified and deadline_checked
    ver_status = "Verified" if can_verify else "Unverified"

    opp = Opportunity(
        title=sub.title,
        organization=sub.organization,
        category=sub.category,
        field_of_study=["All Fields"],
        description=sub.description,
        eligibility_summary=sub.eligibility_summary,
        required_skills=sub.required_skills,
        preferred_skills=[],
        compensation_type=sub.compensation_type,
        compensation_details=sub.compensation_details,
        location=sub.location,
        work_mode=sub.work_mode,
        experience_level="All Levels",
        scope="National",
        participation_type="Individual",
        deadline=sub.deadline,
        is_rolling=sub.deadline is None,
        original_source=f"Community Submission ({sub.organizer_info or 'Student/Organizer'})",
        source_url=sub.source_url,
        official_url=sub.official_url,
        application_url=sub.application_url,
        verification_status=ver_status,
        is_demo=False,
        is_active=True,
        created_by_user_id=sub.submitted_by_user_id,
    )
    session.add(opp)
    session.flush()

    if can_verify:
        session.add(
            VerificationRecord(
                opportunity_id=opp.id,
                status="Verified",
                official_source_checked=True,
                organization_verified=True,
                deadline_checked=True,
                evidence_notes=evidence_notes or "Verified during submission moderation.",
                reviewer_name=reviewer_name,
            )
        )

    sub.status = "Approved"
    sub.opportunity_id = opp.id
    sub.reviewed_by = reviewer_name
    sub.reviewed_at = utcnow()
    sub.reviewer_notes = evidence_notes or f"Approved ({ver_status})."
    session.flush()
    return opp


def reject_submission(
    session: Session,
    submission_id: int,
    reviewer_name: str,
    reason: str = "",
) -> OpportunitySubmission:
    """Reject a pending submission with reviewer notes."""
    sub = session.get(OpportunitySubmission, submission_id)
    if not sub:
        raise ValueError("Submission not found.")
    sub.status = "Rejected"
    sub.reviewed_by = reviewer_name
    sub.reviewed_at = utcnow()
    sub.reviewer_notes = reason.strip() or "Rejected by moderator."
    session.flush()
    return sub


def verify_opportunity_with_evidence(
    session: Session,
    opportunity_id: int,
    reviewer_name: str,
    official_source_checked: bool,
    organization_verified: bool,
    deadline_checked: bool,
    evidence_notes: str,
) -> Opportunity:
    """Verify an opportunity only when required evidence checks pass; otherwise keep Unverified."""
    opp = session.get(Opportunity, opportunity_id)
    if not opp:
        raise ValueError("Opportunity not found.")

    if not (official_source_checked and organization_verified and deadline_checked):
        raise ValueError(
            "All three checks (official source, organization identity, and deadline) must be confirmed to mark Verified."
        )
    if not (opp.official_url or opp.source_url):
        raise ValueError("Cannot mark Verified without an official URL or primary source URL.")

    opp.verification_status = "Verified"
    opp.last_updated = utcnow()
    session.add(
        VerificationRecord(
            opportunity_id=opp.id,
            status="Verified",
            official_source_checked=True,
            organization_verified=True,
            deadline_checked=True,
            evidence_notes=evidence_notes.strip(),
            reviewer_name=reviewer_name,
        )
    )
    session.flush()
    return opp


def compute_platform_analytics(session: Session) -> dict[str, Any]:
    """Calculate real-time platform analytics strictly from database records."""
    now = utcnow()
    all_opps = list(session.scalars(select(Opportunity)).all())
    total_opps = len(all_opps)
    new_listings = sum(1 for o in all_opps if (now - o.date_posted) <= timedelta(days=7))
    expired_opps = sum(
        1
        for o in all_opps
        if o.verification_status == "Expired"
        or (o.deadline is not None and not o.is_rolling and o.deadline < now)
    )
    verified_opps = sum(1 for o in all_opps if o.verification_status == "Verified")

    cat_counts: dict[str, int] = {}
    skill_counts: dict[str, int] = {}
    for o in all_opps:
        cat_counts[o.category] = cat_counts.get(o.category, 0) + 1
        for sk in o.required_skills or []:
            skill_counts[sk] = skill_counts.get(sk, 0) + 1

    pending_reviews = session.scalar(
        select(func.count(OpportunitySubmission.id)).where(OpportunitySubmission.status == "Pending review")
    ) or 0
    open_reports = session.scalar(
        select(func.count(Report.id)).where(Report.status.in_(["Open", "Under Review"]))
    ) or 0
    student_profiles = session.scalar(select(func.count(StudentProfile.id))) or 0
    total_saved = session.scalar(select(func.count(SavedOpportunity.id))) or 0
    total_applications = session.scalar(select(func.count(Application.id))) or 0
    active_recruitments = session.scalar(
        select(func.count(CollaborationPost.id)).where(CollaborationPost.status == "Open")
    ) or 0

    return {
        "total_opportunities": total_opps,
        "verified_opportunities": verified_opps,
        "new_listings_7d": new_listings,
        "pending_reviews": pending_reviews,
        "open_reports": open_reports,
        "expired_opportunities": expired_opps,
        "student_profiles": student_profiles,
        "saved_opportunities": total_saved,
        "applications_tracked": total_applications,
        "active_recruitments": active_recruitments,
        "category_counts": cat_counts,
        "top_skills": sorted(skill_counts.items(), key=lambda x: x[1], reverse=True)[:10],
    }
