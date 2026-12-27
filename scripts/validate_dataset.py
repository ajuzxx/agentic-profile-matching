"""Validate the generated synthetic resume dataset and ground truth files.

Usage:
    uv run python scripts/validate_dataset.py

Verifies:
- Exactly 100 resume files (C001-C100)
- Job role, experience band, and file format distributions
- Independent spread across formats (no role exclusive to one format)
- No duplicate candidate IDs, names, emails, or resume contents
- Readable text extraction via pdfplumber (PDF), python-docx (DOCX), UTF-8 (TXT)
- Ground truth consistency (skills, aliases, project-only skills, dates, metadata hygiene)
- Test query integrity and deterministic re-evaluation
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import pdfplumber
from docx import Document

# ---------------------------------------------------------------------------
# Expected Specifications
# ---------------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RESUMES_DIR = PROJECT_ROOT / "data" / "resumes"
GROUND_TRUTH_DIR = PROJECT_ROOT / "data" / "ground_truth"
CANDIDATES_PATH = GROUND_TRUTH_DIR / "candidates.json"
TEST_QUERIES_PATH = GROUND_TRUTH_DIR / "test_queries.json"

REFERENCE_YM = (2026, 12)

EXPECTED_TOTAL = 100
EXPECTED_ROLES: dict[str, int] = {
    "Python Backend Developer": 20,
    "Java Backend Developer": 15,
    "Frontend Developer": 15,
    "Full Stack Developer": 15,
    "Data Scientist": 10,
    "ML Engineer": 10,
    "DevOps Engineer": 10,
    "QA Engineer": 5,
}
EXPECTED_EXPERIENCE: dict[str, int] = {
    "0 years": 15,
    "1-2 years": 25,
    "3-5 years": 35,
    "6-8 years": 15,
    "9-12 years": 10,
}
EXPECTED_FORMATS: dict[str, int] = {
    "pdf": 50,
    "docx": 30,
    "txt": 20,
}


# ---------------------------------------------------------------------------
# Text Extraction Helpers
# ---------------------------------------------------------------------------

def extract_pdf_info(path: Path) -> tuple[str, int, dict[str, Any]]:
    pages_text: list[str] = []
    with pdfplumber.open(str(path)) as pdf:
        page_count = len(pdf.pages)
        meta = dict(pdf.metadata or {})
        for page in pdf.pages:
            txt = page.extract_text() or ""
            pages_text.append(txt)
    return "\n".join(pages_text).strip(), page_count, meta


def extract_docx_info(path: Path) -> tuple[str, bool, bool, dict[str, str]]:
    doc = Document(str(path))
    parts: list[str] = []
    has_heading_style = False
    has_bold_heading = False

    for p in doc.paragraphs:
        t = p.text.strip()
        if t:
            parts.append(t)
        style_name = (p.style.name or "") if p.style else ""
        if style_name.startswith("Heading"):
            has_heading_style = True
        elif t and len(t) <= 45 and any(r.bold for r in p.runs if r.text.strip()):
            has_bold_heading = True

    def walk_table(table) -> None:
        nonlocal has_bold_heading
        for row in table.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    t = p.text.strip()
                    if t:
                        parts.append(t)
                    if t and len(t) <= 45 and any(r.bold for r in p.runs if r.text.strip()):
                        has_bold_heading = True
                for nested in cell.tables:
                    walk_table(nested)

    for tbl in doc.tables:
        walk_table(tbl)

    props = {
        "title": doc.core_properties.title or "",
        "author": doc.core_properties.author or "",
        "subject": doc.core_properties.subject or "",
        "comments": doc.core_properties.comments or "",
    }
    return "\n".join(parts).strip(), has_heading_style, (has_bold_heading and not has_heading_style), props


def extract_txt_text(path: Path) -> str:
    return path.read_text(encoding="utf-8").strip()


def normalize_for_hash(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def contains_term(text: str, term: str) -> bool:
    """Case-insensitive boundary-aware substring check safe for symbols like C++, Node.js, CI/CD."""
    pattern = re.compile(rf"(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z0-9])", re.IGNORECASE)
    return bool(pattern.search(text))


def parse_ym(date_str: str) -> tuple[int, int]:
    m = re.match(r"^(\d{4})-(\d{2})$", date_str)
    if not m:
        raise ValueError(f"Invalid YYYY-MM date: {date_str}")
    y, mo = int(m.group(1)), int(m.group(2))
    if not (1 <= mo <= 12):
        raise ValueError(f"Invalid month in date: {date_str}")
    return y, mo


def evaluate_query(criteria: dict[str, Any], candidates: list[dict[str, Any]]) -> list[str]:
    allowed_roles = set(criteria["job_roles"])
    req_all = set(criteria["required_skills_all"])
    req_any = set(criteria["required_skills_any"])
    min_exp = criteria["min_experience_years"]
    max_exp = criteria["max_experience_years"]
    proj_any = set(criteria["project_skill_any"])

    matched: list[str] = []
    for c in candidates:
        if allowed_roles and c["job_role"] not in allowed_roles:
            continue
        yrs = c["total_experience_years"]
        if yrs < min_exp:
            continue
        if max_exp is not None and yrs > max_exp:
            continue
        skills = set(c["skills"])
        if not req_all.issubset(skills):
            continue
        if req_any and not (req_any & skills):
            continue
        if proj_any:
            if not any(bool(proj_any & set(p["technologies"])) for p in c["projects"]):
                continue
        matched.append(c["candidate_id"])
    return matched


# ---------------------------------------------------------------------------
# Main Validation Routine
# ---------------------------------------------------------------------------

def main() -> int:
    errors: list[str] = []
    warnings: list[str] = []

    def check(cond: bool, msg: str) -> None:
        if not cond:
            errors.append(msg)

    # 1. Presence of directories & ground truth files
    check(RESUMES_DIR.is_dir(), f"Missing directory: {RESUMES_DIR}")
    check(CANDIDATES_PATH.is_file(), f"Missing ground truth file: {CANDIDATES_PATH}")
    check(TEST_QUERIES_PATH.is_file(), f"Missing test queries file: {TEST_QUERIES_PATH}")
    if errors:
        for e in errors:
            print(f"[FAIL] {e}")
        return 1

    gt_payload = json.loads(CANDIDATES_PATH.read_text(encoding="utf-8"))
    candidates: list[dict[str, Any]] = gt_payload["candidates"]
    queries_payload = json.loads(TEST_QUERIES_PATH.read_text(encoding="utf-8"))
    queries: list[dict[str, Any]] = queries_payload["queries"]

    # 2. Resume files inventory
    resume_files = sorted(p for p in RESUMES_DIR.iterdir() if p.is_file())
    check(len(resume_files) == EXPECTED_TOTAL, f"Expected {EXPECTED_TOTAL} resume files, found {len(resume_files)}")

    file_names = {p.name for p in resume_files}
    ext_counts: Counter[str] = Counter()
    file_by_stem: dict[str, Path] = {}
    for p in resume_files:
        m = re.match(r"^(C\d{3})\.(pdf|docx|txt)$", p.name)
        check(bool(m), f"Invalid filename convention: {p.name}")
        if m:
            cid, ext = m.group(1), m.group(2)
            ext_counts[ext] += 1
            check(cid not in file_by_stem, f"Duplicate resume file for candidate ID {cid}")
            file_by_stem[cid] = p

    expected_cids = {f"C{i:03d}" for i in range(1, EXPECTED_TOTAL + 1)}
    check(set(file_by_stem.keys()) == expected_cids, "Resume file IDs do not exactly cover C001-C100")

    # 3. Ground truth counts & uniqueness
    check(len(candidates) == EXPECTED_TOTAL, f"Expected {EXPECTED_TOTAL} ground truth candidates, found {len(candidates)}")
    gt_ids = [c["candidate_id"] for c in candidates]
    check(len(gt_ids) == len(set(gt_ids)), "Duplicate candidate_id found in candidates.json")
    check(set(gt_ids) == expected_cids, "Ground truth IDs do not exactly cover C001-C100")

    gt_names = [c["name"].lower() for c in candidates]
    check(len(gt_names) == len(set(gt_names)), "Duplicate candidate names found in candidates.json")

    gt_emails = [c["email"].lower() for c in candidates]
    check(len(gt_emails) == len(set(gt_emails)), "Duplicate candidate emails found in candidates.json")
    for c in candidates:
        check(c["email"].endswith("@example.com"), f"{c['candidate_id']}: email does not use example.com ({c['email']})")

    # 4. Distributions
    role_counts = Counter(c["job_role"] for c in candidates)
    exp_counts = Counter(c["experience_band"] for c in candidates)
    fmt_counts = Counter(c["file_format"] for c in candidates)

    check(dict(role_counts) == EXPECTED_ROLES, f"Role distribution mismatch: {dict(role_counts)}")
    check(dict(exp_counts) == EXPECTED_EXPERIENCE, f"Experience distribution mismatch: {dict(exp_counts)}")
    check(dict(fmt_counts) == EXPECTED_FORMATS, f"GT format distribution mismatch: {dict(fmt_counts)}")
    check(dict(ext_counts) == EXPECTED_FORMATS, f"Disk file format distribution mismatch: {dict(ext_counts)}")

    # Format independence across roles
    role_formats: dict[str, Counter[str]] = defaultdict(Counter)
    role_exp: dict[str, Counter[str]] = defaultdict(Counter)
    for c in candidates:
        role_formats[c["job_role"]][c["file_format"]] += 1
        role_exp[c["job_role"]][c["experience_band"]] += 1
    for role, counter in role_formats.items():
        check(len(counter) >= 2, f"Role '{role}' is restricted to a single file format: {dict(counter)}")

    # 5. Per-document extraction, duplicate content check & ground truth alignment
    seen_hashes: dict[str, str] = {}
    pdf_pages: Counter[int] = Counter()
    docx_real_heading_count = 0
    docx_bold_only_count = 0
    layouts_seen: set[str] = set()
    headings_seen: dict[str, set[str]] = defaultdict(set)
    skill_table_count = 0
    missing_summary_count = 0
    missing_projects_count = 0
    missing_certs_count = 0
    project_only_skill_candidates = 0
    alias_candidates = 0
    strong_low_exp_count = 0
    high_exp_missing_count = 0
    long_exp_count = 0
    total_extracted_chars = 0
    max_pdf_pages = 0

    for c in candidates:
        cid = c["candidate_id"]
        src_name = c["source_file"]
        check(src_name in file_names, f"{cid}: source_file '{src_name}' missing on disk")
        path = RESUMES_DIR / src_name
        ext = c["file_format"]
        check(src_name == f"{cid}.{ext}", f"{cid}: source_file '{src_name}' mismatches format '{ext}'")
        layouts_seen.add(c["layout_variant"])
        if c["has_skill_table"]:
            skill_table_count += 1
        if not c["has_summary"]:
            missing_summary_count += 1
        if not c["has_projects"]:
            missing_projects_count += 1
        if not c["has_certifications"]:
            missing_certs_count += 1
        if c["project_only_skills"]:
            project_only_skill_candidates += 1
        if c["skill_aliases_used"]:
            alias_candidates += 1
        if "strong_low_exp" in c.get("persona_traits", []):
            strong_low_exp_count += 1
        if "high_exp_missing_modern" in c.get("persona_traits", []):
            high_exp_missing_count += 1
        if "long_experience" in c.get("persona_traits", []):
            long_exp_count += 1

        for sec, h_text in c["headings_used"].items():
            headings_seen[sec].add(h_text)

        # Extract text by format
        meta_blob = ""
        try:
            if ext == "pdf":
                text, pages, meta = extract_pdf_info(path)
                pdf_pages[pages] += 1
                max_pdf_pages = max(max_pdf_pages, pages)
                check(pages >= 1, f"{cid}: PDF has 0 pages")
                if pages > 2:
                    warnings.append(f"{cid}: PDF has {pages} pages (exceeds 2-page target)")
                meta_blob = " ".join(str(v) for v in meta.values())
            elif ext == "docx":
                text, is_hstyle, is_bold_only, props = extract_docx_info(path)
                if is_hstyle:
                    docx_real_heading_count += 1
                elif is_bold_only:
                    docx_bold_only_count += 1
                meta_blob = " ".join(props.values())
            elif ext == "txt":
                text = extract_txt_text(path)
            else:
                errors.append(f"{cid}: unexpected extension {ext}")
                continue
        except Exception as exc:
            errors.append(f"{cid}: failed to extract {src_name}: {exc}")
            continue

        total_extracted_chars += len(text)
        check(len(text) >= 300, f"{cid}: extracted text suspiciously short ({len(text)} chars)")

        # Duplicate content check
        h = hashlib.sha256(normalize_for_hash(text).encode("utf-8")).hexdigest()
        check(h not in seen_hashes, f"{cid}: duplicate resume content identical to {seen_hashes.get(h)}")
        seen_hashes[h] = cid

        # Hidden metadata hygiene check: candidate_id MUST NOT appear in text or metadata
        check(not re.search(rf"\b{re.escape(cid)}\b", text), f"{cid}: candidate_id leaked into resume body text!")
        check(not re.search(rf"\b{re.escape(cid)}\b", meta_blob), f"{cid}: candidate_id leaked into document metadata!")
        check("candidate_id" not in text.lower(), f"{cid}: literal 'candidate_id' found in resume text!")

        # Basic ground truth presence checks inside extracted text
        check(c["name"].lower() in text.lower(), f"{cid}: candidate name '{c['name']}' missing in extracted text")
        check(c["email"].lower() in text.lower(), f"{cid}: email '{c['email']}' missing in extracted text")
        check(contains_term(text, c["education"]), f"{cid}: education '{c['education']}' missing in extracted text")

        aliases = c["skill_aliases_used"]
        for sk in c["skills"]:
            surface = aliases.get(sk, sk)
            found = contains_term(text, surface) or contains_term(text, sk)
            check(found, f"{cid}: canonical skill '{sk}' (surface '{surface}') not found in extracted text of {src_name}")

        for po_sk in c["project_only_skills"]:
            check(po_sk not in c["skills_listed"], f"{cid}: project-only skill '{po_sk}' leaked into skills_listed")
            surf = aliases.get(po_sk, po_sk)
            proj_blob = " ".join(p["description"] for p in c["projects"])
            check(
                contains_term(proj_blob, surf) or contains_term(proj_blob, po_sk),
                f"{cid}: project-only skill '{po_sk}' not found in project descriptions",
            )

        for cert in c["certifications"]:
            # Normalize whitespace because PDF line wraps can split long certification titles
            norm_text = normalize_for_hash(text)
            norm_cert = normalize_for_hash(cert)
            check(norm_cert in norm_text, f"{cid}: certification '{cert}' missing in extracted text")

        for pr in c["projects"]:
            check(normalize_for_hash(pr["name"]) in normalize_for_hash(text), f"{cid}: project '{pr['name']}' missing in extracted text")

        # Experience date consistency checks
        ft_months = 0
        yrs = c["total_experience_years"]
        for we in c["work_experience"]:
            sy, sm = parse_ym(we["start_date"])
            ey, em = parse_ym(we["end_date"])
            check((sy, sm) <= (ey, em), f"{cid}: work experience start > end ({we['start_date']} > {we['end_date']})")
            check((sy, sm) <= REFERENCE_YM, f"{cid}: future start_date {we['start_date']} (> 2026-12)")
            check((ey, em) <= REFERENCE_YM, f"{cid}: future end_date {we['end_date']} (> 2026-12)")
            calc_dur = (ey * 12 + em) - (sy * 12 + sm) + 1
            check(calc_dur == we["duration_months"], f"{cid}: duration_months mismatch ({we['duration_months']} vs {calc_dur})")
            check(normalize_for_hash(we["company"]) in normalize_for_hash(text), f"{cid}: company '{we['company']}' missing in text")
            if we["employment_type"] == "Full-time":
                ft_months += we["duration_months"]
            else:
                check(we["employment_type"] == "Internship", f"{cid}: invalid employment_type {we['employment_type']}")

        if yrs == 0:
            check(ft_months == 0, f"{cid}: fresher has {ft_months} months of full-time experience")
            check(c["total_experience_months"] == 0, f"{cid}: fresher total_experience_months should be 0")
            check(c["has_projects"], f"{cid}: fresher has no projects")
        else:
            check(ft_months == c["total_experience_months"], f"{cid}: ft_months {ft_months} != recorded {c['total_experience_months']}")
            check(abs(ft_months - yrs * 12) <= 2, f"{cid}: experience months {ft_months} inconsistent with {yrs} years")

        # Education graduation year not in future
        grad_yr = c["education_details"]["graduation_year"]
        check(grad_yr <= REFERENCE_YM[0], f"{cid}: future graduation year {grad_yr}")

    # 6. Formatting & Diversity Checks
    check(len(layouts_seen) >= 5, f"Expected >= 5 distinct layouts, found {len(layouts_seen)}: {sorted(layouts_seen)}")
    check(docx_real_heading_count >= 5, f"Expected DOCX files using real Heading styles, found {docx_real_heading_count}")
    check(docx_bold_only_count >= 5, f"Expected DOCX files using bold-text headings, found {docx_bold_only_count}")
    check(skill_table_count >= 10, f"Expected skill tables in >= 10 documents, found {skill_table_count}")
    check(len(headings_seen["skills"]) >= 3, f"Expected alternative Skills headings, found {sorted(headings_seen['skills'])}")
    check(len(headings_seen["experience"]) >= 3, f"Expected alternative Experience headings, found {sorted(headings_seen['experience'])}")
    check(project_only_skill_candidates >= 10, f"Expected >= 10 candidates with project-only skills, found {project_only_skill_candidates}")
    check(alias_candidates >= 20, f"Expected >= 20 candidates using skill synonyms, found {alias_candidates}")
    check(missing_summary_count >= 5, f"Expected some missing summaries, found {missing_summary_count}")
    check(missing_projects_count >= 5, f"Expected some missing projects sections, found {missing_projects_count}")
    check(missing_certs_count >= 20, f"Expected many missing certifications, found {missing_certs_count}")
    check(strong_low_exp_count >= 4, f"Expected strong-skills/low-exp candidates, found {strong_low_exp_count}")
    check(high_exp_missing_count >= 4, f"Expected high-exp/missing-modern-skills candidates, found {high_exp_missing_count}")
    check(long_exp_count >= 5, f"Expected longer experience sections, found {long_exp_count}")

    # 7. Test Queries Integrity
    check(len(queries) >= 10, f"Expected >= 10 test queries, found {len(queries)}")
    seen_qids: set[str] = set()
    for q in queries:
        qid = q["query_id"]
        check(qid not in seen_qids, f"Duplicate query_id: {qid}")
        seen_qids.add(qid)
        exp_ids = q["expected_candidate_ids"]
        check(len(exp_ids) >= 1, f"{qid}: expected_candidate_ids is empty")
        check(len(exp_ids) == len(set(exp_ids)), f"{qid}: duplicate IDs in expected_candidate_ids")
        check(q["expected_count"] == len(exp_ids), f"{qid}: expected_count mismatch")
        for eid in exp_ids:
            check(eid in expected_cids, f"{qid}: unknown candidate ID '{eid}'")
        recomputed = evaluate_query(q["eligibility_criteria"], candidates)
        check(
            set(recomputed) == set(exp_ids),
            f"{qid}: expected IDs {sorted(exp_ids)} != recomputed {sorted(recomputed)}",
        )

    # -----------------------------------------------------------------------
    # Report Output
    # -----------------------------------------------------------------------
    print("=" * 72)
    print("SYNTHETIC RESUME DATASET VALIDATION REPORT")
    print("=" * 72)
    print(f"Resume files found:       {len(resume_files)}")
    print(f"Ground truth entries:     {len(candidates)}")
    print(f"Unique content hashes:    {len(seen_hashes)}")
    print(f"Avg extracted chars/doc:  {total_extracted_chars // max(len(candidates), 1)}")
    print(f"PDF page distribution:    {dict(sorted(pdf_pages.items()))} (max={max_pdf_pages})")
    print(f"DOCX real Heading styles: {docx_real_heading_count} | bold-only headings: {docx_bold_only_count}")
    print(f"Skill tables (PDF/DOCX):  {skill_table_count}")
    print(f"Layout variants ({len(layouts_seen)}):     {sorted(layouts_seen)}")
    print()
    print("File Format Distribution:")
    for k, v in sorted(fmt_counts.items()):
        print(f"  {k.upper():<6} {v}")
    print()
    print("Job Role Distribution (with format breakdown):")
    for role in EXPECTED_ROLES:
        fb = dict(sorted(role_formats[role].items()))
        print(f"  {role:<26} {role_counts[role]:>2}  formats={fb}")
    print()
    print("Experience Distribution:")
    for band in EXPECTED_EXPERIENCE:
        print(f"  {band:<12} {exp_counts[band]:>2}")
    print()
    print("Dataset Realism & Edge-Case Counts:")
    print(f"  Missing summary:              {missing_summary_count}")
    print(f"  Missing projects (exp only):  {missing_projects_count}")
    print(f"  Missing certifications:       {missing_certs_count}")
    print(f"  Project-only skills:          {project_only_skill_candidates}")
    print(f"  Using skill synonyms:         {alias_candidates}")
    print(f"  Strong skills / low exp:      {strong_low_exp_count}")
    print(f"  High exp / missing modern:    {high_exp_missing_count}")
    print(f"  Long experience (chunking):   {long_exp_count}")
    print()
    print(f"Test Queries ({len(queries)}):")
    for q in queries:
        print(f"  {q['query_id']}: {q['expected_count']:>2} matches — {q['query']}")
    print()

    if warnings:
        print(f"WARNINGS ({len(warnings)}):")
        for w in warnings:
            print(f"  [WARN] {w}")
        print()

    if errors:
        print(f"VALIDATION FAILED ({len(errors)} errors):")
        for e in errors[:50]:
            print(f"  [FAIL] {e}")
        if len(errors) > 50:
            print(f"  ... and {len(errors) - 50} more errors.")
        return 1

    print("RESULT: ALL VALIDATION CHECKS PASSED.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
