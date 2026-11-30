"""Deadline watch and in-app notification service."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from database.models import (
    Application,
    CollaborationRequest,
    Event,
    EventBookmark,
    NotificationState,
    Opportunity,
    OpportunitySubmission,
    SavedOpportunity,
)
from utils.dates import days_until, now_utc


@dataclass
class NotificationItem:
    """In-app notification derived from live database state + persisted read/dismiss flags."""

    notif_key: str
    title: str
    message: str
    category: str
    priority: str  # High | Medium | Normal
    due_at: datetime | None
    is_read: bool = False
    is_dismissed: bool = False


def get_deadline_watch_opportunities(
    session: Session,
    within_days: int = 10,
    limit: int = 6,
) -> list[Opportunity]:
    """Return active opportunities whose deadline is within `within_days` from today."""
    now = now_utc()
    opps = session.scalars(
        select(Opportunity)
        .where(Opportunity.is_active.is_(True), Opportunity.deadline.is_not(None))
        .order_by(Opportunity.deadline.asc())
    ).all()

    upcoming: list[Opportunity] = []
    for opp in opps:
        rem = days_until(opp.deadline, reference=now)
        if rem is not None and 0 <= rem <= within_days:
            upcoming.append(opp)
    return upcoming[:limit]


def build_user_notifications(
    session: Session,
    user_id: int,
    include_dismissed: bool = False,
) -> list[NotificationItem]:
    """Generate real notifications from saved deadlines, follow-ups, requests, submissions, and events."""
    now = now_utc()
    state_rows = session.scalars(
        select(NotificationState).where(NotificationState.user_id == user_id)
    ).all()
    states = {s.notif_key: s for s in state_rows}

    items: list[NotificationItem] = []

    # 1. Saved opportunities closing within 7 days
    saved_rows = session.scalars(
        select(SavedOpportunity)
        .options(selectinload(SavedOpportunity.opportunity))
        .where(SavedOpportunity.user_id == user_id)
    ).all()
    for saved in saved_rows:
        opp = saved.opportunity
        if not opp or not opp.deadline or not opp.is_active:
            continue
        rem = days_until(opp.deadline, reference=now)
        if rem is not None and 0 <= rem <= 7:
            key = f"saved_deadline_{opp.id}"
            prio = "High" if rem <= 2 else "Medium"
            items.append(
                NotificationItem(
                    notif_key=key,
                    title=f"Saved deadline approaching: {opp.title}",
                    message=f"{opp.organization} closes in {rem} day(s).",
                    category="Deadline",
                    priority=prio,
                    due_at=opp.deadline,
                )
            )

    # 2. Application follow-up & interview dates
    apps = session.scalars(select(Application).where(Application.user_id == user_id)).all()
    for app in apps:
        if app.follow_up_date:
            rem = days_until(app.follow_up_date, reference=now)
            if rem is not None and 0 <= rem <= 5:
                key = f"app_followup_{app.id}_{app.follow_up_date.isoformat()}"
                items.append(
                    NotificationItem(
                        notif_key=key,
                        title=f"Follow-up due: {app.title}",
                        message=f"Follow up with {app.organization} ({'today' if rem == 0 else f'in {rem}d'}).",
                        category="Application",
                        priority="High" if rem <= 1 else "Medium",
                        due_at=datetime.combine(app.follow_up_date, datetime.min.time()),
                    )
                )
        if app.interview_date:
            rem = days_until(app.interview_date, reference=now)
            if rem is not None and 0 <= rem <= 7:
                key = f"app_interview_{app.id}_{app.interview_date.isoformat()}"
                items.append(
                    NotificationItem(
                        notif_key=key,
                        title=f"Upcoming interview: {app.title}",
                        message=f"Interview with {app.organization} in {rem} day(s).",
                        category="Interview",
                        priority="High",
                        due_at=datetime.combine(app.interview_date, datetime.min.time()),
                    )
                )

    # 3. Pending incoming collaboration requests
    pending_reqs = session.scalars(
        select(CollaborationRequest).where(
            CollaborationRequest.recipient_user_id == user_id,
            CollaborationRequest.status == "Pending",
        )
    ).all()
    for req in pending_reqs:
        key = f"collab_req_{req.id}"
        items.append(
            NotificationItem(
                notif_key=key,
                title=f"Collaboration request ({req.request_type})",
                message=f"Role: {req.proposed_role or 'Teammate'} — {req.message[:90]}",
                category="Team Finder",
                priority="Medium",
                due_at=req.created_at,
            )
        )

    # 4. Opportunity submission moderation updates
    subs = session.scalars(
        select(OpportunitySubmission).where(
            OpportunitySubmission.submitted_by_user_id == user_id,
            OpportunitySubmission.status.in_(["Approved", "Rejected"]),
        )
    ).all()
    for sub in subs:
        key = f"sub_status_{sub.id}_{sub.status}"
        items.append(
            NotificationItem(
                notif_key=key,
                title=f"Submission {sub.status}: {sub.title}",
                message=sub.reviewer_notes or f"Your submission was marked {sub.status}.",
                category="Moderation",
                priority="Normal",
                due_at=sub.reviewed_at or sub.created_at,
            )
        )

    # 5. Bookmarked events within 5 days
    bookmarks = session.scalars(
        select(EventBookmark)
        .options(selectinload(EventBookmark.event))
        .where(EventBookmark.user_id == user_id)
    ).all()
    for bm in bookmarks:
        ev = bm.event
        if not ev:
            continue
        rem = days_until(ev.event_datetime, reference=now)
        if rem is not None and 0 <= rem <= 5:
            key = f"event_soon_{ev.id}"
            items.append(
                NotificationItem(
                    notif_key=key,
                    title=f"Upcoming event: {ev.title}",
                    message=f"{ev.organizer} · {ev.location} ({'today' if rem == 0 else f'in {rem}d'}).",
                    category="Event",
                    priority="Medium" if rem <= 2 else "Normal",
                    due_at=ev.event_datetime,
                )
            )

    # Apply persisted read/dismissed flags
    visible: list[NotificationItem] = []
    for item in items:
        st_row = states.get(item.notif_key)
        if st_row:
            item.is_read = st_row.is_read
            item.is_dismissed = st_row.is_dismissed
        if include_dismissed or not item.is_dismissed:
            visible.append(item)

    prio_rank = {"High": 0, "Medium": 1, "Normal": 2}
    visible.sort(key=lambda x: (x.is_read, prio_rank.get(x.priority, 2)))
    return visible


def set_notification_state(
    session: Session,
    user_id: int,
    notif_key: str,
    *,
    is_read: bool | None = None,
    is_dismissed: bool | None = None,
) -> NotificationState:
    """Persist read or dismissed state for a computed notification."""
    state = session.scalar(
        select(NotificationState).where(
            NotificationState.user_id == user_id,
            NotificationState.notif_key == notif_key,
        )
    )
    if not state:
        state = NotificationState(user_id=user_id, notif_key=notif_key)
        session.add(state)

    if is_read is not None:
        state.is_read = is_read
    if is_dismissed is not None:
        state.is_dismissed = is_dismissed
    session.flush()
    return state
