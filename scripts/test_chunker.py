from agentic_profile_matching.config import RESUME_DIR, MAX_CHUNK_CHARS
from agentic_profile_matching.ingestion.parser import (
    parse_txt,
    parse_pdf,
    parse_docx,
)
from agentic_profile_matching.ingestion.chunker import chunk_resume


PARSERS = {
    ".txt": parse_txt,
    ".pdf": parse_pdf,
    ".docx": parse_docx,
}

all_chunks = []
chunk_ids = set()
errors = []
total_resumes = 0


for filepath in sorted(RESUME_DIR.iterdir()):

    extension = filepath.suffix.lower()

    if extension not in PARSERS:
        continue

    parser = PARSERS[extension]

    sections = parser(filepath)

    chunks = chunk_resume(filepath, sections)

    total_resumes += 1

    if not chunks:
        errors.append(f"No chunks: {filepath.name}")

    for chunk in chunks:

        chunk_id = chunk["id"]
        text = chunk["text"]
        metadata = chunk["metadata"]

        # Check duplicate IDs
        if chunk_id in chunk_ids:
            errors.append(f"Duplicate ID: {chunk_id}")

        chunk_ids.add(chunk_id)

        # Check chunk size
        if len(text) > MAX_CHUNK_CHARS:
            errors.append(f"Oversized chunk: {chunk_id}")

        # Check empty content
        if not text.strip():
            errors.append(f"Empty chunk: {chunk_id}")

        # Check metadata
        if metadata["candidate_id"] != filepath.stem:
            errors.append(f"Invalid candidate ID: {chunk_id}")

        if metadata["source"] != filepath.name:
            errors.append(f"Invalid source: {chunk_id}")

    # Check content preservation
    original_text = " ".join(
        content for heading, content in sections
        if heading != "header"
    )

    chunked_text = " ".join(
        chunk["text"] for chunk in chunks
    )

    if original_text.split() != chunked_text.split():
        errors.append(f"Content mismatch: {filepath.name}")

    all_chunks.extend(chunks)


if total_resumes != 100:
    errors.append(f"Unexpected resume count: {total_resumes}")


# Generate validation report
sizes = [len(chunk["text"]) for chunk in all_chunks]

print("\nCHUNK VALIDATION REPORT")
print("-" * 40)

print("Total resumes:", total_resumes)
print("Total chunks:", len(all_chunks))
print("Unique chunk IDs:", len(chunk_ids))

if sizes:
    print("Largest chunk:", max(sizes))
    print("Smallest chunk:", min(sizes))
    print("Average chunk size:", round(sum(sizes) / len(sizes), 2))
    print("Average chunks per resume:", round(len(sizes) / total_resumes, 2))

print("Total errors:", len(errors))

if errors:
    for error in errors:
        print(error)

    raise SystemExit(1)
else:
    print("ALL VALIDATION CHECKS PASSED")