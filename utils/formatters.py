"""Formatting, profile completeness, resume extraction, and PDF export helpers."""

from __future__ import annotations

import io
from html import escape
from typing import Any

from database.models import StudentProfile


def display_or_not_specified(value: str | None) -> str:
    """Return stripped text or 'Not specified' when empty."""
    cleaned = (value or "").strip()
    return cleaned if cleaned else "Not specified"


def safe_html_text(value: str | None) -> str:
    """Escape text before placing inside controlled HTML badges/cards."""
    return escape(str(value or ""))


def calculate_profile_completion(
    profile: StudentProfile | None,
    skill_count: int = 0,
    project_count: int = 0,
) -> tuple[int, list[str]]:
    """Compute profile completion percentage (0-100) and actionable missing items."""
    if profile is None:
        return 0, ["Create your student profile"]

    checks: list[tuple[bool, str]] = [
        (bool(profile.full_name.strip()), "Full name"),
        (bool(profile.university.strip()), "University"),
        (bool(profile.degree.strip() and profile.major.strip()), "Degree & major"),
        (profile.semester >= 1, "Current semester"),
        (skill_count >= 3, "At least 3 technical skills"),
        (bool(profile.preferred_categories), "Preferred opportunity categories"),
        (bool(profile.academic_interests or profile.career_interests), "Academic or career interests"),
        (bool(profile.career_goals.strip()), "Career goals"),
        (bool(profile.bio.strip()), "Short biography"),
        (bool(profile.github_url.strip() or profile.linkedin_url.strip() or project_count > 0), "GitHub, LinkedIn, or project link"),
    ]

    completed = sum(1 for ok, _ in checks if ok)
    missing = [label for ok, label in checks if not ok]
    pct = round((completed / len(checks)) * 100)
    return pct, missing


def extract_text_from_resume(file_bytes: bytes, filename: str) -> tuple[str, str | None]:
    """Extract plain text from an uploaded PDF or DOCX resume."""
    lower = filename.lower()
    if not file_bytes:
        return "", "Uploaded file is empty."

    try:
        if lower.endswith(".pdf"):
            import fitz  # PyMuPDF

            doc = fitz.open(stream=file_bytes, filetype="pdf")
            pages = [page.get_text("text") for page in doc]
            doc.close()
            text = "\n".join(pages).strip()
            if not text:
                return "", "Could not extract text from PDF (it may be a scanned image)."
            return text, None

        if lower.endswith(".docx"):
            from docx import Document

            doc = Document(io.BytesIO(file_bytes))
            parts = [p.text for p in doc.paragraphs if p.text.strip()]
            for table in doc.tables:
                for row in table.rows:
                    row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                    if row_text:
                        parts.append(row_text)
            text = "\n".join(parts).strip()
            if not text:
                return "", "Could not extract text from DOCX file."
            return text, None

        return "", "Unsupported file format. Please upload a PDF or DOCX file."
    except Exception as exc:
        return "", f"Failed to parse document: {exc}"


def _pdf_safe(text: Any) -> str:
    """Normalize text for built-in core PDF fonts (Latin-1 safe)."""
    raw = str(text or "")
    replacements = {
        "\u2013": "-",
        "\u2014": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2022": "*",
        "\u00b7": "|",
    }
    for src, dst in replacements.items():
        raw = raw.replace(src, dst)
    return raw.encode("latin-1", errors="replace").decode("latin-1")


def build_portfolio_pdf(profile_info: dict[str, Any], experiences: list[dict[str, Any]]) -> bytes:
    """Generate a clean downloadable PDF student portfolio using fpdf2."""
    from fpdf import FPDF
    from fpdf.enums import XPos, YPos

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    # Header
    pdf.set_font("Helvetica", "B", 18)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(
        pdf.epw,
        10,
        _pdf_safe(profile_info.get("full_name", "Student Portfolio")),
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )

    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(71, 85, 105)
    subtitle = " | ".join(
        part
        for part in [
            profile_info.get("degree", ""),
            profile_info.get("university", ""),
            f"Semester {profile_info.get('semester', '')}" if profile_info.get("semester") else "",
        ]
        if part
    )
    if subtitle:
        pdf.cell(pdf.epw, 6, _pdf_safe(subtitle), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    links = " | ".join(
        part for part in [profile_info.get("github_url", ""), profile_info.get("linkedin_url", "")] if part
    )
    if links:
        pdf.cell(pdf.epw, 6, _pdf_safe(links), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    if profile_info.get("bio"):
        pdf.ln(3)
        pdf.set_font("Helvetica", "", 10)
        pdf.set_text_color(30, 41, 59)
        pdf.multi_cell(pdf.epw, 5.5, _pdf_safe(profile_info["bio"]), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    skills = profile_info.get("skills", [])
    if skills:
        pdf.ln(3)
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(30, 58, 138)
        pdf.cell(pdf.epw, 7, "Core Skills", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.set_font("Helvetica", "", 10)
        pdf.set_text_color(30, 41, 59)
        pdf.multi_cell(pdf.epw, 5.5, _pdf_safe(", ".join(skills)), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 12)
    pdf.set_text_color(30, 58, 138)
    pdf.cell(
        pdf.epw,
        8,
        "Experience & Achievements (Self-Reported)",
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )

    if not experiences:
        pdf.set_font("Helvetica", "I", 10)
        pdf.set_text_color(100, 116, 139)
        pdf.cell(pdf.epw, 6, "No portfolio entries added yet.", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    else:
        for exp in experiences:
            pdf.ln(2)
            pdf.set_font("Helvetica", "B", 10.5)
            pdf.set_text_color(15, 23, 42)
            header = f"[{exp.get('section', 'Experience')}] {exp.get('title', '')}"
            pdf.cell(pdf.epw, 6, _pdf_safe(header), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

            pdf.set_font("Helvetica", "I", 9.5)
            pdf.set_text_color(71, 85, 105)
            date_range = exp.get("date_range", "")
            org_line = f"{exp.get('organization', '')}  |  {date_range}".strip(" |")
            pdf.cell(pdf.epw, 5, _pdf_safe(org_line), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

            pdf.set_font("Helvetica", "", 9.5)
            pdf.set_text_color(30, 41, 59)
            pdf.multi_cell(pdf.epw, 5, _pdf_safe(exp.get("description", "")), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

            if exp.get("skills_demonstrated"):
                pdf.set_font("Helvetica", "", 9)
                pdf.set_text_color(51, 65, 85)
                pdf.multi_cell(
                    pdf.epw,
                    5,
                    _pdf_safe("Skills: " + ", ".join(exp["skills_demonstrated"])),
                    new_x=XPos.LMARGIN,
                    new_y=YPos.NEXT,
                )

    pdf.ln(5)
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(100, 116, 139)
    pdf.multi_cell(
        pdf.epw,
        4.5,
        "Generated by CampusConnect. Portfolio entries are student-provided and are not independently verified unless explicitly stated.",
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )

    output = pdf.output()
    return bytes(output)
