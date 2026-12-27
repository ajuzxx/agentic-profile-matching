import json
from pathlib import Path

from agentic_profile_matching.config import (
    RESUME_DIR,
    CHUNKS_PATH,
    CANDIDATE_PROFILES_PATH,
)

from agentic_profile_matching.ingestion.parser import (
    parse_txt,
    parse_docx,
    parse_pdf,
)

from agentic_profile_matching.ingestion.chunker import chunk_resume


PARSERS = {
    ".txt": parse_txt,
    ".docx": parse_docx,
    ".pdf": parse_pdf,
}

def save_json(data: list | dict, filepath: Path) -> None:

    filepath.parent.mkdir(parents=True, exist_ok=True)

    with filepath.open("w", encoding="utf-8") as file:
        json.dump(
            data,
            file,
            indent=4,
            ensure_ascii=False,
        )

def ingest_resumes() -> None:

    all_chunks = []
    candidate_profiles = {}
    chunk_ids = set()

    for filepath in sorted(RESUME_DIR.iterdir()):

        extension = filepath.suffix.lower()

        if not filepath.is_file() or extension not in PARSERS:
            continue

        parser = PARSERS[extension]

        sections = parser(filepath)

        candidate_id = filepath.stem

        if candidate_id in candidate_profiles:
            raise ValueError(f"Duplicate candidate: {candidate_id}")

        chunks = chunk_resume(filepath, sections)

        if not chunks:
            raise ValueError(f"No chunks generated: {filepath.name}")

        for chunk in chunks:

            if chunk["id"] in chunk_ids:
                raise ValueError(f"Duplicate chunk: {chunk['id']}")

            chunk_ids.add(chunk["id"])

        candidate_profiles[candidate_id] = {
            "candidate_id": candidate_id,
            "source": filepath.name,
            "sections": [
                {
                    "heading": heading,
                    "content": content,
                }
                for heading, content in sections
            ],
        }

        all_chunks.extend(chunks)

    if not all_chunks:
        raise ValueError("No resumes were ingested")

    save_json(all_chunks, CHUNKS_PATH)

    save_json(candidate_profiles, CANDIDATE_PROFILES_PATH)

    print("Ingestion completed")
    print("Total candidates:", len(candidate_profiles))
    print("Total chunks:", len(all_chunks))
if __name__ == "__main__":
    ingest_resumes()