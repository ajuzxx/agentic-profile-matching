"""Unit tests and 100-candidate evaluation script for experience extraction.

Usage:
    uv run python scripts/test_experience.py

Note:
    Ground truth (data/ground_truth/candidates.json) is ONLY accessed inside
    this evaluation script, never by the extraction module itself.
    Does NOT access .env or make external API calls.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

from agentic_profile_matching.screening.experience import extract_experience

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROFILES_PATH = PROJECT_ROOT / "data" / "candidate_profiles.json"
GROUND_TRUTH_PATH = PROJECT_ROOT / "data" / "ground_truth" / "candidates.json"


# ---------------------------------------------------------------------------
# Unit Tests (Edge Cases)
# ---------------------------------------------------------------------------

class TestExperienceExtraction(unittest.TestCase):
    def test_overlapping_jobs_merged_no_double_counting(self) -> None:
        profile = {
            "sections": [
                {
                    "heading": "experience",
                    "content": (
                        "Senior Engineer | Alpha Corp | Jan 2022 - Dec 2024\n"
                        "- Built core APIs.\n"
                        "Consultant | Beta Labs | Jun 2023 - Jun 2025\n"
                        "- Advised architecture."
                    ),
                }
            ]
        }
        res = extract_experience(profile)
        # Merged span: Jan 2022 - Jun 2025 = 42 months (not 36 + 25 = 61)
        self.assertEqual(res["total_experience_months"], 42)
        self.assertEqual(res["total_experience_years"], 3.5)
        self.assertEqual(res["internship_months"], 0)
        self.assertEqual(res["source"], "employment_dates")
        self.assertFalse(res["needs_review"])

    def test_shared_boundary_month_not_double_counted(self) -> None:
        profile = {
            "sections": [
                {
                    "heading": "Work Experience",
                    "content": (
                        "Engineer | Acme | Jan 2023 – Jun 2024\n"
                        "Lead Engineer | Orbit | Jun 2024 — Dec 2025"
                    ),
                }
            ]
        }
        res = extract_experience(profile)
        # Jan 2023 - Dec 2025 inclusive = 36 months (June 2024 counted once)
        self.assertEqual(res["total_experience_months"], 36)
        self.assertEqual(res["total_experience_years"], 3.0)
        self.assertFalse(res["needs_review"])

    def test_internships_tracked_separately(self) -> None:
        profile = {
            "sections": [
                {
                    "heading": "experience",
                    "content": (
                        "Software Engineer | Nova Tech | Jan 2025 - Present\n"
                        "- Mentored 2 interns on unit testing.\n"
                        "Software Engineering Intern | Vertex Labs | May 2024 - Aug 2024\n"
                        "- Built internal dashboards."
                    ),
                }
            ]
        }
        res = extract_experience(profile)
        # Full-time: Jan 2025 - Dec 2026 = 24 months (not fooled by "Mentored 2 interns")
        # Internship: May 2024 - Aug 2024 = 4 months
        self.assertEqual(res["total_experience_months"], 24)
        self.assertEqual(res["total_experience_years"], 2.0)
        self.assertEqual(res["internship_months"], 4)
        self.assertFalse(res["needs_review"])

    def test_two_line_internship_entry(self) -> None:
        profile = {
            "sections": [
                {
                    "heading": "Practical Experience",
                    "content": (
                        "AI Research Intern — Lumen Media (Seattle, WA)\n"
                        "  Jul 2026 - Sep 2026\n"
                        "  - Trained baseline models."
                    ),
                }
            ]
        }
        res = extract_experience(profile)
        self.assertEqual(res["total_experience_months"], 0)
        self.assertEqual(res["total_experience_years"], 0.0)
        self.assertEqual(res["internship_months"], 3)
        self.assertEqual(res["source"], "employment_dates")
        self.assertFalse(res["needs_review"])

    def test_missing_dates_without_summary_returns_none_and_review(self) -> None:
        profile = {
            "sections": [
                {"heading": "skills", "content": "Python, Django, PostgreSQL"},
                {"heading": "education", "content": "B.Tech CS (2020 - 2024)"},
                {"heading": "projects", "content": "Search App (Jan 2023 - Dec 2025)"},
                {"heading": "certifications", "content": "AWS Certified (2024 - 2027)"},
            ]
        }
        res = extract_experience(profile)
        # Must ignore education/project/cert dates and NOT assume zero
        self.assertIsNone(res["total_experience_months"])
        self.assertIsNone(res["total_experience_years"])
        self.assertEqual(res["internship_months"], 0)
        self.assertEqual(res["source"], "undetermined")
        self.assertTrue(res["needs_review"])

    def test_missing_dates_uses_explicit_summary_fallback(self) -> None:
        profile = {
            "sections": [
                {
                    "heading": "summary",
                    "content": "Backend engineer with 5 years of experience building distributed APIs.",
                },
                {"heading": "education", "content": "B.S. CS (2017 - 2021)"},
            ]
        }
        res = extract_experience(profile)
        self.assertEqual(res["total_experience_months"], 60)
        self.assertEqual(res["total_experience_years"], 5.0)
        self.assertEqual(res["source"], "summary")
        self.assertFalse(res["needs_review"])
        self.assertTrue(any("5 years" in e for e in res["evidence"]))

    def test_conflicting_summary_vs_dates_flagged(self) -> None:
        profile = {
            "sections": [
                {
                    "heading": "summary",
                    "content": "Senior engineer with 8 years of experience leading cloud teams.",
                },
                {
                    "heading": "experience",
                    "content": "Software Engineer | Cloud Co | Jan 2024 - Current",
                },
            ]
        }
        res = extract_experience(profile)
        # Jan 2024 - Dec 2026 = 36 months, summary claims 8 years (96 months) -> conflict!
        self.assertEqual(res["total_experience_months"], 36)
        self.assertEqual(res["total_experience_years"], 3.0)
        self.assertEqual(res["source"], "employment_dates")
        self.assertTrue(res["needs_review"])
        self.assertTrue(any("Conflict" in e for e in res["evidence"]))

    def test_conflicting_multiple_summary_claims_flagged(self) -> None:
        profile = {
            "sections": [
                {
                    "heading": "summary",
                    "content": "Engineer with 3 years of backend experience and 7 years of management experience.",
                }
            ]
        }
        res = extract_experience(profile)
        self.assertIsNone(res["total_experience_months"])
        self.assertIsNone(res["total_experience_years"])
        self.assertEqual(res["source"], "undetermined")
        self.assertTrue(res["needs_review"])

    def test_full_month_names_numeric_and_dashes(self) -> None:
        profile = {
            "sections": [
                {
                    "heading": "Employment History",
                    "content": (
                        "Developer | One | September 2023 to March 2025\n"
                        "Developer | Two | 04/2025 – 2026-12"
                    ),
                }
            ]
        }
        res = extract_experience(profile)
        # Sep 2023 - Dec 2026 inclusive = 40 months
        self.assertEqual(res["total_experience_months"], 40)
        self.assertEqual(res["source"], "employment_dates")
        self.assertFalse(res["needs_review"])

    def test_malformed_reversed_and_future_dates_handled_gracefully(self) -> None:
        profile = {
            "sections": [
                {
                    "heading": "experience",
                    "content": (
                        "Bad Month | Co A | 13/2022 - 05/2024\n"
                        "Typo Month | Co B | Jnu 2021 - Mar 2022\n"
                        "Reversed | Co C | Aug 2024 - Jan 2023\n"
                        "Future | Co D | Jan 2025 - Mar 2027"
                    ),
                }
            ]
        }
        res = extract_experience(profile)
        self.assertIsNone(res["total_experience_months"])
        self.assertIsNone(res["total_experience_years"])
        self.assertEqual(res["source"], "undetermined")
        self.assertTrue(res["needs_review"])
        self.assertGreaterEqual(len(res["evidence"]), 4)

    def test_year_only_range_flagged_as_ambiguous(self) -> None:
        profile = {
            "sections": [
                {
                    "heading": "experience",
                    "content": "Analyst | Data Inc | 2021 - 2024",
                }
            ]
        }
        res = extract_experience(profile)
        self.assertEqual(res["total_experience_months"], 36)
        self.assertEqual(res["source"], "employment_dates")
        self.assertTrue(res["needs_review"])

    def test_missing_experience_with_entry_level_summary_not_assumed_zero(self) -> None:
        profile = {
            "sections": [
                {
                    "heading": "summary",
                    "content": "Motivated entry-level engineer eager to launch a software career.",
                },
                {"heading": "education", "content": "B.S. CS (2026)"},
            ]
        }
        res = extract_experience(profile)
        self.assertIsNone(res["total_experience_months"])
        self.assertIsNone(res["total_experience_years"])
        self.assertEqual(res["source"], "undetermined")
        self.assertTrue(res["needs_review"])

    def test_embedded_internship_section_in_header_recovered(self) -> None:
        profile = {
            "sections": [
                {
                    "heading": "header",
                    "content": (
                        "Jane Doe\nAustin, TX | jane@example.com\n"
                        "INTERNSHIP EXPERIENCE\n"
                        "Backend Intern | Helios Health | Apr 2026 - Jul 2026\n"
                        "- Built ETL pipelines."
                    ),
                }
            ]
        }
        res = extract_experience(profile)
        self.assertEqual(res["total_experience_months"], 0)
        self.assertEqual(res["total_experience_years"], 0.0)
        self.assertEqual(res["internship_months"], 4)
        self.assertEqual(res["source"], "employment_dates")
        self.assertFalse(res["needs_review"])


# ---------------------------------------------------------------------------
# Dataset Evaluation Against Ground Truth
# ---------------------------------------------------------------------------

def evaluate_dataset() -> dict:
    profiles: dict[str, dict] = json.loads(PROFILES_PATH.read_text(encoding="utf-8"))
    gt_data = json.loads(GROUND_TRUTH_PATH.read_text(encoding="utf-8"))
    gt_by_id: dict[str, dict] = {c["candidate_id"]: c for c in gt_data["candidates"]}

    total = len(profiles)
    exact_matches = 0
    within_one_month = 0
    incorrect = 0
    undetermined = 0
    review_needed: list[str] = []
    mismatches: list[dict] = []

    for cid in sorted(profiles):
        profile = profiles[cid]
        gt = gt_by_id[cid]
        expected_ft = gt["total_experience_months"]
        expected_intern = sum(
            w["duration_months"]
            for w in gt["work_experience"]
            if w["employment_type"] == "Internship"
        )

        extracted = extract_experience(profile)
        got_ft = extracted["total_experience_months"]
        got_intern = extracted["internship_months"]

        if extracted["needs_review"]:
            review_needed.append(cid)

        if got_ft is None:
            undetermined += 1
            mismatches.append({
                "candidate_id": cid,
                "status": "undetermined",
                "expected_months": expected_ft,
                "extracted_months": None,
                "expected_intern_months": expected_intern,
                "extracted_intern_months": got_intern,
                "source": extracted["source"],
                "needs_review": extracted["needs_review"],
                "evidence": extracted["evidence"],
            })
            continue

        diff = abs(got_ft - expected_ft)
        intern_ok = got_intern == expected_intern

        if diff == 0 and intern_ok:
            exact_matches += 1
            within_one_month += 1
        elif diff <= 1 and intern_ok:
            within_one_month += 1
            mismatches.append({
                "candidate_id": cid,
                "status": "within_1_month",
                "expected_months": expected_ft,
                "extracted_months": got_ft,
                "expected_intern_months": expected_intern,
                "extracted_intern_months": got_intern,
                "source": extracted["source"],
                "needs_review": extracted["needs_review"],
                "evidence": extracted["evidence"],
            })
        else:
            incorrect += 1
            mismatches.append({
                "candidate_id": cid,
                "status": "incorrect",
                "expected_months": expected_ft,
                "extracted_months": got_ft,
                "expected_intern_months": expected_intern,
                "extracted_intern_months": got_intern,
                "source": extracted["source"],
                "needs_review": extracted["needs_review"],
                "evidence": extracted["evidence"],
            })

    print("=" * 72)
    print("EXPERIENCE EXTRACTION EVALUATION REPORT")
    print("=" * 72)
    print(f"Total profiles evaluated:         {total}")
    print(f"Exact matches:                    {exact_matches}")
    print(f"Matches within one month:         {within_one_month}")
    print(f"Incorrect predictions:            {incorrect}")
    print(f"Undetermined experience:          {undetermined}")
    print(f"Candidates requiring review:      {len(review_needed)}")
    if review_needed:
        print(f"  Review IDs: {review_needed}")
    print()

    if mismatches:
        print(f"Individual Mismatches / Undetermined ({len(mismatches)}):")
        for m in mismatches:
            ext_label = "None" if m["extracted_months"] is None else f"{m['extracted_months']}m"
            print(
                f"  {m['candidate_id']} [{m['status']}] "
                f"expected={m['expected_months']}m (intern={m['expected_intern_months']}m) | "
                f"extracted={ext_label} (intern={m['extracted_intern_months']}m) | "
                f"source={m['source']} | needs_review={m['needs_review']}"
            )
            for ev in m["evidence"]:
                print(f"      evidence: {ev}")
    else:
        print("No mismatches.")

    return {
        "total": total,
        "exact_matches": exact_matches,
        "within_one_month": within_one_month,
        "incorrect": incorrect,
        "undetermined": undetermined,
        "review_needed": review_needed,
        "mismatches": mismatches,
    }


def main() -> int:
    print("Running unit tests...")
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestExperienceExtraction)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    print()
    stats = evaluate_dataset()
    if not result.wasSuccessful():
        return 1
    if stats["incorrect"] > 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
