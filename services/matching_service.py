"""Deterministic Opportunity Fit Engine & Teammate Complementary Matching."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from config import DEFAULT_MATCH_WEIGHTS
from database.models import Opportunity, StudentProfile
from utils.dates import now_utc

_LEVEL_ORDER = {
    "Beginner": 1,
    "All Levels": 2,
    "Intermediate": 2,
    "Advanced": 3,
    "Expert": 4,
}


@dataclass
class MatchResult:
    """Structured deterministic compatibility & eligibility evaluation."""

    score: int
    raw_score: int
    eligibility_status: str  # Eligible | Potentially Eligible | Ineligible | Unknown
    eligibility_reasons: list[str] = field(default_factory=list)
    matching_skills: list[str] = field(default_factory=list)
    missing_required_skills: list[str] = field(default_factory=list)
    missing_preferred_skills: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    breakdown: dict[str, float] = field(default_factory=dict)
    why_seeing_this: str = ""


def _normalize_weights(weights: dict[str, float] | None) -> dict[str, float]:
    base = dict(DEFAULT_MATCH_WEIGHTS)
    if weights:
        for k, v in weights.items():
            if k in base and v >= 0:
                base[k] = float(v)
    total = sum(base.values())
    if total <= 0:
        return dict(DEFAULT_MATCH_WEIGHTS)
    return {k: v / total for k, v in base.items()}


def _normalize_skill_set(skills: list[str] | None) -> dict[str, str]:
    """Map lowercased skill name -> display name."""
    mapping: dict[str, str] = {}
    for s in skills or []:
        cleaned = str(s).strip()
        if cleaned:
            mapping[cleaned.lower()] = cleaned
    return mapping


def evaluate_eligibility(
    profile: StudentProfile | None,
    opportunity: Opportunity,
    reference_time: datetime | None = None,
) -> tuple[str, list[str]]:
    """Evaluate mandatory eligibility independently from compatibility score."""
    reasons: list[str] = []
    now = reference_time or now_utc()

    if not opportunity.is_active or opportunity.verification_status == "Expired":
        return "Ineligible", ["Listing is marked inactive or expired."]

    if opportunity.deadline is not None and not opportunity.is_rolling and opportunity.deadline < now:
        return "Ineligible", ["Application deadline has already passed."]

    if profile is None:
        return "Unknown", ["Complete your student profile to verify academic year and semester eligibility."]

    # 1. Minimum semester mandatory check
    if opportunity.min_semester is not None:
        if profile.semester is None or profile.semester <= 0:
            reasons.append(f"Minimum semester {opportunity.min_semester} required; your semester is not set.")
            return "Unknown", reasons
        if profile.semester < opportunity.min_semester:
            reasons.append(
                f"Requires minimum semester {opportunity.min_semester} (your profile is semester {profile.semester})."
            )
            return "Ineligible", reasons
        reasons.append(f"Meets minimum semester requirement ({profile.semester} >= {opportunity.min_semester}).")

    # 2. Academic year mandatory check
    req_years = [y.strip() for y in (opportunity.required_academic_years or []) if y and y.strip()]
    if req_years and "All Academic Years" not in req_years:
        student_year = (profile.academic_year or "").strip()
        if not student_year or student_year == "All Academic Years":
            reasons.append(f"Targeted at: {', '.join(req_years)}. Update your academic year to confirm.")
            return "Potentially Eligible", reasons
        if student_year not in req_years:
            reasons.append(
                f"Restricted to {', '.join(req_years)} (your profile is {student_year})."
            )
            return "Ineligible", reasons
        reasons.append(f"Academic year ({student_year}) matches eligibility.")

    if not reasons:
        reasons.append("No blocking academic year or semester restrictions detected.")

    return "Eligible", reasons


def score_opportunity_match(
    profile: StudentProfile | None,
    student_skills: list[str],
    opportunity: Opportunity,
    weights: dict[str, float] | None = None,
    reference_time: datetime | None = None,
) -> MatchResult:
    """Compute explainable deterministic match score and separate eligibility verdict."""
    w = _normalize_weights(weights)
    elig_status, elig_reasons = evaluate_eligibility(profile, opportunity, reference_time=reference_time)

    if profile is None:
        return MatchResult(
            score=0,
            raw_score=0,
            eligibility_status=elig_status,
            eligibility_reasons=elig_reasons,
            missing_required_skills=list(opportunity.required_skills or []),
            missing_preferred_skills=list(opportunity.preferred_skills or []),
            reasons=["Create or select a student profile to calculate personalized fit."],
            breakdown={k: 0.0 for k in w},
            why_seeing_this="Profile incomplete — showing general opportunity listing.",
        )

    student_skill_map = _normalize_skill_set(student_skills)
    req_skill_map = _normalize_skill_set(opportunity.required_skills)
    pref_skill_map = _normalize_skill_set(opportunity.preferred_skills)

    # 1. Skills overlap (required skills weighted 75%, preferred skills 25% when both exist)
    matching_req = [disp for key, disp in req_skill_map.items() if key in student_skill_map]
    missing_req = [disp for key, disp in req_skill_map.items() if key not in student_skill_map]
    matching_pref = [disp for key, disp in pref_skill_map.items() if key in student_skill_map]
    missing_pref = [disp for key, disp in pref_skill_map.items() if key not in student_skill_map]

    matching_all = list(dict.fromkeys(matching_req + matching_pref))

    if req_skill_map and pref_skill_map:
        req_ratio = len(matching_req) / len(req_skill_map)
        pref_ratio = len(matching_pref) / len(pref_skill_map)
        skills_component = 0.75 * req_ratio + 0.25 * pref_ratio
    elif req_skill_map:
        skills_component = len(matching_req) / len(req_skill_map)
    elif pref_skill_map:
        skills_component = len(matching_pref) / len(pref_skill_map)
    else:
        skills_component = 0.6

    # 2. Field / degree relevance
    profile_field_tokens = set()
    for text in [profile.degree, profile.major, *(profile.academic_interests or [])]:
        for tok in str(text).lower().replace("/", " ").replace("&", " ").split():
            if len(tok) > 2:
                profile_field_tokens.add(tok)

    opp_fields = [f.lower() for f in (opportunity.field_of_study or [])]
    if not opp_fields or any("all" in f for f in opp_fields):
        field_component = 0.85
    else:
        field_hits = 0
        for f in opp_fields:
            f_tokens = {t for t in f.replace("/", " ").replace("&", " ").split() if len(t) > 2}
            if f_tokens & profile_field_tokens:
                field_hits += 1
        field_component = min(1.0, field_hits / max(1, min(len(opp_fields), 2)))

    # 3. Interest / category relevance
    pref_cats = {c.lower() for c in (profile.preferred_categories or [])}
    cat_match = 1.0 if opportunity.category.lower() in pref_cats else 0.25

    interest_tokens = {
        tok
        for item in (profile.academic_interests or []) + (profile.career_interests or [])
        for tok in item.lower().replace("/", " ").split()
        if len(tok) > 2
    }
    opp_text_tokens = {
        tok
        for tok in f"{opportunity.title} {opportunity.description}".lower().split()
        if len(tok) > 2
    }
    interest_overlap = len(interest_tokens & opp_text_tokens)
    interest_bonus = min(1.0, interest_overlap / 3.0) if interest_tokens else 0.4
    interest_component = 0.65 * cat_match + 0.35 * interest_bonus

    # 4. Experience level fit
    s_lvl = _LEVEL_ORDER.get(profile.experience_level, 2)
    o_lvl = _LEVEL_ORDER.get(opportunity.experience_level, 2)
    if opportunity.experience_level == "All Levels":
        exp_component = 1.0
    else:
        diff = abs(s_lvl - o_lvl)
        exp_component = 1.0 if diff == 0 else (0.65 if diff == 1 else 0.25)

    # 5. Location & remote preference
    pref_loc = (profile.preferred_location or "Any").lower()
    pref_remote = (profile.remote_preference or "Any").lower()
    opp_loc = (opportunity.location or "").lower()
    opp_mode = (opportunity.work_mode or "").lower()

    loc_score = 0.5
    if pref_remote in {"any", ""} or pref_remote == opp_mode or opp_mode == "remote":
        loc_score += 0.25
    if pref_loc in {"any", ""} or any(part.strip() in opp_loc for part in pref_loc.split("/") if part.strip()):
        loc_score += 0.25
    elif "global" in opp_loc or "remote" in opp_loc or "pakistan" in opp_loc:
        loc_score += 0.15
    location_component = min(1.0, loc_score)

    # 6. Other preferences (compensation & verification trust bonus)
    pref_comp = (profile.preferred_compensation or "Any").lower()
    opp_comp = (opportunity.compensation_type or "Unknown").lower()
    if pref_comp in {"any", ""}:
        comp_score = 0.85
    elif pref_comp == "paid" and opp_comp in {"paid", "stipend", "funded", "prize / award"}:
        comp_score = 1.0
    elif pref_comp == opp_comp:
        comp_score = 1.0
    else:
        comp_score = 0.35
    other_component = comp_score

    breakdown = {
        "skills": round(skills_component * w["skills"] * 100, 1),
        "field": round(field_component * w["field"] * 100, 1),
        "interest": round(interest_component * w["interest"] * 100, 1),
        "experience": round(exp_component * w["experience"] * 100, 1),
        "location": round(location_component * w["location"] * 100, 1),
        "other": round(other_component * w["other"] * 100, 1),
    }

    raw_score = round(sum(breakdown.values()))
    raw_score = max(0, min(100, raw_score))

    # Enforce rule: do not assign a high match score when failing mandatory eligibility
    final_score = raw_score
    reasons: list[str] = []
    if elig_status == "Ineligible":
        final_score = min(raw_score, 35)
        reasons.append(
            f"Score capped at {final_score}% because mandatory eligibility is not met ({elig_reasons[0]})."
        )

    if matching_all:
        reasons.append(f"Matching skills ({len(matching_all)}): {', '.join(matching_all[:6])}.")
    if missing_req:
        reasons.append(f"Missing required skills: {', '.join(missing_req[:5])}.")
    if cat_match == 1.0:
        reasons.append(f"Matches your preferred category: {opportunity.category}.")
    if field_component >= 0.75 and opp_fields:
        reasons.append(f"Aligned with your degree/field ({profile.major or profile.degree}).")
    if location_component >= 0.9:
        reasons.append(f"Fits your {profile.remote_preference} / location preference.")

    why = (
        f"Recommended because you match {len(matching_all)} relevant skill(s)"
        + (f" and prefer {opportunity.category} listings." if cat_match == 1.0 else ".")
    )
    if elig_status == "Ineligible":
        why = f"Eligibility warning: {elig_reasons[0]} Shown for reference only."

    return MatchResult(
        score=final_score,
        raw_score=raw_score,
        eligibility_status=elig_status,
        eligibility_reasons=elig_reasons,
        matching_skills=matching_all,
        missing_required_skills=missing_req,
        missing_preferred_skills=missing_pref,
        reasons=reasons,
        breakdown=breakdown,
        why_seeing_this=why,
    )


def find_complementary_teammates(
    requester_profile: StudentProfile,
    requester_skills: list[str],
    desired_skills: list[str],
    candidates: list[tuple[StudentProfile, list[str]]],
) -> list[dict[str, Any]]:
    """Rank student candidates by how well their skills fill desired team gaps."""
    desired_map = _normalize_skill_set(desired_skills)
    requester_map = _normalize_skill_set(requester_skills)
    ranked: list[dict[str, Any]] = []

    for cand_profile, cand_skills in candidates:
        if cand_profile.user_id == requester_profile.user_id:
            continue
        cand_map = _normalize_skill_set(cand_skills)

        covered_desired = [disp for k, disp in desired_map.items() if k in cand_map]
        complementary = [disp for k, disp in cand_map.items() if k not in requester_map]

        desired_ratio = (len(covered_desired) / len(desired_map)) if desired_map else 0.0
        comp_ratio = min(1.0, len(complementary) / 4.0)
        same_uni_bonus = 0.1 if cand_profile.university == requester_profile.university else 0.0
        fit_score = round(min(100.0, (0.65 * desired_ratio + 0.25 * comp_ratio + same_uni_bonus) * 100))

        ranked.append(
            {
                "profile": cand_profile,
                "skills": cand_skills,
                "fit_score": fit_score,
                "covered_desired": covered_desired,
                "complementary_skills": complementary[:6],
                "reason": (
                    f"Covers {len(covered_desired)}/{len(desired_map)} requested role skill(s)"
                    if desired_map
                    else f"Brings {len(complementary)} complementary skill(s)"
                ),
            }
        )

    ranked.sort(key=lambda item: item["fit_score"], reverse=True)
    return ranked
