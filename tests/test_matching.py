"""Tests for deterministic Opportunity Fit Engine and teammate matching."""

from __future__ import annotations

from datetime import timedelta

from database.models import Opportunity, StudentProfile
from services.matching_service import (
    evaluate_eligibility,
    find_complementary_teammates,
    score_opportunity_match,
)
from utils.dates import now_utc


def _make_profile(**overrides) -> StudentProfile:
    defaults = dict(
        user_id=1,
        full_name="Test Student",
        university="NUST",
        degree="BS Computer Science",
        major="Computer Science",
        semester=6,
        academic_year="3rd Year / Junior",
        experience_level="Intermediate",
        preferred_location="Islamabad / Remote",
        remote_preference="Remote",
        preferred_compensation="Paid",
        preferred_categories=["Internship", "Hackathon"],
        academic_interests=["Artificial Intelligence", "Machine Learning"],
        career_interests=["ML Engineer"],
        career_goals="Build ML systems",
        soft_skills=["Communication"],
        bio="CS student",
    )
    defaults.update(overrides)
    return StudentProfile(**defaults)


def _make_opp(**overrides) -> Opportunity:
    defaults = dict(
        id=1,
        title="AI/ML Intern",
        organization="Demo Labs",
        category="Internship",
        field_of_study=["Computer Science", "Artificial Intelligence"],
        description="Build machine learning and NLP pipelines in Python and SQL.",
        required_academic_years=["3rd Year / Junior", "4th Year / Senior"],
        min_semester=5,
        required_skills=["Python", "Machine Learning", "SQL"],
        preferred_skills=["PyTorch", "Docker"],
        compensation_type="Paid",
        location="Remote",
        work_mode="Remote",
        experience_level="Intermediate",
        deadline=now_utc() + timedelta(days=10),
        is_rolling=False,
        is_active=True,
        verification_status="Verified",
    )
    defaults.update(overrides)
    return Opportunity(**defaults)


def test_high_compatibility_when_eligible_and_skills_match():
    profile = _make_profile()
    opp = _make_opp()
    result = score_opportunity_match(profile, ["Python", "Machine Learning", "SQL", "PyTorch"], opp)

    assert result.eligibility_status == "Eligible"
    assert result.score >= 80
    assert "Python" in result.matching_skills
    assert "Machine Learning" in result.matching_skills
    assert result.missing_required_skills == []
    assert "Docker" in result.missing_preferred_skills


def test_mandatory_eligibility_caps_score_even_with_perfect_skills():
    freshman = _make_profile(semester=2, academic_year="1st Year / Freshman")
    opp = _make_opp(min_semester=5, required_academic_years=["3rd Year / Junior", "4th Year / Senior"])

    status, reasons = evaluate_eligibility(freshman, opp)
    assert status == "Ineligible"
    assert any("semester 5" in r.lower() for r in reasons)

    result = score_opportunity_match(freshman, ["Python", "Machine Learning", "SQL", "PyTorch", "Docker"], opp)
    assert result.eligibility_status == "Ineligible"
    assert result.raw_score >= 70
    assert result.score <= 35  # Mandatory eligibility cannot be overridden by high skill overlap


def test_expired_opportunity_is_ineligible():
    profile = _make_profile()
    expired_opp = _make_opp(deadline=now_utc() - timedelta(days=2))
    result = score_opportunity_match(profile, ["Python", "Machine Learning", "SQL"], expired_opp)
    assert result.eligibility_status == "Ineligible"
    assert result.score <= 35


def test_complementary_teammate_ranking():
    requester = _make_profile(user_id=1)
    cand_designer = _make_profile(user_id=2, full_name="Sara", university="LUMS")
    cand_backend = _make_profile(user_id=3, full_name="Bilal", university="NUST")

    ranked = find_complementary_teammates(
        requester,
        ["Python", "Machine Learning"],
        ["React", "UI/UX Design", "Figma"],
        [
            (cand_designer, ["UI/UX Design", "Figma", "HTML/CSS"]),
            (cand_backend, ["Python", "SQL"]),
        ],
    )
    assert len(ranked) == 2
    assert ranked[0]["profile"].full_name == "Sara"
    assert "UI/UX Design" in ranked[0]["covered_desired"]
