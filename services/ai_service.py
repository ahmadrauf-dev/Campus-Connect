"""Optional Gemini AI service with full deterministic Python fallbacks."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from config import (
    EXPERIENCE_LEVELS,
    GEMINI_MODEL,
    OPPORTUNITY_CATEGORIES,
    WORK_MODES,
    get_gemini_api_key,
)
from database.models import Opportunity, StudentProfile
from services.matching_service import MatchResult


@dataclass
class AIResponse:
    """Consistent response wrapper indicating whether Gemini AI or deterministic fallback ran."""

    content: str
    used_ai: bool
    notice: str = ""


def is_ai_configured() -> bool:
    """Return True if a Gemini API key is configured."""
    return bool(get_gemini_api_key())


def _call_gemini(prompt: str) -> tuple[str | None, str]:
    """Call Gemini via the current google-genai SDK, returning (text, error_message)."""
    api_key = get_gemini_api_key()
    if not api_key:
        return None, "Gemini API key is not configured; using deterministic CampusConnect rules."

    try:
        from google import genai

        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
        )
        text = (response.text or "").strip()
        if not text:
            return None, "Gemini returned an empty response; using deterministic fallback."
        return text, ""
    except Exception as exc:
        return None, f"AI assistance unavailable ({type(exc).__name__}); using deterministic fallback."


def explain_opportunity_match(
    profile: StudentProfile | None,
    opportunity: Opportunity,
    match: MatchResult,
    use_ai: bool = True,
) -> AIResponse:
    """Generate a transparent match explanation without overriding deterministic eligibility."""
    deterministic_lines = [
        f"**Compatibility Score:** {match.score}% | **Eligibility:** {match.eligibility_status}",
        f"**Eligibility Basis:** {'; '.join(match.eligibility_reasons)}",
    ]
    if match.matching_skills:
        deterministic_lines.append(f"**Matching Skills:** {', '.join(match.matching_skills)}")
    if match.missing_required_skills:
        deterministic_lines.append(f"**Missing Required Skills:** {', '.join(match.missing_required_skills)}")
    if match.missing_preferred_skills:
        deterministic_lines.append(f"**Nice-to-Have Skills to Grow:** {', '.join(match.missing_preferred_skills)}")
    if match.reasons:
        deterministic_lines.append("**Key Factors:** " + " ".join(match.reasons))
    fallback_text = "\n\n".join(deterministic_lines)

    if not use_ai or not is_ai_configured() or profile is None:
        return AIResponse(
            content=fallback_text,
            used_ai=False,
            notice="Deterministic match explanation (AI key not configured)." if not is_ai_configured() else "",
        )

    prompt = (
        "You are an academic career advisor for CampusConnect. "
        "Explain this opportunity fit concisely in 3 bullet points for the student. "
        "STRICT RULE: Do NOT alter, question, or override the deterministic eligibility verdict or score.\n\n"
        f"Student: {profile.degree} in {profile.major}, Semester {profile.semester}, Level: {profile.experience_level}\n"
        f"Opportunity: {opportunity.title} at {opportunity.organization} ({opportunity.category})\n"
        f"Deterministic Score: {match.score}%\n"
        f"Deterministic Eligibility: {match.eligibility_status} ({'; '.join(match.eligibility_reasons)})\n"
        f"Matching Skills: {', '.join(match.matching_skills) or 'None'}\n"
        f"Missing Required Skills: {', '.join(match.missing_required_skills) or 'None'}\n"
        f"Missing Preferred Skills: {', '.join(match.missing_preferred_skills) or 'None'}\n"
    )
    ai_text, err = _call_gemini(prompt)
    if ai_text:
        return AIResponse(content=ai_text, used_ai=True)
    return AIResponse(content=fallback_text, used_ai=False, notice=err)


def summarize_opportunity(opportunity: Opportunity, use_ai: bool = True) -> AIResponse:
    """Summarize an opportunity listing into concise student-friendly bullets."""
    fallback = (
        f"- **What it is:** {opportunity.category} at {opportunity.organization} ({opportunity.work_mode}, {opportunity.location})\n"
        f"- **Eligibility:** {opportunity.eligibility_summary}\n"
        f"- **Core Skills:** {', '.join(opportunity.required_skills) or 'Not specified'}\n"
        f"- **Compensation:** {opportunity.compensation_type} — {opportunity.compensation_details}"
    )

    if not use_ai or not is_ai_configured():
        return AIResponse(
            content=fallback,
            used_ai=False,
            notice="Deterministic summary (AI assistance unavailable without GEMINI_API_KEY)." if not is_ai_configured() else "",
        )

    prompt = (
        "Summarize this student opportunity in 4 short factual bullet points (Role/Event, Eligibility, Key Skills, Logistics). "
        "Do not invent missing details; say 'Not specified' if absent.\n\n"
        f"Title: {opportunity.title}\nOrganization: {opportunity.organization}\nCategory: {opportunity.category}\n"
        f"Description: {opportunity.description}\nEligibility: {opportunity.eligibility_summary}\n"
        f"Required Skills: {', '.join(opportunity.required_skills)}\n"
        f"Location: {opportunity.location} ({opportunity.work_mode})\n"
        f"Compensation: {opportunity.compensation_type} - {opportunity.compensation_details}\n"
    )
    ai_text, err = _call_gemini(prompt)
    if ai_text:
        return AIResponse(content=ai_text, used_ai=True)
    return AIResponse(content=fallback, used_ai=False, notice=err)


def generate_preparation_checklist(opportunity: Opportunity, match: MatchResult, use_ai: bool = True) -> AIResponse:
    """Generate an actionable application preparation checklist."""
    steps = [
        f"1. Confirm eligibility criteria directly on the official page ({opportunity.eligibility_summary}).",
    ]
    if match.missing_required_skills:
        steps.append(
            f"2. Review core required skill gaps before applying: {', '.join(match.missing_required_skills[:4])}."
        )
    else:
        steps.append("2. Highlight your matching required skills prominently in the top third of your CV.")

    if opportunity.participation_type == "Team":
        steps.append("3. Use CampusConnect Team Finder to recruit or confirm teammates before registration closes.")
    else:
        steps.append("3. Tailor 1-2 portfolio projects showing measurable outcomes relevant to this role.")

    steps.append("4. Verify the organization domain and ensure no upfront fees or sensitive banking details are requested.")
    steps.append("5. Add the deadline and a follow-up reminder to your CampusConnect Application Tracker.")
    fallback = "\n".join(steps)

    if not use_ai or not is_ai_configured():
        return AIResponse(
            content=fallback,
            used_ai=False,
            notice="Rule-based preparation checklist (Gemini API not configured)." if not is_ai_configured() else "",
        )

    prompt = (
        "Create a concise 5-step application preparation checklist for a university student applying to:\n"
        f"Title: {opportunity.title} ({opportunity.category}) at {opportunity.organization}\n"
        f"Required Skills: {', '.join(opportunity.required_skills)}\n"
        f"Student Missing Skills: {', '.join(match.missing_required_skills) or 'None'}\n"
        "Never guarantee selection or hiring."
    )
    ai_text, err = _call_gemini(prompt)
    if ai_text:
        return AIResponse(content=ai_text, used_ai=True)
    return AIResponse(content=fallback, used_ai=False, notice=err)


def parse_natural_language_search(query: str, use_ai: bool = True) -> tuple[dict[str, Any], bool, str]:
    """Parse a natural-language query into structured discovery filters."""
    q_lower = query.lower().strip()
    filters: dict[str, Any] = {
        "keyword": "",
        "categories": [],
        "work_modes": [],
        "compensation_types": [],
        "experience_levels": [],
    }

    # Deterministic keyword extraction (also acts as fallback)
    category_aliases = {
        "internship": "Internship",
        "intern": "Internship",
        "part-time": "Job / Part-time",
        "job": "Job / Part-time",
        "scholarship": "Scholarship",
        "hackathon": "Hackathon",
        "competition": "Competition",
        "webinar": "Webinar",
        "workshop": "Workshop",
        "conference": "Conference",
        "volunteer": "Volunteering",
        "research": "Research",
        "fellowship": "Fellowship",
        "open source": "Student Program",
        "program": "Student Program",
    }
    for kw, cat in category_aliases.items():
        if kw in q_lower and cat not in filters["categories"]:
            filters["categories"].append(cat)

    for mode in WORK_MODES:
        if mode.lower() in q_lower:
            filters["work_modes"].append(mode)

    if "paid" in q_lower or "stipend" in q_lower:
        filters["compensation_types"].extend(["Paid", "Stipend"])
    if "free" in q_lower or "unpaid" in q_lower:
        filters["compensation_types"].append("Unpaid")
    if "funded" in q_lower:
        filters["compensation_types"].append("Funded")

    for lvl in EXPERIENCE_LEVELS:
        if lvl.lower() in q_lower:
            filters["experience_levels"].append(lvl)

    # Extract remaining meaningful search tokens
    stop_words = {
        "find", "me", "for", "with", "and", "or", "in", "the", "a", "an", "opportunities",
        "opportunity", "remote", "onsite", "hybrid", "paid", "unpaid", "stipend", "free",
        "beginner", "intermediate", "advanced", "internships", "internship", "hackathons",
        "hackathon", "scholarships", "scholarship", "workshops", "workshop", "students",
    }
    tokens = [t for t in re.findall(r"[a-zA-Z0-9\+\#]+", q_lower) if t not in stop_words and len(t) > 1]
    filters["keyword"] = " ".join(tokens[:4])

    if not use_ai or not is_ai_configured() or not q_lower:
        return filters, False, ""

    prompt = (
        "Convert this student search query into a strict JSON object with keys: "
        '"keyword" (string), "categories" (list from '
        f"{OPPORTUNITY_CATEGORIES}), "
        '"work_modes" (list from '
        f"{WORK_MODES}), "
        '"compensation_types" (list from ["Paid", "Stipend", "Funded", "Unpaid"]), '
        '"experience_levels" (list from '
        f"{EXPERIENCE_LEVELS}).\n"
        f'Query: "{query}"\nReturn ONLY valid JSON.'
    )
    ai_text, err = _call_gemini(prompt)
    if ai_text:
        try:
            cleaned = ai_text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            parsed = json.loads(cleaned)
            return {
                "keyword": str(parsed.get("keyword", filters["keyword"])),
                "categories": [c for c in parsed.get("categories", []) if c in OPPORTUNITY_CATEGORIES],
                "work_modes": [m for m in parsed.get("work_modes", []) if m in WORK_MODES],
                "compensation_types": [c for c in parsed.get("compensation_types", []) if isinstance(c, str)],
                "experience_levels": [e for e in parsed.get("experience_levels", []) if e in EXPERIENCE_LEVELS],
            }, True, ""
        except Exception:
            return filters, False, "Could not parse AI filter JSON; used deterministic query parsing."
    return filters, False, err


def compare_resume_to_opportunity(
    resume_text: str,
    opportunity: Opportunity,
    use_ai: bool = True,
) -> dict[str, Any]:
    """Compare extracted resume text against opportunity required and preferred skills."""
    resume_lower = resume_text.lower()
    req_skills = list(opportunity.required_skills or [])
    pref_skills = list(opportunity.preferred_skills or [])

    matched_req = [s for s in req_skills if s.lower() in resume_lower]
    missing_req = [s for s in req_skills if s.lower() not in resume_lower]
    matched_pref = [s for s in pref_skills if s.lower() in resume_lower]
    missing_pref = [s for s in pref_skills if s.lower() not in resume_lower]

    total_req = len(req_skills)
    coverage_pct = round((len(matched_req) / total_req) * 100) if total_req else 100

    suggestions = []
    if missing_req:
        suggestions.append(
            f"Add concrete project or coursework evidence for required skills missing from your resume: {', '.join(missing_req)}."
        )
    if missing_pref:
        suggestions.append(
            f"Consider mentioning familiarity with preferred skills if applicable: {', '.join(missing_pref)}."
        )
    if not suggestions:
        suggestions.append("Your resume mentions all listed required skills. Quantify project impact and verify eligibility criteria.")

    ai_feedback = ""
    used_ai = False
    notice = ""

    if use_ai and is_ai_configured():
        prompt = (
            "Compare this student resume excerpt against the opportunity requirements. "
            "Provide 3 concise, honest improvement suggestions. Do NOT claim or guarantee selection or hiring.\n\n"
            f"Opportunity: {opportunity.title} ({opportunity.organization})\n"
            f"Required Skills: {', '.join(req_skills)}\n"
            f"Preferred Skills: {', '.join(pref_skills)}\n"
            f"Eligibility: {opportunity.eligibility_summary}\n\n"
            f"Resume Text (truncated):\n{resume_text[:3500]}"
        )
        ai_text, err = _call_gemini(prompt)
        if ai_text:
            ai_feedback = ai_text
            used_ai = True
        else:
            notice = err
    elif not is_ai_configured():
        notice = "AI feedback unavailable without GEMINI_API_KEY; showing deterministic skill comparison."

    return {
        "coverage_pct": coverage_pct,
        "matched_required": matched_req,
        "missing_required": missing_req,
        "matched_preferred": matched_pref,
        "missing_preferred": missing_pref,
        "suggestions": suggestions,
        "ai_feedback": ai_feedback,
        "used_ai": used_ai,
        "notice": notice,
        "disclaimer": "Resume comparison highlights keyword/skill alignment only and never guarantees shortlisting or hiring.",
    }
