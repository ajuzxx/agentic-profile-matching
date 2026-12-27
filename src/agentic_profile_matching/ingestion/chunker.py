import re
from pathlib import Path
from agentic_profile_matching.config import MAX_CHUNK_CHARS


def split_long_paragraph(
    paragraph: str,
    max_chars: int = MAX_CHUNK_CHARS,
) -> list[str]:

    if max_chars <= 0:
        raise ValueError("max_chars must be positive")

    paragraph = paragraph.strip()

    if not paragraph:
        return []

    if len(paragraph) <= max_chars:
        return [paragraph]

    sentences = re.split(r"(?<=[.!?])\s+", paragraph)

    chunks = []
    current_chunk = ""

    for sentence in sentences:

        if len(sentence) > max_chars:

            if current_chunk:
                chunks.append(current_chunk)
                current_chunk = ""

            words = sentence.split()

            for word in words:

                if len(word) > max_chars:

                    if current_chunk:
                        chunks.append(current_chunk)
                        current_chunk = ""

                    for i in range(0, len(word), max_chars):
                        chunks.append(word[i:i + max_chars])

                    continue

                combined = f"{current_chunk} {word}".strip()

                if len(combined) <= max_chars:
                    current_chunk = combined
                else:
                    chunks.append(current_chunk)
                    current_chunk = word

        else:
            combined = f"{current_chunk} {sentence}".strip()

            if len(combined) <= max_chars:
                current_chunk = combined
            else:
                chunks.append(current_chunk)
                current_chunk = sentence

    if current_chunk:
        chunks.append(current_chunk)

    return chunks


def chunk_section(
    content: str,
    max_chars: int = MAX_CHUNK_CHARS,
) -> list[str]:

    if max_chars <= 0:
        raise ValueError("max_chars must be positive")

    content = content.strip()

    if not content:
        return []

    if len(content) <= max_chars:
        return [content]

    paragraphs = re.split(r"\n\s*\n", content)

    chunks = []
    current_chunk = ""

    for paragraph in paragraphs:

        paragraph = paragraph.strip()

        if not paragraph:
            continue

        if len(paragraph) > max_chars:

            if current_chunk:
                chunks.append(current_chunk)
                current_chunk = ""

            smaller_chunks = split_long_paragraph(
                paragraph, max_chars
            )

            chunks.extend(smaller_chunks)
            continue

        combined = f"{current_chunk}\n\n{paragraph}".strip()

        if len(combined) <= max_chars:
            current_chunk = combined

        else:
            chunks.append(current_chunk)
            current_chunk = paragraph

    if current_chunk:
        chunks.append(current_chunk)

    return chunks

def chunk_resume(
    filepath: Path,
    sections: list[tuple[str, str]],
) -> list[dict]:

    candidate_id = filepath.stem
    chunks = []

    for heading, content in sections:

        if heading == "header":
            continue

        section_chunks = chunk_section(content)

        for index, chunk in enumerate(section_chunks, start=1):

            chunk_id = f"{candidate_id}_{heading}_{index}"

            chunks.append({
                "id": chunk_id,
                "text": chunk,
                "metadata": {
                    "candidate_id": candidate_id,
                    "source": filepath.name,
                    "section": heading,
                    "chunk_index": index,
                    "total_chunks": len(section_chunks),
                }
            })

    return chunks