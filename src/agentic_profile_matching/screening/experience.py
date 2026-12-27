"""Deterministic experience extraction from parsed resume profiles.

Extracts professional (full-time) experience and internship duration separately
using rule-based date parsing and summary fallback checks.

Does NOT access .env, external APIs, or ground truth data.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Dataset reference date (December 2026) for resolving Present / Current
REFERENCE_YEAR = 2026
REFERENCE_MONTH = 12
_REFERENCE_IDX = REFERENCE_YEAR * 12 + (REFERENCE_MONTH - 1)

# Canonical and alternate headings that contain employment or internship history
_EXPERIENCE_HEADINGS = frozenset({
    "experience",
    "work experience",
    "professional experience",
    "employment history",
    "career history",
    "employment",
    "internships",
    "internship experience",
    "relevant experience",
    "practical experience",
})

_INTERNSHIP_HEADINGS = frozenset({
    "internships",
    "internship experience",
})

# Non-experience headings used to stop scanning if parser merged sections into header
_NON_EXPERIENCE_HEADING_RE = re.compile(
    r"^\s*(?:education|academic background|academic qualifications|educational credentials|"
    r"projects|key projects|selected projects|technical projects|notable projects|"
    r"skills|technical skills|technical expertise|core competencies|tech stack|skills & tools|"
    r"certifications|licenses & certifications|professional certifications|credentials|"
    r"summary|professional summary|profile|career overview|about me|executive summary)\s*:?\s*$",
    re.IGNORECASE,
)

_EMBEDDED_EXP_HEADING_RE = re.compile(
    r"^\s*(internship experience|internships|work experience|professional experience|"
    r"employment history|career history|relevant experience|practical experience|"
    r"experience)\s*:?\s*$",
    re.IGNORECASE,
)

_MONTH_MAP: dict[str, int] = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

_MONTH_NAMES = "|".join(sorted(_MONTH_MAP.keys(), key=len, reverse=True))
_DASH_SEP = r"(?:\s*[-–—−‒‑―~]\s*|\s+(?:to|through|until|thru)\s+)"
_PRESENT_TOKEN = r"(?:present|current(?:ly)?|now|ongoing|to\s+date|till\s+date|today)"

# Full date-range regex supporting Month YYYY, MM/YYYY, YYYY-MM, and Present/Current
_RANGE_PATTERN = re.compile(
    rf"(?P<start>"
    rf"(?:{_MONTH_NAMES})\.?\s*,?\s+(?:19|20)\d{{2}}"
    rf"|\d{{1,2}}[/-](?:19|20)\d{{2}}"
    rf"|(?:19|20)\d{{2}}[/-]\d{{1,2}}"
    rf")"
    rf"{_DASH_SEP}"
    rf"(?P<end>"
    rf"{_PRESENT_TOKEN}"
    rf"|(?:{_MONTH_NAMES})\.?\s*,?\s+(?:19|20)\d{{2}}"
    rf"|\d{{1,2}}[/-](?:19|20)\d{{2}}"
    rf"|(?:19|20)\d{{2}}[/-]\d{{1,2}}"
    rf")",
    re.IGNORECASE,
)

# Year-only range fallback (e.g., "2020 - 2023" or "2022 - Present")
_YEAR_ONLY_RANGE_RE = re.compile(
    rf"(?<![\d/-])(?P<sy>(?:19|20)\d{{2}}){_DASH_SEP}(?P<ey>{_PRESENT_TOKEN}|(?:19|20)\d{{2}})(?![\d/-])",
    re.IGNORECASE,
)

# Detect clearly malformed month-year or numeric date ranges that _RANGE_PATTERN might skip
_MALFORMED_RANGE_RE = re.compile(
    rf"(?:"
    rf"(?:[A-Za-z]{{3,9}}\.?\s+(?:19|20)\d{{2}}|\d{{1,2}}[/-](?:19|20)\d{{2}}|(?:19|20)\d{{2}}[/-]\d{{1,2}})"
    rf"{_DASH_SEP}"
    rf"(?:[A-Za-z]{{3,10}}\.?(?:\s+(?:19|20)\d{{2}})?|\d{{1,2}}[/-](?:19|20)\d{{2}}|(?:19|20)\d{{2}}[/-]\d{{1,2}})"
    rf")",
    re.IGNORECASE,
)

_BULLET_PREFIX_RE = re.compile(r"^\s*(?:[-•*▪◦‣]|\d+[.)])\s+")

_INTERN_KEYWORD_RE = re.compile(
    r"\b(?:intern|internship|co-?op|trainee|apprentice|student\s+worker|summer\s+analyst)\b",
    re.IGNORECASE,
)

# Summary experience extraction patterns
_SUMMARY_YEARS_MONTHS_RE = re.compile(
    r"\b(?P<y>\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\s*(?:and|,)?\s*(?P<m>\d+)\s*(?:months?|mos?)\b"
    r"(?:\s+of\s+(?:\w+\s+){0,3}(?:experience|background))?",
    re.IGNORECASE,
)

_SUMMARY_EXPERIENCE_RE = re.compile(
    r"(?P<qual>over|more\s+than|nearly|almost|at\s+least|approx\.?|approximately|~)?\s*"
    r"(?P<num>\d+(?:\.\d+)?)\s*(?P<plus>\+)?\s*(?P<unit>years?|yrs?|months?|mos?)\s+"
    r"(?:of\s+)?(?:\w+\s+){0,3}?(?:experience|expertise|delivery\s+experience|production\s+experience)",
    re.IGNORECASE,
)

_SUMMARY_PAREN_RE = re.compile(
    r"\(\s*(?P<num>\d+(?:\.\d+)?)\s*(?P<plus>\+)?\s*(?P<unit>years?|yrs?|months?|mos?)(?:\s+exp(?:erience)?)?\s*\)",
    re.IGNORECASE,
)

_SUMMARY_ZERO_RE = re.compile(
    r"\b(?:zero|0|no\s+prior)\s+(?:years?\s+of\s+|professional\s+|full[- ]?time\s+|work\s+|industry\s+)?experience\b",
    re.IGNORECASE,
)

_SUMMARY_ENTRY_LEVEL_RE = re.compile(
    r"\b(?:recent\s+[\w.\s]{0,40}\s+graduate|entry[- ]level|aspiring\s+[\w\s]{1,30}|fresher)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class _DateInterval:
    start_idx: int
    end_idx: int
    is_internship: bool
    raw_line: str
    is_ambiguous: bool = False


@dataclass(frozen=True)
class _SummaryClaim:
    months: int
    is_lower_bound: bool
    raw_text: str


# ---------------------------------------------------------------------------
# Date Parsing Helpers
# ---------------------------------------------------------------------------

def _to_idx(year: int, month: int) -> int:
    return year * 12 + (month - 1)


def _parse_single_token(token: str) -> tuple[int, int] | None:
    """Parse a single date endpoint into (year, month), or None if malformed."""
    s = token.strip().rstrip(",").strip()
    if re.fullmatch(_PRESENT_TOKEN, s, re.IGNORECASE):
        return REFERENCE_YEAR, REFERENCE_MONTH

    # Month name + YYYY (e.g., "Jan 2022", "September, 2024", "Sept. 2023")
    m_named = re.fullmatch(rf"({_MONTH_NAMES})\.?\s*,?\s+((?:19|20)\d{{2}})", s, re.IGNORECASE)
    if m_named:
        month = _MONTH_MAP.get(m_named.group(1).lower())
        year = int(m_named.group(2))
        if month and 1 <= month <= 12:
            return year, month
        return None

    # MM/YYYY or MM-YYYY
    m_num = re.fullmatch(r"(\d{1,2})[/-]((?:19|20)\d{2})", s)
    if m_num:
        month = int(m_num.group(1))
        year = int(m_num.group(2))
        if 1 <= month <= 12:
            return year, month
        return None

    # YYYY-MM or YYYY/MM
    m_iso = re.fullmatch(r"((?:19|20)\d{2})[/-](\d{1,2})", s)
    if m_iso:
        year = int(m_iso.group(1))
        month = int(m_iso.group(2))
        if 1 <= month <= 12:
            return year, month
        return None

    return None


def _merge_intervals(intervals: list[_DateInterval]) -> list[tuple[int, int]]:
    """Merge overlapping and directly adjacent inclusive month intervals."""
    if not intervals:
        return []
    spans = sorted((iv.start_idx, iv.end_idx) for iv in intervals)
    merged: list[tuple[int, int]] = [spans[0]]
    for start, end in spans[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end + 1:
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))
    return merged


def _total_months(merged: list[tuple[int, int]]) -> int:
    return sum(end - start + 1 for start, end in merged)


# ---------------------------------------------------------------------------
# Section Extraction (Strictly Ignoring Education / Projects / Certifications)
# ---------------------------------------------------------------------------

def _collect_experience_blocks(profile: dict) -> list[tuple[str, bool]]:
    """Return list of (section_text, is_internship_section) from profile."""
    blocks: list[tuple[str, bool]] = []
    sections = profile.get("sections", [])
    if not isinstance(sections, list):
        return blocks

    for sec in sections:
        if not isinstance(sec, dict):
            continue
        heading = str(sec.get("heading", "")).strip().lower()
        content = str(sec.get("content", ""))
        if not content.strip():
            continue

        if heading in _EXPERIENCE_HEADINGS:
            blocks.append((content, heading in _INTERNSHIP_HEADINGS))
        elif heading == "header":
            # Recover experience/internship lines only if the parser accidentally
            # left an explicit experience heading inside the header block.
            lines = content.splitlines()
            capturing = False
            is_intern_sec = False
            captured: list[str] = []
            for ln in lines:
                m_exp = _EMBEDDED_EXP_HEADING_RE.match(ln)
                if m_exp:
                    if captured:
                        blocks.append(("\n".join(captured), is_intern_sec))
                        captured = []
                    capturing = True
                    h_norm = m_exp.group(1).strip().lower()
                    is_intern_sec = h_norm in _INTERNSHIP_HEADINGS
                    continue
                if capturing and _NON_EXPERIENCE_HEADING_RE.match(ln):
                    if captured:
                        blocks.append(("\n".join(captured), is_intern_sec))
                        captured = []
                    capturing = False
                    continue
                if capturing:
                    captured.append(ln)
            if captured:
                blocks.append(("\n".join(captured), is_intern_sec))

    return blocks


def _get_summary_text(profile: dict) -> str:
    sections = profile.get("sections", [])
    if not isinstance(sections, list):
        return ""
    parts = [
        str(sec.get("content", "")).strip()
        for sec in sections
        if isinstance(sec, dict) and str(sec.get("heading", "")).strip().lower() == "summary"
    ]
    return "\n".join(p for p in parts if p)


# ---------------------------------------------------------------------------
# Summary Experience Parsing
# ---------------------------------------------------------------------------

def _parse_summary_claims(summary_text: str) -> list[_SummaryClaim]:
    """Extract explicit numeric experience claims from summary prose."""
    if not summary_text.strip():
        return []
    # Flatten wrapped lines so regexes catch phrases split across PDF line breaks.
    flat = re.sub(r"\s+", " ", summary_text).strip()
    claims: list[_SummaryClaim] = []
    used_spans: list[tuple[int, int]] = []

    def overlaps(start: int, end: int) -> bool:
        return any(not (end <= s or start >= e) for s, e in used_spans)

    # 1. Compound "X years Y months"
    for m in _SUMMARY_YEARS_MONTHS_RE.finditer(flat):
        yrs = float(m.group("y"))
        mos = int(m.group("m"))
        total_m = int(round(yrs * 12)) + mos
        claims.append(_SummaryClaim(months=total_m, is_lower_bound=("+" in m.group(0)), raw_text=m.group(0).strip()))
        used_spans.append(m.span())

    # 2. Standard "N+ years of ... experience"
    for m in _SUMMARY_EXPERIENCE_RE.finditer(flat):
        if overlaps(*m.span()):
            continue
        num = float(m.group("num"))
        unit = m.group("unit").lower()
        months = int(round(num * 12)) if unit.startswith("y") else int(round(num))
        qual = (m.group("qual") or "").lower()
        is_lb = bool(m.group("plus")) or qual in {"over", "more than", "at least"}
        claims.append(_SummaryClaim(months=months, is_lower_bound=is_lb, raw_text=m.group(0).strip()))
        used_spans.append(m.span())

    # 3. Parenthesized duration e.g. "Full Stack Developer (1 year) experienced in..."
    for m in _SUMMARY_PAREN_RE.finditer(flat):
        if overlaps(*m.span()):
            continue
        num = float(m.group("num"))
        unit = m.group("unit").lower()
        months = int(round(num * 12)) if unit.startswith("y") else int(round(num))
        claims.append(_SummaryClaim(months=months, is_lower_bound=bool(m.group("plus")), raw_text=m.group(0).strip()))
        used_spans.append(m.span())

    # 4. Explicit zero/no prior experience
    if not claims:
        m_zero = _SUMMARY_ZERO_RE.search(flat)
        if m_zero:
            claims.append(_SummaryClaim(months=0, is_lower_bound=False, raw_text=m_zero.group(0).strip()))

    return claims


def _summary_conflicts_with_dates(claim: _SummaryClaim, emp_months: int) -> bool:
    if claim.is_lower_bound:
        # "4+ years" means roughly >= 48 months (allow small rounding tolerance of 3 mo,
        # and flag if actual dates are way higher, e.g. > 15 mo past the stated floor).
        return emp_months < claim.months - 3 or emp_months > claim.months + 15
    return abs(emp_months - claim.months) > 6


# ---------------------------------------------------------------------------
# Experience Section Date Extraction
# ---------------------------------------------------------------------------

def _is_entry_internship(
    line: str,
    prev_header_lines: list[str],
    is_internship_section: bool,
) -> bool:
    if is_internship_section:
        return True
    if _INTERN_KEYWORD_RE.search(line):
        return True
    # For 2-line entries (title on line N-1, date range on line N), inspect preceding header line(s)
    # when the date line itself doesn't contain a job title pipe separator.
    if "|" not in line and prev_header_lines:
        for prev in prev_header_lines[-2:]:
            if _INTERN_KEYWORD_RE.search(prev):
                return True
    return False


def _extract_intervals_from_block(
    block_text: str,
    is_internship_section: bool,
    evidence: list[str],
) -> tuple[list[_DateInterval], bool]:
    """Parse employment intervals from one experience block.

    Returns (intervals, encountered_issue).
    """
    intervals: list[_DateInterval] = []
    had_issue = False
    prev_header_lines: list[str] = []

    for raw_line in block_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        # Skip bullet points so years mentioned inside achievements aren't parsed as dates
        if _BULLET_PREFIX_RE.match(line):
            continue

        # Check explicit Month-Year / numeric ranges first
        range_matches = list(_RANGE_PATTERN.finditer(line))
        if range_matches:
            for rm in range_matches:
                start_parsed = _parse_single_token(rm.group("start"))
                end_parsed = _parse_single_token(rm.group("end"))
                if start_parsed is None or end_parsed is None:
                    had_issue = True
                    evidence.append(f"Malformed date range ignored: {line}")
                    continue
                s_idx = _to_idx(*start_parsed)
                e_idx = _to_idx(*end_parsed)
                if s_idx > e_idx:
                    had_issue = True
                    evidence.append(f"Reversed date range ignored (start after end): {line}")
                    continue
                if s_idx > _REFERENCE_IDX or e_idx > _REFERENCE_IDX:
                    had_issue = True
                    evidence.append(f"Future date beyond {REFERENCE_YEAR:04d}-{REFERENCE_MONTH:02d} ignored: {line}")
                    continue

                is_intern = _is_entry_internship(line, prev_header_lines, is_internship_section)
                intervals.append(_DateInterval(s_idx, e_idx, is_intern, line))
                kind = "internship" if is_intern else "full-time"
                evidence.append(f"Experience ({kind}): {line}")
            prev_header_lines = []
            continue

        # Fallback: year-only range (e.g., "2020 - 2023" or "2021 - Present") -> ambiguous
        ym = _YEAR_ONLY_RANGE_RE.search(line)
        if ym:
            sy = int(ym.group("sy"))
            ey_raw = ym.group("ey")
            if re.fullmatch(_PRESENT_TOKEN, ey_raw, re.IGNORECASE):
                ey, em = REFERENCE_YEAR, REFERENCE_MONTH
                sm = 1
            else:
                ey = int(ey_raw)
                sm, em = 1, 1
            s_idx = _to_idx(sy, sm)
            e_idx = _to_idx(ey, em)
            if sy > ey or s_idx > _REFERENCE_IDX or e_idx > _REFERENCE_IDX:
                had_issue = True
                evidence.append(f"Invalid year-only range ignored: {line}")
            else:
                # For year-only ranges like "2020 - 2023", treat span end as Dec of prior year
                # (i.e. ~36 months) when not Present, and always flag for manual review.
                if not re.fullmatch(_PRESENT_TOKEN, ey_raw, re.IGNORECASE) and ey > sy:
                    e_idx = _to_idx(ey - 1, 12)
                is_intern = _is_entry_internship(line, prev_header_lines, is_internship_section)
                intervals.append(_DateInterval(s_idx, e_idx, is_intern, line, is_ambiguous=True))
                had_issue = True
                kind = "internship" if is_intern else "full-time"
                evidence.append(f"Ambiguous year-only date range ({kind}): {line}")
            prev_header_lines = []
            continue

        # Detect malformed date range strings (e.g., "13/2022 - 05/2024", "Jnu 2022 - Mar 2024")
        mm = _MALFORMED_RANGE_RE.search(line)
        if mm:
            had_issue = True
            evidence.append(f"Malformed date range ignored: {line}")
            prev_header_lines = []
            continue

        # Track header lines for 2-line job entries (title/company on line above date)
        if not _EMBEDDED_EXP_HEADING_RE.match(line):
            prev_header_lines.append(line)
            if len(prev_header_lines) > 2:
                prev_header_lines.pop(0)

    return intervals, had_issue


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def extract_experience(profile: dict) -> dict:
    """Extract total professional experience and internship months from a parsed resume profile.

    Args:
        profile: Parsed candidate profile dict matching data/candidate_profiles.json format,
                 containing a "sections" list of {"heading": ..., "content": ...} dicts.

    Returns:
        Dictionary with keys:
        - total_experience_years: float | None
        - total_experience_months: int | None
        - internship_months: int
        - source: "employment_dates" | "summary" | "undetermined"
        - evidence: list[str]
        - needs_review: bool
    """
    evidence: list[str] = []
    needs_review = False

    if not isinstance(profile, dict):
        return {
            "total_experience_years": None,
            "total_experience_months": None,
            "internship_months": 0,
            "source": "undetermined",
            "evidence": ["Invalid profile input: expected dictionary"],
            "needs_review": True,
        }

    exp_blocks = _collect_experience_blocks(profile)
    all_intervals: list[_DateInterval] = []
    for block_text, is_intern_sec in exp_blocks:
        ivs, had_issue = _extract_intervals_from_block(block_text, is_intern_sec, evidence)
        all_intervals.extend(ivs)
        if had_issue:
            needs_review = True

    if any(iv.is_ambiguous for iv in all_intervals):
        needs_review = True

    full_time_intervals = [iv for iv in all_intervals if not iv.is_internship]
    intern_intervals = [iv for iv in all_intervals if iv.is_internship]

    ft_months = _total_months(_merge_intervals(full_time_intervals))
    intern_months = _total_months(_merge_intervals(intern_intervals))

    summary_text = _get_summary_text(profile)
    summary_claims = _parse_summary_claims(summary_text)

    # Check if summary has multiple mutually conflicting numeric claims
    distinct_summary_months = {c.months for c in summary_claims}
    summary_conflicted = len(distinct_summary_months) > 1
    if summary_conflicted:
        needs_review = True
        evidence.append(
            "Conflicting experience claims in summary: "
            + "; ".join(c.raw_text for c in summary_claims)
        )

    # Case 1: Reliable employment dates found (full-time or internship-only section)
    if all_intervals:
        if summary_claims and not summary_conflicted:
            primary_claim = summary_claims[0]
            if _summary_conflicts_with_dates(primary_claim, ft_months):
                needs_review = True
                evidence.append(
                    f"Conflict between employment dates ({ft_months} months full-time) "
                    f"and summary ('{primary_claim.raw_text}')"
                )
        return {
            "total_experience_years": round(ft_months / 12, 2),
            "total_experience_months": ft_months,
            "internship_months": intern_months,
            "source": "employment_dates",
            "evidence": evidence,
            "needs_review": needs_review,
        }

    # Case 2: No usable employment dates -> fallback to explicit summary experience
    if summary_claims:
        for claim in summary_claims:
            evidence.append(f"Summary experience claim: {claim.raw_text}")
        if summary_conflicted:
            return {
                "total_experience_years": None,
                "total_experience_months": None,
                "internship_months": intern_months,
                "source": "undetermined",
                "evidence": evidence,
                "needs_review": True,
            }
        chosen = summary_claims[0]
        return {
            "total_experience_years": round(chosen.months / 12, 2),
            "total_experience_months": chosen.months,
            "internship_months": intern_months,
            "source": "summary",
            "evidence": evidence,
            "needs_review": needs_review,
        }

    # Case 3: Missing or unusable experience info -> do NOT assume zero
    if not exp_blocks:
        evidence.append("No experience section found and no explicit experience duration in summary")
    else:
        evidence.append("Experience section present but no valid employment dates could be extracted")

    if summary_text and _SUMMARY_ENTRY_LEVEL_RE.search(summary_text):
        snippet = re.sub(r"\s+", " ", summary_text).strip()
        evidence.append(f"Entry-level/graduate wording in summary (not explicit numeric duration): {snippet}")

    return {
        "total_experience_years": None,
        "total_experience_months": None,
        "internship_months": intern_months,
        "source": "undetermined",
        "evidence": evidence,
        "needs_review": True,
    }
