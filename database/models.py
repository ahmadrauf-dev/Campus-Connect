"""SQLAlchemy ORM models for CampusConnect."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    """Return current UTC datetime (naive UTC for SQLite compatibility)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="student", index=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    profile: Mapped[Optional["StudentProfile"]] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    saved_opportunities: Mapped[list["SavedOpportunity"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    applications: Mapped[list["Application"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    event_bookmarks: Mapped[list["EventBookmark"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    experiences: Mapped[list["Experience"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class StudentProfile(Base):
    __tablename__ = "student_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    university: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    degree: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    major: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    semester: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    academic_year: Mapped[str] = mapped_column(String(60), nullable=False, default="All Academic Years")
    experience_level: Mapped[str] = mapped_column(String(40), nullable=False, default="Beginner")
    preferred_location: Mapped[str] = mapped_column(String(120), nullable=False, default="Any")
    remote_preference: Mapped[str] = mapped_column(String(40), nullable=False, default="Any")
    preferred_compensation: Mapped[str] = mapped_column(String(40), nullable=False, default="Any")
    preferred_categories: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    academic_interests: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    career_interests: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    career_goals: Mapped[str] = mapped_column(Text, nullable=False, default="")
    soft_skills: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    bio: Mapped[str] = mapped_column(Text, nullable=False, default="")
    github_url: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    linkedin_url: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    portfolio_url: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    availability: Mapped[str] = mapped_column(String(80), nullable=False, default="10-15 hrs/week")
    preferred_collaboration_type: Mapped[str] = mapped_column(
        String(80), nullable=False, default="Hackathons & Technical Projects"
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    user: Mapped["User"] = relationship(back_populates="profile")
    student_skills: Mapped[list["StudentSkill"]] = relationship(
        back_populates="student_profile", cascade="all, delete-orphan"
    )
    projects: Mapped[list["Project"]] = relationship(
        back_populates="student_profile", cascade="all, delete-orphan"
    )


class Skill(Base):
    __tablename__ = "skills"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(60), nullable=False, default="Technical")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    student_skills: Mapped[list["StudentSkill"]] = relationship(
        back_populates="skill", cascade="all, delete-orphan"
    )


class StudentSkill(Base):
    __tablename__ = "student_skills"
    __table_args__ = (UniqueConstraint("student_profile_id", "skill_id", name="uq_student_skill"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_profile_id: Mapped[int] = mapped_column(
        ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    skill_id: Mapped[int] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"), nullable=False, index=True)
    proficiency: Mapped[str] = mapped_column(String(40), nullable=False, default="Intermediate")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    student_profile: Mapped["StudentProfile"] = relationship(back_populates="student_skills")
    skill: Mapped["Skill"] = relationship(back_populates="student_skills")


class Opportunity(Base):
    __tablename__ = "opportunities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    organization: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    field_of_study: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    responsibilities: Mapped[str] = mapped_column(Text, nullable=False, default="Not specified")
    eligibility_summary: Mapped[str] = mapped_column(Text, nullable=False, default="Not specified")
    required_qualifications: Mapped[str] = mapped_column(Text, nullable=False, default="Not specified")
    required_academic_years: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    min_semester: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    required_skills: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    preferred_skills: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    benefits: Mapped[str] = mapped_column(Text, nullable=False, default="Not specified")
    compensation_type: Mapped[str] = mapped_column(String(40), nullable=False, default="Unknown")
    compensation_details: Mapped[str] = mapped_column(String(160), nullable=False, default="Not specified")
    location: Mapped[str] = mapped_column(String(140), nullable=False, default="Not specified")
    work_mode: Mapped[str] = mapped_column(String(30), nullable=False, default="Remote", index=True)
    experience_level: Mapped[str] = mapped_column(String(40), nullable=False, default="All Levels", index=True)
    scope: Mapped[str] = mapped_column(String(40), nullable=False, default="National", index=True)
    participation_type: Mapped[str] = mapped_column(String(40), nullable=False, default="Individual")
    deadline: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True, index=True)
    is_rolling: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    original_source: Mapped[str] = mapped_column(String(160), nullable=False, default="Not specified")
    source_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    official_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    application_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    verification_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="Unverified", index=True
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    created_by_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    date_posted: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    last_updated: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    saved_entries: Mapped[list["SavedOpportunity"]] = relationship(
        back_populates="opportunity", cascade="all, delete-orphan"
    )
    applications: Mapped[list["Application"]] = relationship(back_populates="opportunity")
    reports: Mapped[list["Report"]] = relationship(
        back_populates="opportunity", cascade="all, delete-orphan"
    )
    verification_records: Mapped[list["VerificationRecord"]] = relationship(
        back_populates="opportunity", cascade="all, delete-orphan"
    )


class SavedOpportunity(Base):
    __tablename__ = "saved_opportunities"
    __table_args__ = (UniqueConstraint("user_id", "opportunity_id", name="uq_user_saved_opp"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    opportunity_id: Mapped[int] = mapped_column(
        ForeignKey("opportunities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category_tag: Mapped[str] = mapped_column(String(60), nullable=False, default="General")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    user: Mapped["User"] = relationship(back_populates="saved_opportunities")
    opportunity: Mapped["Opportunity"] = relationship(back_populates="saved_entries")


class Application(Base):
    __tablename__ = "applications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    opportunity_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("opportunities.id", ondelete="SET NULL"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    organization: Mapped[str] = mapped_column(String(160), nullable=False)
    opportunity_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="Interested", index=True)
    applied_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    interview_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    follow_up_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    next_action: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    user: Mapped["User"] = relationship(back_populates="applications")
    opportunity: Mapped[Optional["Opportunity"]] = relationship(back_populates="applications")


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    organizer: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    event_datetime: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    end_datetime: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    mode: Mapped[str] = mapped_column(String(30), nullable=False, default="Online")
    location: Mapped[str] = mapped_column(String(180), nullable=False, default="Online")
    registration_deadline: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    registration_link: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="Upcoming")
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    bookmarks: Mapped[list["EventBookmark"]] = relationship(
        back_populates="event", cascade="all, delete-orphan"
    )


class EventBookmark(Base):
    __tablename__ = "event_bookmarks"
    __table_args__ = (UniqueConstraint("user_id", "event_id", name="uq_user_event_bookmark"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True)
    attendance_status: Mapped[str] = mapped_column(String(40), nullable=False, default="Saved")
    added_to_schedule: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    user: Mapped["User"] = relationship(back_populates="event_bookmarks")
    event: Mapped["Event"] = relationship(back_populates="bookmarks")


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_profile_id: Mapped[int] = mapped_column(
        ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    tech_stack: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    role: Mapped[str] = mapped_column(String(100), nullable=False, default="Contributor")
    project_url: Mapped[str] = mapped_column(String(400), nullable=False, default="")
    repo_url: Mapped[str] = mapped_column(String(400), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    student_profile: Mapped["StudentProfile"] = relationship(back_populates="projects")


class CollaborationPost(Base):
    __tablename__ = "collaboration_posts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    author_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    project_name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    required_skills: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    members_needed: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    commitment_level: Mapped[str] = mapped_column(String(80), nullable=False, default="Part-time (8-12 hrs/week)")
    deadline: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    contact_method: Mapped[str] = mapped_column(String(160), nullable=False, default="CampusConnect In-App Request")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Open", index=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)


class CollaborationRequest(Base):
    __tablename__ = "collaboration_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sender_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    recipient_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    collaboration_post_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("collaboration_posts.id", ondelete="CASCADE"), nullable=True
    )
    request_type: Mapped[str] = mapped_column(String(40), nullable=False, default="Teammate Invite")
    proposed_role: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    message: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Pending", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)


class OpportunitySubmission(Base):
    __tablename__ = "opportunity_submissions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    submitted_by_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    opportunity_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("opportunities.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    organization: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(60), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    eligibility_summary: Mapped[str] = mapped_column(Text, nullable=False, default="Not specified")
    required_skills: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    location: Mapped[str] = mapped_column(String(140), nullable=False, default="Not specified")
    work_mode: Mapped[str] = mapped_column(String(30), nullable=False, default="Remote")
    compensation_type: Mapped[str] = mapped_column(String(40), nullable=False, default="Unknown")
    compensation_details: Mapped[str] = mapped_column(String(160), nullable=False, default="Not specified")
    deadline: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    official_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    application_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    source_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    contact_details: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    organizer_info: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="Pending review", index=True)
    reviewer_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    reviewed_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)


class Report(Base):
    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    opportunity_id: Mapped[int] = mapped_column(
        ForeignKey("opportunities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reported_by_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reason: Mapped[str] = mapped_column(String(160), nullable=False)
    details: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Open", index=True)
    resolution_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    resolved_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    opportunity: Mapped["Opportunity"] = relationship(back_populates="reports")


class VerificationRecord(Base):
    __tablename__ = "verification_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    opportunity_id: Mapped[int] = mapped_column(
        ForeignKey("opportunities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    official_source_checked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    organization_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    deadline_checked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    evidence_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    reviewer_name: Mapped[str] = mapped_column(String(100), nullable=False)
    verified_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    opportunity: Mapped["Opportunity"] = relationship(back_populates="verification_records")


class Experience(Base):
    __tablename__ = "experiences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    section: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    organization: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    skills_demonstrated: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    relevant_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    certificate_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    user: Mapped["User"] = relationship(back_populates="experiences")


class NotificationState(Base):
    __tablename__ = "notification_states"
    __table_args__ = (UniqueConstraint("user_id", "notif_key", name="uq_user_notif_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    notif_key: Mapped[str] = mapped_column(String(180), nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_dismissed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)
