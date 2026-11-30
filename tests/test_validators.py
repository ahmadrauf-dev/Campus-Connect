"""Tests for input validators, date calculations, and ICS generation."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from utils.dates import days_until, deadline_status, generate_ics_calendar, now_utc
from utils.validators import (
    parse_comma_list,
    parse_deadline_input,
    sanitize_text,
    validate_deadline,
    validate_required_text,
    validate_url,
)


def test_validate_url_rules():
    assert validate_url("", required=False) == (True, "")
    ok, _ = validate_url("", required=True)
    assert not ok

    assert validate_url("https://summerofcode.withgoogle.com/", required=True)[0]
    assert validate_url("http://example.org/apply", required=True)[0]
    assert not validate_url("javascript:alert(1)", required=True)[0]
    assert not validate_url("not-a-url", required=True)[0]


def test_validate_required_text_and_sanitize():
    assert sanitize_text("<script>alert(1)</script>Hello ") == "alert(1)Hello"
    assert not validate_required_text("   ", "Title")[0]
    assert not validate_required_text("A", "Title", min_length=2)[0]
    assert validate_required_text("Valid Title", "Title")[0]


def test_validate_deadline():
    future = date.today() + timedelta(days=10)
    past = date.today() - timedelta(days=2)

    assert validate_deadline(future)[0]
    assert not validate_deadline(past, allow_past=False)[0]
    assert validate_deadline(past, allow_past=True)[0]
    assert not validate_deadline("2026/99/99")[0]
    assert parse_deadline_input("2027-01-15") == datetime(2027, 1, 15, 23, 59, 0)


def test_parse_comma_list_deduplicates():
    assert parse_comma_list("Python, SQL, python, , Git ") == ["Python", "SQL", "Git"]


def test_deadline_status_and_ics():
    ref = now_utc()
    assert deadline_status(ref + timedelta(days=2), reference=ref)[1] == "danger"
    assert deadline_status(ref + timedelta(days=6), reference=ref)[1] == "warning"
    assert deadline_status(ref + timedelta(days=20), reference=ref)[1] == "success"
    assert deadline_status(None, is_rolling=True, reference=ref)[0] == "Rolling Deadline"
    assert days_until(ref + timedelta(days=5), reference=ref) == 5

    ics = generate_ics_calendar(
        [{"title": "AI Hackathon", "datetime": ref + timedelta(days=3), "location": "Islamabad"}]
    )
    assert "BEGIN:VCALENDAR" in ics
    assert "SUMMARY:AI Hackathon" in ics
    assert "END:VCALENDAR" in ics
