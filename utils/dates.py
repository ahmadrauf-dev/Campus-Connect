"""Date, deadline calculation, and ICS calendar export helpers."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Iterable


def now_utc() -> datetime:
    """Return current naive UTC datetime."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def days_until(target: datetime | date | None, reference: datetime | None = None) -> int | None:
    """Calculate whole calendar days remaining until target date/datetime."""
    if target is None:
        return None
    ref_date = (reference or now_utc()).date()
    target_date = target.date() if isinstance(target, datetime) else target
    return (target_date - ref_date).days


def deadline_status(
    deadline: datetime | None,
    is_rolling: bool = False,
    reference: datetime | None = None,
) -> tuple[str, str]:
    """Return a human-readable deadline label and severity ('danger', 'warning', 'success', 'info', 'muted')."""
    if is_rolling and deadline is None:
        return "Rolling Deadline", "info"
    if deadline is None:
        return "Not specified", "muted"

    remaining = days_until(deadline, reference=reference)
    assert remaining is not None
    if remaining < 0:
        return "Expired", "danger"
    if remaining == 0:
        return "Closes Today", "danger"
    if remaining <= 3:
        return f"Urgent ({remaining}d left)", "danger"
    if remaining <= 7:
        return f"Closing Soon ({remaining}d left)", "warning"
    return f"Open ({remaining}d left)", "success"


def format_date(val: datetime | date | None) -> str:
    """Format a date or datetime nicely, or return 'Not specified'."""
    if val is None:
        return "Not specified"
    return val.strftime("%b %d, %Y")


def format_datetime(val: datetime | None) -> str:
    """Format a datetime nicely, or return 'Not specified'."""
    if val is None:
        return "Not specified"
    return val.strftime("%b %d, %Y · %I:%M %p")


def _ics_escape(text: str) -> str:
    return (
        str(text or "")
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


def generate_ics_calendar(items: Iterable[dict], calendar_name: str = "CampusConnect Deadlines") -> str:
    """Generate RFC 5545 ICS calendar text for deadlines and events."""
    stamp = now_utc().strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//CampusConnect//Student Opportunity Tracker//EN",
        f"X-WR-CALNAME:{_ics_escape(calendar_name)}",
    ]

    for idx, item in enumerate(items):
        dt = item.get("datetime")
        if dt is None:
            continue
        if isinstance(dt, date) and not isinstance(dt, datetime):
            dt_start = dt.strftime("%Y%m%d")
            dt_line = f"DTSTART;VALUE=DATE:{dt_start}"
        else:
            dt_line = f"DTSTART:{dt.strftime('%Y%m%dT%H%M%SZ')}"

        uid = item.get("uid", f"campusconnect-{idx}-{stamp}@campusconnect.local")
        summary = _ics_escape(item.get("title", "CampusConnect Item"))
        desc = _ics_escape(item.get("description", ""))
        loc = _ics_escape(item.get("location", ""))

        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{uid}",
                f"DTSTAMP:{stamp}",
                dt_line,
                f"SUMMARY:{summary}",
                f"DESCRIPTION:{desc}",
                f"LOCATION:{loc}",
                "END:VEVENT",
            ]
        )

    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"
