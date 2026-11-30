"""Input validation and sanitization helpers."""

from __future__ import annotations

import re
from datetime import date, datetime, timezone
from urllib.parse import urlparse


_TAG_RE = re.compile(r"<[^>]+>")


def sanitize_text(value: str | None) -> str:
    """Strip unsafe angle-bracket tags and normalize outer whitespace."""
    if not value:
        return ""
    cleaned = _TAG_RE.sub("", str(value))
    return cleaned.strip()


def validate_required_text(value: str | None, field_name: str, min_length: int = 2) -> tuple[bool, str]:
    """Validate that a required text field is non-empty and meets minimum length."""
    cleaned = sanitize_text(value)
    if not cleaned:
        return False, f"{field_name} is required."
    if len(cleaned) < min_length:
        return False, f"{field_name} must be at least {min_length} characters."
    return True, ""


def validate_url(url: str | None, field_name: str = "URL", required: bool = False) -> tuple[bool, str]:
    """Validate that an optional or required URL uses http(s) and has a valid host."""
    raw = (url or "").strip()
    if not raw:
        if required:
            return False, f"{field_name} is required."
        return True, ""

    parsed = urlparse(raw)
    if parsed.scheme not in {"http", "https"}:
        return False, f"{field_name} must start with http:// or https://."
    if not parsed.netloc or "." not in parsed.netloc and "localhost" not in parsed.netloc:
        return False, f"{field_name} must contain a valid domain name."
    return True, ""


def parse_deadline_input(value: date | datetime | str | None) -> datetime | None:
    """Parse a date, datetime, or ISO string into a naive UTC-compatible end-of-day datetime."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.replace(tzinfo=None)
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day, 23, 59, 0)
    raw = str(value).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(raw, fmt)
            if fmt == "%Y-%m-%d":
                return dt.replace(hour=23, minute=59, second=0)
            return dt
        except ValueError:
            continue
    return None


def validate_deadline(
    value: date | datetime | str | None,
    allow_past: bool = False,
    required: bool = False,
) -> tuple[bool, str]:
    """Validate deadline format and ensure it has not already expired unless allowed."""
    if value is None or str(value).strip() == "":
        if required:
            return False, "Application deadline is required."
        return True, ""

    parsed = parse_deadline_input(value)
    if parsed is None:
        return False, "Invalid deadline format. Use YYYY-MM-DD."

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if not allow_past and parsed < now:
        return False, "Deadline cannot be in the past."
    return True, ""


def parse_comma_list(raw: str | list[str] | None) -> list[str]:
    """Parse comma-separated input into a deduplicated list preserving order."""
    if raw is None:
        return []
    items = raw if isinstance(raw, list) else str(raw).split(",")
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        cleaned = sanitize_text(item)
        if not cleaned:
            continue
        key = cleaned.lower()
        if key not in seen:
            seen.add(key)
            result.append(cleaned)
    return result
