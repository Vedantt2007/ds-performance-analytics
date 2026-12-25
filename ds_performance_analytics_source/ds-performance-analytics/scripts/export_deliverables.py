"""Generate source PDFs (126-student roster, documentation, full source code) and clean ZIP."""

from html import escape
from pathlib import Path
import zipfile

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    Preformatted,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
EXPORTS_DIR = PROJECT_ROOT / "exports"
ROSTER_CSV = PROJECT_ROOT / "data" / "samples" / "apsit_ds_students_roster.csv"

SKIP_DIRS = {".venv", "__pycache__", ".pytest_cache", ".git", "exports"}
SKIP_FILES = {"ds_performance_analytics.db", ".env"}


def _collect_source_files() -> list[Path]:
    files: list[Path] = []
    for p in sorted(PROJECT_ROOT.rglob("*")):
        if not p.is_file():
            continue
        rel_parts = set(p.relative_to(PROJECT_ROOT).parts)
        if rel_parts & SKIP_DIRS:
            continue
        if p.name in SKIP_FILES:
            continue
        files.append(p)
    return files


def build_126_roster_pdf(out_path: Path) -> None:
    """Create a 3-page PDF of all 126 verified APSIT CSE-DS students (49/50/27 per page)."""
    df = pd.read_csv(ROSTER_CSV)
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
    )
    styles = getSampleStyleSheet()
    hdr = ParagraphStyle("Hdr", parent=styles["Normal"], fontSize=9, fontName="Helvetica-Bold", textColor=colors.white)
    cell = ParagraphStyle("Cell", parent=styles["Normal"], fontSize=8.5, leading=10)

    story = []
    chunks = [df.iloc[0:49], df.iloc[49:99], df.iloc[99:126]]
    for idx, chunk in enumerate(chunks):
        rows = [[Paragraph(h, hdr) for h in ("Sr. No", "First Name", "Last Name", "Email Address")]]
        for _, r in chunk.iterrows():
            rows.append(
                [
                    Paragraph(str(int(r["sr_no"])), cell),
                    Paragraph(escape(str(r["first_name"]).upper()), cell),
                    Paragraph(escape(str(r["last_name"]).upper()), cell),
                    Paragraph(escape(str(r["email"])), cell),
                ]
            )
        tbl = Table(rows, colWidths=[18 * mm, 46 * mm, 48 * mm, 64 * mm], repeatRows=1)
        tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#94A3B8")),
                    ("TOPPADDING", (0, 0), (-1, -1), 2.2),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2),
                ]
            )
        )
        story.append(tbl)
        if idx < len(chunks) - 1:
            story.append(PageBreak())
    doc.build(story)


def build_docs_pdf(out_path: Path) -> None:
    """Bundle README and docs/*.md into a formatted project documentation PDF."""
    doc_paths = [
        PROJECT_ROOT / "README.md",
        PROJECT_ROOT / "docs" / "INSTALLATION.md",
        PROJECT_ROOT / "docs" / "TESTING.md",
        PROJECT_ROOT / "docs" / "DEPLOYMENT.md",
        PROJECT_ROOT / "docs" / "PRESENTATION_OUTLINE.md",
    ]
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
    )
    styles = getSampleStyleSheet()
    title_s = ParagraphStyle("DocTitle", parent=styles["Heading1"], fontSize=15, textColor=colors.HexColor("#1E3A8A"))
    h2_s = ParagraphStyle("DocH2", parent=styles["Heading2"], fontSize=12, textColor=colors.HexColor("#0F172A"), spaceBefore=8)
    body_s = ParagraphStyle("DocBody", parent=styles["Normal"], fontSize=9.2, leading=13)
    code_s = ParagraphStyle("DocCode", parent=styles["Code"], fontSize=7.5, leading=10, backColor=colors.HexColor("#F1F5F9"))

    story = [
        Paragraph("DS PERFORMANCE ANALYTICS SYSTEM — APSIT CSE (DATA SCIENCE)", title_s),
        Paragraph("Complete Project Documentation (Installation, Testing, Deployment & Presentation)", body_s),
        Spacer(1, 8),
    ]
    for p in doc_paths:
        if not p.exists():
            continue
        rel = p.relative_to(PROJECT_ROOT).as_posix()
        story.append(Paragraph(f"Document: {escape(rel)}", h2_s))
        story.append(Preformatted(p.read_text(encoding="utf-8"), code_s))
        story.append(PageBreak())

    doc.build(story)


def build_source_code_pdf(out_path: Path, files: list[Path]) -> None:
    """Compile all source code, SQL, config, and tests into a single readable PDF."""
    code_exts = {".py", ".sql", ".toml", ".txt", ".example", ".md", ".csv"}
    code_files = [
        f for f in files if f.suffix.lower() in code_exts or f.name in {".gitignore", ".env.example"}
    ]

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
    )
    styles = getSampleStyleSheet()
    title_s = ParagraphStyle("SrcTitle", parent=styles["Heading1"], fontSize=15, textColor=colors.HexColor("#1E3A8A"))
    file_h = ParagraphStyle("FileHdr", parent=styles["Heading2"], fontSize=10.5, textColor=colors.HexColor("#1D4ED8"), spaceBefore=8)
    toc_s = ParagraphStyle("Toc", parent=styles["Normal"], fontSize=8.5, leading=11)
    code_s = ParagraphStyle("SrcCode", parent=styles["Code"], fontSize=6.8, leading=8.8)

    story = [
        Paragraph("DS Performance Analytics System — Complete Source Code & Schema", title_s),
        Paragraph(f"Total Files Included: {len(code_files)}", toc_s),
        Spacer(1, 6),
    ]
    for idx, f in enumerate(code_files, start=1):
        story.append(Paragraph(f"{idx}. {escape(f.relative_to(PROJECT_ROOT).as_posix())}", toc_s))
    story.append(PageBreak())

    for f in code_files:
        rel = f.relative_to(PROJECT_ROOT).as_posix()
        story.append(Paragraph(f"FILE: {escape(rel)}", file_h))
        content = f.read_text(encoding="utf-8")
        # Split long files cleanly into chunks so ReportLab Preformatted never overflows a page
        lines = content.splitlines()
        numbered = [f"{i:4d} | {line}" for i, line in enumerate(lines, start=1)]
        for start in range(0, max(len(numbered), 1), 72):
            chunk = "\n".join(numbered[start : start + 72])
            story.append(Preformatted(chunk, code_s))
        story.append(Spacer(1, 8))

    doc.build(story)


def build_source_zip(out_path: Path, files: list[Path]) -> None:
    """Package all clean project source files into a ZIP archive."""
    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            zf.write(f, arcname=f"ds-performance-analytics/{f.relative_to(PROJECT_ROOT).as_posix()}")


def main() -> None:
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    files = _collect_source_files()

    roster_pdf = EXPORTS_DIR / "APSIT_DS_126_Students_Roster.pdf"
    docs_pdf = EXPORTS_DIR / "DS_Performance_Analytics_Documentation.pdf"
    code_pdf = EXPORTS_DIR / "DS_Performance_Analytics_Complete_Source_Code.pdf"
    zip_path = EXPORTS_DIR / "ds_performance_analytics_source.zip"

    build_126_roster_pdf(roster_pdf)
    build_docs_pdf(docs_pdf)
    build_source_code_pdf(code_pdf, files)
    build_source_zip(zip_path, files)

    print(f"Generated deliverables in {EXPORTS_DIR}:")
    for p in (roster_pdf, docs_pdf, code_pdf, zip_path):
        print(f" - {p.name} ({p.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
