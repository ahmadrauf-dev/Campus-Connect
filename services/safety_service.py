"""Trust, verification evidence, and safety warning service."""

from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import urlparse

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from database.models import Opportunity, Report, VerificationRecord, utcnow

_SHORTENER_HOSTS = {"bit.ly", "tinyurl.com", "t.co", "rb.gy", "cutt.ly", "goo.gl"}
_SUSPICIOUS_PHRASES = [
    "onboarding fee",
    "registration fee",
    "refundable fee",
    "security deposit",
    "pay to apply",
    "guaranteed job",
    "no interview",
    "whatsapp only",
    "bank pin",
]


@dataclass
class TrustAssessment:
    """Evidence-based trust status and transparent safety signals."""

    label: str  # Verified | Pending Review | Unverified | Caution / Flagged
    badge_color: str  # green | amber | gray | red
    evidence_summary: str
    warnings: list[str] = field(default_factory=list)
    open_reports_count: int = 0
    last_verified_at: str | None = None
    verified_by: str | None = None


def detect_risk_warnings(opportunity: Opportunity, open_reports_count: int = 0) -> list[str]:
    """Run deterministic safety checks on listing links and text."""
    warnings: list[str] = []
    combined_text = f"{opportunity.title} {opportunity.description} {opportunity.compensation_details}".lower()

    for phrase in _SUSPICIOUS_PHRASES:
        if phrase in combined_text:
            warnings.append(f"Caution: Listing text mentions '{phrase}'. Legitimate student roles do not require applicant fees.")
            break

    for url_field, label in [
        (opportunity.application_url, "Application URL"),
        (opportunity.source_url, "Source URL"),
    ]:
        if url_field:
            parsed = urlparse(url_field)
            host = (parsed.netloc or "").lower()
            if any(short in host for short in _SHORTENER_HOSTS):
                warnings.append(f"Caution: {label} uses a shortened URL ({host}), hiding the final destination.")
            if parsed.scheme == "http":
                warnings.append(f"Caution: {label} uses unencrypted http:// instead of https://.")

    if not (opportunity.official_url or "").strip():
        warnings.append("No official organization website URL is provided.")

    if open_reports_count > 0:
        warnings.append(
            f"Community alert: {open_reports_count} open safety/accuracy report(s) are under moderator review."
        )

    return warnings


def assess_opportunity_trust(session: Session, opportunity: Opportunity) -> TrustAssessment:
    """Compute listing trust indicator strictly from verification records, reports, and risk checks."""
    open_reports = session.scalar(
        select(func.count(Report.id)).where(
            Report.opportunity_id == opportunity.id,
            Report.status.in_(["Open", "Under Review"]),
        )
    ) or 0

    latest_record = session.scalar(
        select(VerificationRecord)
        .where(VerificationRecord.opportunity_id == opportunity.id)
        .order_by(VerificationRecord.verified_at.desc())
        .limit(1)
    )

    warnings = detect_risk_warnings(opportunity, open_reports_count=open_reports)

    if open_reports > 0 or any("mentions '" in w or "shortened URL" in w for w in warnings):
        return TrustAssessment(
            label="Caution / Flagged",
            badge_color="red",
            evidence_summary="Safety warnings or open community reports detected. Review carefully before applying.",
            warnings=warnings,
            open_reports_count=open_reports,
        )

    if (
        opportunity.verification_status == "Verified"
        and latest_record is not None
        and latest_record.official_source_checked
        and latest_record.organization_verified
        and latest_record.deadline_checked
    ):
        return TrustAssessment(
            label="Verified",
            badge_color="green",
            evidence_summary=(
                f"Checked by {latest_record.reviewer_name} "
                f"(official source, organization identity, and deadline confirmed)."
            ),
            warnings=warnings,
            open_reports_count=open_reports,
            last_verified_at=latest_record.verified_at.strftime("%b %d, %Y"),
            verified_by=latest_record.reviewer_name,
        )

    if opportunity.verification_status == "Pending review":
        return TrustAssessment(
            label="Pending Review",
            badge_color="amber",
            evidence_summary="Awaiting moderator verification of official source, organization, and deadline.",
            warnings=warnings,
            open_reports_count=open_reports,
        )

    if opportunity.verification_status in {"Rejected", "Expired"}:
        return TrustAssessment(
            label=opportunity.verification_status,
            badge_color="red",
            evidence_summary=f"Listing status is {opportunity.verification_status}.",
            warnings=warnings,
            open_reports_count=open_reports,
        )

    return TrustAssessment(
        label="Unverified",
        badge_color="gray",
        evidence_summary="Not yet verified by a moderator. Confirm details via the official organization website.",
        warnings=warnings,
        open_reports_count=open_reports,
    )


def submit_report(
    session: Session,
    opportunity_id: int,
    user_id: int,
    reason: str,
    details: str,
) -> Report:
    """Persist a user safety/accuracy report."""
    report = Report(
        opportunity_id=opportunity_id,
        reported_by_user_id=user_id,
        reason=reason.strip(),
        details=details.strip(),
        status="Open",
        created_at=utcnow(),
    )
    session.add(report)
    session.flush()
    return report
