# CampusConnect

**Tagline:** *Your campus. Your opportunities. Your future.*

CampusConnect is a centralized university student opportunity intelligence, application tracking, and collaboration platform built with Python, Streamlit, SQLAlchemy, and SQLite (with PostgreSQL/Supabase upgrade support).

---

## Problem Statement

University students discover internships, scholarships, hackathons, research openings, workshops, and volunteering roles across fragmented WhatsApp groups, LinkedIn posts, society pages, and campus notice boards. Because listings are scattered and unstructured, students:
- Miss approaching deadlines.
- Struggle to evaluate whether they meet mandatory eligibility criteria.
- Cannot easily tell verified opportunities from unverified or suspicious postings.
- Have difficulty finding teammates with complementary skills for hackathons and projects.

CampusConnect solves this by combining structured opportunity discovery, an explainable **Opportunity Fit Engine**, evidence-based trust indicators, application tracking, and teammate matching in one unified workspace.

---

## Target Users

- **Undergraduate & Graduate Students:** Discovering relevant opportunities, checking eligibility, tracking applications, building portfolios, and finding hackathon/project teammates.
- **Student Societies & Organizers:** Submitting campus workshops, competitions, and events into a moderated review queue.
- **Campus / Platform Moderators (Admins):** Auditing submitted listings with source evidence, handling safety reports, and monitoring platform analytics.

---

## Core Features

1. **Personalized Home Dashboard:** Real-time database metrics, *Recommended for You*, *Deadline Watch* (closing within 10 days), recently added listings, and application progress charts.
2. **Opportunity Discovery & Detail View:** Search and filter across 12 categories, fields of study, required skills, work mode, compensation, experience level, academic year, deadline window, verification status, scope, and participation type. Includes natural-language smart search, shareable summaries, official links, and safety reporting.
3. **Smart Opportunity Matching (Opportunity Fit Engine):** Deterministic, configurable scoring across Skills (35%), Field/Degree (20%), Interests/Category (20%), Experience Level (10%), Location (10%), and Other Preferences (5%). Evaluates mandatory eligibility **separately** so high skill overlap never overrides failed semester or academic-year requirements.
4. **Saved Opportunities:** Bookmark listings with personal tags, notes, deadline status, and one-click move to Application Tracker.
5. **Application Tracker:** 9-stage pipeline (`Interested` → `Saved` → `Preparing` → `Applied` → `Assessment` → `Interview` → `Accepted` / `Rejected` / `Withdrawn`), Kanban overview, timeline chart, follow-up/interview reminders, CSV export, and `.ics` calendar export.
6. **Team Finder & Recruitment Board:** Browse demo student profiles (with private emails hidden by default), filter by skills/university/semester/interests, use **Find My Teammate** complementary skill matching, publish recruitment posts, and manage incoming/outgoing collaboration requests.
7. **Events & Campus Activities:** Filter webinars, workshops, career fairs, and society events; track attendance intentions; build a personal schedule; and export `.ics` calendar files.
8. **Skills & Student Profile:** Manage academic details, skill proficiency levels, learning recommendations (clearly separated from mandatory requirements), showcase projects, and profile completion progress.
9. **Experience Portfolio:** Record projects, internships, leadership, certifications, competitions, and research; preview a public-style portfolio; and export to **PDF** or **CSV** (clearly labeled as self-reported).
10. **Community Submission, Admin Moderation & Trust/Safety:** Submit listings to a `Pending review` queue (never auto-verified), report suspicious listings, run an evidence-based verification checklist (`VerificationRecord`), and monitor live Plotly analytics.
11. **Optional Gemini AI Insights:** When `GEMINI_API_KEY` is provided, generates match explanations, opportunity summaries, preparation checklists, natural-language query parsing, and resume-to-opportunity comparisons (PDF/DOCX). When no API key is configured, all features fall back cleanly to deterministic Python rules.

---

## Architecture & Tech Stack

- **Frontend / App Framework:** Streamlit (`st.Page` + `st.navigation`, `st.cache_resource`)
- **Database & ORM:** SQLAlchemy 2.x with SQLite (`data/campusconnect.db`) or PostgreSQL/Supabase via `DATABASE_URL`
- **Data & Visualization:** Pandas, Plotly Express
- **Document & PDF Processing:** PyMuPDF (`fitz`), `python-docx`, `fpdf2`
- **Optional AI Provider:** Google Gemini API (`google-genai` SDK)
- **Configuration & Testing:** `python-dotenv`, Streamlit secrets, `pytest`

### Folder Structure

```text
Campus-connect/
├── streamlit_app.py              # Main multipage entry point
├── config.py                     # Environment, secrets, constants, match weights
├── requirements.txt
├── .env.example
├── .streamlit/config.toml        # Light theme defaults & server settings
├── data/
│   ├── demo_opportunities.json   # 17 clearly labeled demo/sample opportunities
│   └── demo_students.json        # 5 demo student profiles with skills & projects
├── database/
│   ├── db.py                     # Engine, SQLite FK pragma, session_scope, init_db
│   ├── models.py                 # 17 SQLAlchemy ORM tables
│   └── seed.py                   # Idempotent demo seeder
├── services/
│   ├── opportunity_service.py    # CRUD, filtering, duplicate checks, analytics
│   ├── matching_service.py       # Deterministic Opportunity Fit Engine & teammate matcher
│   ├── recommendation_service.py # Ranked recommendations & skill-gap suggestions
│   ├── deadline_service.py       # Deadline Watch & persisted in-app notifications
│   ├── safety_service.py         # Evidence-based trust indicators & safety reports
│   └── ai_service.py             # Optional Gemini integration + deterministic fallbacks
├── components/
│   ├── navigation.py             # Sidebar workspace switcher, theme toggle, notifications
│   ├── opportunity_card.py       # Opportunity cards & full Detail View
│   ├── metrics.py                # KPI rows & Plotly charts
│   └── filters.py                # Smart search & 14-attribute discovery filters
├── pages/
│   ├── dashboard.py
│   ├── discover.py
│   ├── saved.py
│   ├── application_tracker.py
│   ├── team_finder.py
│   ├── events.py
│   ├── skill_profile.py
│   ├── portfolio.py
│   ├── submit_opportunity.py
│   └── admin.py
├── utils/
│   ├── validators.py             # URL, deadline, text validation & sanitization
│   ├── dates.py                  # Date math, deadline severity, ICS generator
│   └── formatters.py             # Profile completeness, resume text extraction, PDF export
└── tests/
    ├── test_database.py
    ├── test_matching.py
    └── test_validators.py
```

---

## Installation & Running Locally

### 1. Clone and create a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure environment variables (optional)

Copy `.env.example` to `.env`:

```bash
cp .env.example .env
```

Available variables:
- `GEMINI_API_KEY` *(optional)* — enables Gemini AI explanations, summarization, checklist generation, and AI resume feedback. Without it, CampusConnect runs 100% deterministically.
- `GEMINI_MODEL` *(optional)* — defaults to `gemini-2.5-flash`.
- `ADMIN_USERNAME` *(optional)* — defaults to `admin`.
- `ADMIN_PASSWORD` *(recommended for Admin Moderation)* — password required to unlock the **Admin & Moderation** page. Never committed in source code.
- `DATABASE_URL` *(optional)* — defaults to local SQLite (`data/campusconnect.db`). Set a PostgreSQL/Supabase connection URI to use managed Postgres.

### 3. Run the application

```bash
streamlit run streamlit_app.py
```

### 4. Run tests

```bash
pytest -v
```

---

## Demo Account Instructions

CampusConnect launches directly into **Demo Mode** without requiring registration:
- Use the **Active Student Workspace** selector in the sidebar to switch between 5 clearly labeled demo student profiles (e.g., *Ayesha Khan*, *Bilal Ahmed*, *Sara Malik*, *Hamza Tariq*, *Zainab Raza*).
- All seeded listings are clearly labeled as demo/sample data (plus two official open-source program references linking to their real websites).
- To test **Admin & Moderation**, set `ADMIN_PASSWORD` in `.env` (or Streamlit secrets) and sign in via the sidebar *Admin / Moderator Access* panel or the *Admin & Moderation* page.

---

## Deployment on Streamlit Community Cloud

1. Push this repository to GitHub (ensure `.env` and `.streamlit/secrets.toml` remain gitignored).
2. Create a new app in [Streamlit Community Cloud](https://share.streamlit.io/) pointing to `streamlit_app.py`.
3. Add secrets in **App Settings → Secrets**:
   ```toml
   ADMIN_USERNAME = "admin"
   ADMIN_PASSWORD = "your-strong-moderator-password"
   # Optional:
   GEMINI_API_KEY = "your-gemini-api-key"
   DATABASE_URL = "postgresql+psycopg2://user:password@host:5432/postgres"
   ```
4. Deploy and verify the app boots cleanly.

---

## Database Notes & Limitations

- **SQLite Prototype Limitation:** Local SQLite (`data/campusconnect.db`) is ideal for local development, demos, and single-container hackathon judging, but **is not suitable for concurrent multi-user production traffic on ephemeral cloud filesystems** (ephemeral container restarts wipe local SQLite files).
- **Upgrade Path:** Set `DATABASE_URL` to a managed PostgreSQL / Supabase instance; SQLAlchemy models and session management automatically use the configured database URL.
- **No Real-Time Chat / Email:** Collaboration uses persistent in-app requests (`collaboration_requests`); real-time WebSocket chat and outbound SMTP notifications are out of scope for the hackathon prototype.
- **Verification Integrity:** Student-submitted opportunities enter `Pending review` and cannot become `Verified` without an admin confirming source URL, organization identity, and deadline in a `VerificationRecord`. Self-reported portfolio entries and certificates are never marked independently verified.

---

## Screenshots

*(Add screenshots of your running local/deployed app here before final submission: Home Dashboard, Discovery & Fit Engine, Application Tracker, Team Finder, and Admin Analytics.)*

---

## Future Roadmap

- University SSO (`.edu.pk`) authentication and email verification.
- Managed PostgreSQL + Alembic schema migrations.
- Real-time team chat rooms and email/push deadline reminders.
- Direct organization partner portal for verified university placement offices.
