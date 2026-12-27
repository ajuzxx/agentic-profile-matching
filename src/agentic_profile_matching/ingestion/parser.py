import re
from pathlib import Path
from docx import Document
from docx.text.paragraph import Paragraph
from docx.table import Table
import pdfplumber

SECTION_ALIASES = {
    "summary": {
        "summary",
        "professional summary",
        "career objective",
        "profile",
        "about me",
        "executive summary",
    },
    "skills": {
        "skills",
        "technical skills",
        "technical expertise",
        "core competencies",
        "key skills",
        "technical proficiency",
        "tech stack",
        "skills & tools",
        "skills and tools"       
    },
    "experience": {
        "experience",
        "work experience",
        "professional experience",
        "employment history",
        "work history",
        "internships",
        "career history",
        "relevant experience",
        "practical experience",
    },
    "projects": {
        "projects",
        "selected projects",
        "academic projects",
        "personal projects",
        "key projects",
        "technical projects",
        "notable projects",
    },
    "education": {
        "education",
        "academic background",
        "educational qualifications",
        "academic qualifications",
        "educational credentials",
    },
    "certifications": {
        "certifications",
        "professional certifications",
        "certificates",
        "credentials",
        "licenses & certifications",
        "licenses and certifications",
    },
}

def normalize_heading(text: str) -> str | None:
    cleaned = text.lower().strip()

    cleaned = re.sub(r"^[^a-z0-9]+|[^a-z0-9]+$", "", cleaned)

    cleaned = " ".join(cleaned.split())

    for section, aliases in SECTION_ALIASES.items():
        if cleaned in aliases:
            return section

    return None

def extract_table(table: Table) -> str:
    rows = []

    for row in table.rows:
        cells = [cell.text.strip() for cell in row.cells]

        has_heading = any(
            normalize_heading(line)
            for cell in cells
            for line in cell.splitlines()
        )

        if has_heading:
            row_text = "\n".join(cells)
        else:
            row_text = " | ".join(cells)

        rows.append(row_text)

    return "\n".join(rows)

def parse_txt(filepath: Path) -> list[tuple[str, str]]:
    text = filepath.read_text(encoding="utf-8-sig")

    return extract_sections(text)

def parse_docx(filepath: Path) -> list[tuple[str, str]]:
    document = Document(filepath)

    blocks = []

    for block in document.iter_inner_content():

        if isinstance(block, Paragraph):
            text = block.text.strip()

        elif isinstance(block, Table):
            text = extract_table(block)

        else:
            continue

        if text:
            blocks.append(text)

    full_text = "\n".join(blocks)

    return extract_sections(full_text)

def extract_sections(text: str) -> list[tuple[str, str]]:
    sections = []
    current_heading = "header"
    buffer = []

    for line in text.splitlines():

        if re.fullmatch(r"[\s\-=_*#:|]+", line):
            continue

        heading = normalize_heading(line)

        if heading:
            content = "\n".join(buffer).strip()

            if content:
                sections.append((current_heading, content))

            current_heading = heading
            buffer = []

        else:
            buffer.append(line)

    content = "\n".join(buffer).strip()

    if content:
        sections.append((current_heading, content))

    return sections

def parse_pdf(filepath: Path) -> list[tuple[str, str]]:
    pages = []

    with pdfplumber.open(filepath) as pdf:

        for page in pdf.pages:
            text = page.extract_text(use_text_flow=True)

            if text:
                pages.append(text)

    full_text = "\n".join(pages)

    return extract_sections(full_text)


