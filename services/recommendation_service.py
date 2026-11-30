"""Recommendation engine combining deterministic matching, sorting, and skill-gap suggestions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from database.models import Opportunity, StudentProfile
from services.matching_service import MatchResult, score_opportunity_match
from services.opportunity_service import get_student_profile_and_skills, list_opportunities
from services.safety_service import TrustAssessment, assess_opportunity_trust
from utils.dates import days_until, now_utc


@dataclass
class RankedOpportunity:
    """Opportunity bundled with its deterministic match result and trust assessment."""

    opportunity: Opportunity
    match: MatchResult
    trust: TrustAssessment


def get_recommended_opportunities(
    session: Session,
    user_id: int,
    *,
    opportunities: list[Opportunity] | None = None,
    weights: dict[str, float] | None = None,
    sort_by: str = "Best match",
    limit: int | None = None,
) -> list[RankedOpportunity]:
    """Score, assess trust, and sort opportunities for a student."""
    profile, student_skills = get_student_profile_and_skills(session, user_id)
    opps = opportunities if opportunities is not None else list_opportunities(session)
    now = now_utc()

    ranked: list[RankedOpportunity] = []
    for opp in opps:
        match = score_opportunity_match(profile, student_skills, opp, weights=weights, reference_time=now)
        trust = assess_opportunity_trust(session, opp)
        ranked.append(RankedOpportunity(opportunity=opp, match=match, trust=trust))

    if sort_by == "Best match":
        ranked.sort(
            key=lambda r: (
                r.match.eligibility_status != "Ineligible",
                r.match.score,
                r.trust.label == "Verified",
            ),
            reverse=True,
        )
    elif sort_by == "Highest relevance":
        ranked.sort(key=lambda r: (r.match.raw_score, r.match.score), reverse=True)
    elif sort_by == "Recently added":
        ranked.sort(key=lambda r: r.opportunity.date_posted, reverse=True)
    elif sort_by == "Deadline approaching":
        ranked.sort(
            key=lambda r: (
                r.opportunity.deadline is None,
                days_until(r.opportunity.deadline, reference=now)
                if days_until(r.opportunity.deadline, reference=now) is not None
                else 99999,
            )
        )
    elif sort_by == "Alphabetical":
        ranked.sort(key=lambda r: r.opportunity.title.lower())

    if limit is not None:
        return ranked[:limit]
    return ranked


def suggest_skills_to_learn(
    session: Session,
    profile: StudentProfile | None,
    student_skills: list[str],
    top_n: int = 8,
) -> list[dict[str, Any]]:
    """Recommend high-demand skills based on preferred categories (distinct from mandatory requirements)."""
    if profile is None:
        return []

    pref_cats = set(profile.preferred_categories or [])
    opps = list_opportunities(session, categories=list(pref_cats) if pref_cats else None)
    owned = {s.strip().lower() for s in student_skills}

    demand: dict[str, dict[str, Any]] = {}
    for opp in opps:
        for sk in opp.required_skills or []:
            key = sk.strip().lower()
            if not key or key in owned:
                continue
            entry = demand.setdefault(key, {"skill": sk.strip(), "required_in": 0, "preferred_in": 0})
            entry["required_in"] += 1
        for sk in opp.preferred_skills or []:
            key = sk.strip().lower()
            if not key or key in owned:
                continue
            entry = demand.setdefault(key, {"skill": sk.strip(), "required_in": 0, "preferred_in": 0})
            entry["preferred_in"] += 1

    ranked = sorted(
        demand.values(),
        key=lambda d: (d["required_in"] * 2 + d["preferred_in"]),
        reverse=True,
    )
    return ranked[:top_n]
