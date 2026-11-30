"""Streamlit AppTest smoke tests verifying that the shell and all pages render without exceptions."""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from database.seed import seed_demo_data

ROOT = Path(__file__).resolve().parent.parent

ALL_PAGES = [
    "pages/dashboard.py",
    "pages/discover.py",
    "pages/saved.py",
    "pages/application_tracker.py",
    "pages/team_finder.py",
    "pages/events.py",
    "pages/skill_profile.py",
    "pages/portfolio.py",
    "pages/submit_opportunity.py",
    "pages/admin.py",
]


def test_streamlit_main_shell_renders(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_url = f"sqlite:///{tmp_path / 'ui_shell.db'}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    seed_demo_data(db_url)

    at = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=30)
    at.run()
    assert not at.exception


@pytest.mark.parametrize("page_path", ALL_PAGES)
def test_individual_pages_render_without_error(page_path: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_url = f"sqlite:///{tmp_path / 'ui_page.db'}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("ADMIN_PASSWORD", "test-admin-secret")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    seed_demo_data(db_url)

    at = AppTest.from_file(str(ROOT / page_path), default_timeout=30)
    if page_path == "pages/admin.py":
        at.session_state["is_admin_authenticated"] = True
    at.run()
    assert not at.exception


def test_opportunity_detail_view_renders_without_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_url = f"sqlite:///{tmp_path / 'ui_detail.db'}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    seed_demo_data(db_url)

    at = AppTest.from_file(str(ROOT / "pages/discover.py"), default_timeout=30)
    at.session_state["selected_opportunity_id"] = 1
    at.run()
    assert not at.exception

