"""Central configuration and domain constants for CampusConnect."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

# Load local .env if present (safe no-op if absent)
load_dotenv(BASE_DIR / ".env")


def get_secret(key: str, default: Any = None) -> Any:
    """Read configuration from environment variables first, then Streamlit secrets."""
    env_val = os.getenv(key)
    if env_val is not None and str(env_val).strip() != "":
        return env_val
    try:
        import streamlit as st

        if key in st.secrets:
            return st.secrets[key]
    except Exception:
        # st.secrets raises if no secrets.toml exists or outside Streamlit runtime
        pass
    return default


APP_NAME = "CampusConnect"
APP_TAGLINE = "Your campus. Your opportunities. Your future."
APP_VERSION = "1.0.0"

DEFAULT_SQLITE_PATH = DATA_DIR / "campusconnect.db"


def get_database_url() -> str:
    """Return configured database URL or default local SQLite connection string."""
    configured = get_secret("DATABASE_URL")
    if configured:
        url = str(configured).strip()
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+psycopg2://", 1)
        return url
    return f"sqlite:///{DEFAULT_SQLITE_PATH}"


def get_gemini_api_key() -> str | None:
    """Return Gemini API key if configured, else None."""
    key = get_secret("GEMINI_API_KEY")
    return str(key).strip() if key else None


def get_admin_credentials() -> tuple[str, str | None]:
    """Return configured admin username and password (never hardcoded in source)."""
    username = str(get_secret("ADMIN_USERNAME", "admin")).strip() or "admin"
    password = get_secret("ADMIN_PASSWORD")
    return username, (str(password) if password else None)


GEMINI_MODEL = str(get_secret("GEMINI_MODEL", "gemini-2.5-flash"))

OPPORTUNITY_CATEGORIES = [
    "Internship",
    "Job / Part-time",
    "Scholarship",
    "Hackathon",
    "Competition",
    "Webinar",
    "Workshop",
    "Conference",
    "Volunteering",
    "Research",
    "Fellowship",
    "Student Program",
]

EVENT_CATEGORIES = [
    "Technical Webinar",
    "AI/ML Event",
    "Workshop",
    "Hackathon",
    "Career Fair",
    "University Society Event",
    "Conference",
    "Competition",
]

WORK_MODES = ["Remote", "Onsite", "Hybrid"]
COMPENSATION_TYPES = ["Paid", "Unpaid", "Stipend", "Prize / Award", "Funded", "Unknown"]
EXPERIENCE_LEVELS = ["Beginner", "Intermediate", "Advanced", "All Levels"]
SCOPE_TYPES = ["National", "International", "Campus / Local"]
PARTICIPATION_TYPES = ["Individual", "Team", "Individual or Team"]

VERIFICATION_STATUSES = [
    "Unverified",
    "Pending review",
    "Verified",
    "Rejected",
    "Expired",
]

APPLICATION_STATUSES = [
    "Interested",
    "Saved",
    "Preparing",
    "Applied",
    "Assessment",
    "Interview",
    "Accepted",
    "Rejected",
    "Withdrawn",
]

ACTIVE_APPLICATION_STATUSES = {
    "Interested",
    "Saved",
    "Preparing",
    "Applied",
    "Assessment",
    "Interview",
}

SKILL_PROFICIENCY_LEVELS = ["Beginner", "Intermediate", "Advanced", "Expert"]

EXPERIENCE_SECTIONS = [
    "Project",
    "Internship",
    "Volunteering",
    "Leadership",
    "Certification",
    "Competition",
    "Research",
    "Achievement",
]

REPORT_REASONS = [
    "Suspicious opportunity / potential scam",
    "Misleading or inaccurate information",
    "Expired listing still marked open",
    "Organization impersonation",
    "Suspicious or unsafe application link",
    "Upfront fee / payment demanded",
]

DEFAULT_MATCH_WEIGHTS = {
    "skills": 0.35,
    "field": 0.20,
    "interest": 0.20,
    "experience": 0.10,
    "location": 0.10,
    "other": 0.05,
}

SAFETY_NOTICES = [
    "Never pay an upfront fee, registration deposit, or 'training fee' to secure an internship or job.",
    "Never share passwords, OTPs, national ID numbers, or banking credentials on unverified forms.",
    "Verify an organization through its official university or company website before submitting personal documents.",
    "Be cautious of unrealistic salary or stipend promises with vague role descriptions.",
    "Avoid submitting sensitive personal information through unknown shortened or third-party links.",
]

ALLOWED_ACADEMIC_YEARS = [
    "1st Year / Freshman",
    "2nd Year / Sophomore",
    "3rd Year / Junior",
    "4th Year / Senior",
    "Master's Student",
    "PhD / Graduate",
    "Recent Graduate",
    "All Academic Years",
]
