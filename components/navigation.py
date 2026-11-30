"""Navigation, session state, theme styling, and notification center for CampusConnect."""

from __future__ import annotations

import hmac
from typing import Any

import streamlit as st
from sqlalchemy import select

from config import APP_NAME, APP_TAGLINE, get_admin_credentials
from database.db import init_db
from database.models import StudentProfile, User
from database.seed import seed_demo_data
from services.ai_service import is_ai_configured
from services.deadline_service import build_user_notifications, set_notification_state
from utils.dates import format_date


@st.cache_resource
def bootstrap_database() -> bool:
    """Initialize database tables and seed demo data once per server process."""
    init_db()
    seed_demo_data()
    return True


def apply_design_system(dark_mode: bool = False) -> None:
    """Apply selective custom CSS for a clean SaaS visual system."""
    if dark_mode:
        bg = "#0B1120"
        surface = "#111827"
        surface_alt = "#1E293B"
        text = "#F1F5F9"
        muted = "#94A3B8"
        border = "#334155"
        primary = "#3B82F6"
        navy_header = "#0F172A"
    else:
        bg = "#F8FAFC"
        surface = "#FFFFFF"
        surface_alt = "#F1F5F9"
        text = "#0F172A"
        muted = "#475569"
        border = "#E2E8F0"
        primary = "#1E3A8A"
        navy_header = "#0F172A"

    st.markdown(
        f"""
        <style>
        .stApp {{
            background-color: {bg};
            color: {text};
        }}
        .cc-hero {{
            background: linear-gradient(135deg, {navy_header} 0%, #1E3A8A 65%, #312E81 100%);
            color: #FFFFFF;
            padding: 1.25rem 1.5rem;
            border-radius: 14px;
            margin-bottom: 1rem;
            box-shadow: 0 4px 16px rgba(15, 23, 42, 0.12);
        }}
        .cc-hero h2 {{
            margin: 0 0 0.25rem 0;
            font-size: 1.45rem;
            font-weight: 700;
            color: #FFFFFF;
        }}
        .cc-hero p {{
            margin: 0;
            font-size: 0.92rem;
            color: #CBD5E1;
        }}
        .cc-card {{
            background: {surface};
            border: 1px solid {border};
            border-radius: 12px;
            padding: 1rem 1.15rem;
            margin-bottom: 0.75rem;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05);
        }}
        .cc-card-title {{
            font-size: 1.04rem;
            font-weight: 700;
            color: {text};
            margin-bottom: 0.15rem;
        }}
        .cc-card-sub {{
            font-size: 0.86rem;
            color: {muted};
            margin-bottom: 0.55rem;
        }}
        .cc-badge {{
            display: inline-block;
            padding: 0.18rem 0.55rem;
            border-radius: 999px;
            font-size: 0.74rem;
            font-weight: 600;
            margin-right: 0.35rem;
            margin-bottom: 0.25rem;
            border: 1px solid transparent;
        }}
        .cc-badge-blue {{ background: rgba(37, 99, 235, 0.12); color: {primary}; border-color: rgba(37, 99, 235, 0.25); }}
        .cc-badge-green {{ background: rgba(22, 163, 74, 0.14); color: #15803D; border-color: rgba(22, 163, 74, 0.28); }}
        .cc-badge-amber {{ background: rgba(217, 119, 6, 0.15); color: #B45309; border-color: rgba(217, 119, 6, 0.3); }}
        .cc-badge-red {{ background: rgba(220, 38, 38, 0.14); color: #B91C1C; border-color: rgba(220, 38, 38, 0.28); }}
        .cc-badge-gray {{ background: {surface_alt}; color: {muted}; border-color: {border}; }}
        .cc-chip {{
            display: inline-block;
            background: {surface_alt};
            color: {text};
            border: 1px solid {border};
            border-radius: 6px;
            padding: 0.14rem 0.48rem;
            font-size: 0.76rem;
            margin-right: 0.3rem;
            margin-bottom: 0.25rem;
        }}
        .cc-safety-box {{
            background: rgba(217, 119, 6, 0.08);
            border: 1px solid rgba(217, 119, 6, 0.35);
            border-radius: 10px;
            padding: 0.85rem 1rem;
            margin: 0.6rem 0;
        }}
        .cc-kpi-box {{
            background: {surface};
            border: 1px solid {border};
            border-radius: 12px;
            padding: 0.8rem 1rem;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def ensure_session_defaults(session) -> int:
    """Initialize session state keys and return active user_id."""
    if "dark_mode" not in st.session_state:
        st.session_state["dark_mode"] = False
    if "is_admin_authenticated" not in st.session_state:
        st.session_state["is_admin_authenticated"] = False
    if "selected_opportunity_id" not in st.session_state:
        st.session_state["selected_opportunity_id"] = None
    if "use_ai_assist" not in st.session_state:
        st.session_state["use_ai_assist"] = is_ai_configured()

    students = list(
        session.scalars(select(User).where(User.role == "student").order_by(User.id.asc())).all()
    )
    if not students:
        raise RuntimeError("No student accounts available in database.")

    valid_ids = {s.id for s in students}
    if "active_user_id" not in st.session_state or st.session_state["active_user_id"] not in valid_ids:
        st.session_state["active_user_id"] = students[0].id

    return int(st.session_state["active_user_id"])


def render_sidebar_controls(session) -> tuple[int, User]:
    """Render sidebar account switcher, theme toggle, notifications, and admin access."""
    active_user_id = ensure_session_defaults(session)

    with st.sidebar:
        st.markdown(f"### {APP_NAME}")
        st.caption(APP_TAGLINE)

        students = list(
            session.scalars(select(User).where(User.role == "student").order_by(User.id.asc())).all()
        )
        student_labels = {}
        for u in students:
            prof = session.scalar(select(StudentProfile).where(StudentProfile.user_id == u.id))
            uni_short = prof.university.split("(")[0].strip() if prof and prof.university else "Student"
            demo_tag = " [Demo]" if u.is_demo else ""
            student_labels[u.id] = f"{u.display_name.replace(' (Demo)', '')} · {uni_short}{demo_tag}"

        selected_uid = st.selectbox(
            "Active Student Workspace",
            options=[u.id for u in students],
            index=[u.id for u in students].index(active_user_id),
            format_func=lambda uid: student_labels.get(uid, f"User #{uid}"),
            key="sidebar_student_selector",
            help="Switch between clearly labeled demo student accounts or use your edited profile.",
        )
        if selected_uid != active_user_id:
            st.session_state["active_user_id"] = selected_uid
            st.session_state["selected_opportunity_id"] = None
            st.rerun()

        active_user = next(u for u in students if u.id == selected_uid)

        # In-app Notifications Summary
        notifications = build_user_notifications(session, active_user.id)
        unread_count = sum(1 for n in notifications if not n.is_read)
        with st.expander(f"Notifications ({unread_count} unread)", expanded=False):
            if not notifications:
                st.caption("No active deadline or collaboration alerts.")
            else:
                for notif in notifications[:6]:
                    badge = "URGENT" if notif.priority == "High" else notif.priority.upper()
                    read_label = "" if notif.is_read else "NEW · "
                    st.markdown(f"**{read_label}[{badge}] {notif.title}**")
                    st.caption(f"{notif.message} ({format_date(notif.due_at)})")
                    c1, c2 = st.columns(2)
                    with c1:
                        if not notif.is_read and st.button(
                            "Mark read", key=f"notif_read_{notif.notif_key}", use_container_width=True
                        ):
                            set_notification_state(session, active_user.id, notif.notif_key, is_read=True)
                            session.commit()
                            st.rerun()
                    with c2:
                        if st.button(
                            "Dismiss", key=f"notif_dismiss_{notif.notif_key}", use_container_width=True
                        ):
                            set_notification_state(session, active_user.id, notif.notif_key, is_dismissed=True)
                            session.commit()
                            st.rerun()
                    st.divider()

        st.divider()

        # AI & Theme settings
        ai_available = is_ai_configured()
        if ai_available:
            st.session_state["use_ai_assist"] = st.toggle(
                "Gemini AI Insights",
                value=st.session_state.get("use_ai_assist", True),
                key="sidebar_ai_toggle",
            )
            st.caption("Status: Gemini API connected")
        else:
            st.session_state["use_ai_assist"] = False
            st.caption("AI Mode: Deterministic Rules (no GEMINI_API_KEY set)")

        dark = st.toggle(
            "Dark Theme",
            value=st.session_state.get("dark_mode", False),
            key="sidebar_dark_toggle",
        )
        if dark != st.session_state.get("dark_mode", False):
            st.session_state["dark_mode"] = dark
            st.rerun()

        # Admin Role Gate (never exposes password in source code)
        with st.expander("Admin / Moderator Access", expanded=False):
            expected_user, expected_pass = get_admin_credentials()
            if st.session_state.get("is_admin_authenticated"):
                st.success(f"Signed in as moderator ({expected_user})")
                if st.button("Sign Out of Admin", key="sidebar_admin_logout", use_container_width=True):
                    st.session_state["is_admin_authenticated"] = False
                    st.rerun()
            elif not expected_pass:
                st.info(
                    "Admin password is not configured. Set `ADMIN_PASSWORD` in `.env` or `.streamlit/secrets.toml` to unlock Admin & Moderation."
                )
            else:
                with st.form("sidebar_admin_login_form", clear_on_submit=True):
                    in_user = st.text_input("Username", value=expected_user, key="admin_login_user")
                    in_pass = st.text_input("Password", type="password", key="admin_login_pass")
                    submitted = st.form_submit_button("Sign In", use_container_width=True)
                    if submitted:
                        user_ok = hmac.compare_digest(in_user.strip(), expected_user)
                        pass_ok = hmac.compare_digest(in_pass, expected_pass)
                        if user_ok and pass_ok:
                            st.session_state["is_admin_authenticated"] = True
                            st.success("Admin access granted.")
                            st.rerun()
                        else:
                            st.error("Invalid moderator credentials.")

        st.caption("Demo Mode · Local SQLite Prototype")

    return active_user.id, active_user
