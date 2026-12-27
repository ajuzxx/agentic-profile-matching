from pathlib import Path
from datetime import datetime

from agentic_profile_matching.config import (
    RESUME_DIR,
    DATA_DIR,
)

from agentic_profile_matching.ingestion.ingest import PARSERS


def list_files() -> list[str]:

    return sorted(
        file.name
        for file in RESUME_DIR.iterdir()
        if file.is_file()
        and file.suffix.lower() in PARSERS
    )


def read_file(filename: str) -> str:

    if filename not in list_files():
        raise ValueError("Resume not found")

    filepath = RESUME_DIR / filename

    parser = PARSERS[filepath.suffix.lower()]

    sections = parser(filepath)

    return "\n\n".join(
        f"### {heading.title()}\n{content}"
        for heading, content in sections
    )


def search_in_file(filename: str, keyword: str) -> list[str]:

    if not keyword.strip():
        raise ValueError("Keyword cannot be empty")

    content = read_file(filename)

    return [
        line
        for line in content.splitlines()
        if keyword.lower() in line.lower()
    ]


def write_file(content: str) -> str:

    report_dir = DATA_DIR / "reports"

    report_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")

    filepath = report_dir / f"report_{timestamp}.md"

    filepath.write_text(content, encoding="utf-8")

    return filepath.name