def generate_report(
    candidates: list[dict],
    analysis: dict,
) -> str:

    if not candidates:
        return "No candidates met the verified requirements."

    report = ["## Candidate Match Report"]

    report.append(
        f"Total shortlisted candidates: {len(candidates)}"
    )

    for rank, candidate in enumerate(candidates, start=1):

        candidate_id = candidate["candidate_id"]

        details = analysis[candidate_id]

        experience = candidate["experience"][
            "total_experience_years"
        ]

        report.append(
            f"### {rank}. {candidate_id} — {candidate['score']}%"
        )

        report.append(f"**Experience:** {experience} years")

        report.append(
            f"**Role relevance:** {details['role_relevance']}"
        )

        report.append(
            f"**Strengths:** {', '.join(details['strengths'])}"
        )

        report.append(
            f"**Gaps:** {', '.join(details['gaps']) or 'None identified'}"
        )

        report.append(
            f"**Improvements:** {', '.join(details['improvements'])}"
        )

        report.append(
            f"**Recommendation:** {details['recommendation']}"
        )

        report.append(f"**Reason:** {details['reason']}")

        report.append(f"**Source:** {candidate['source']}")

        evidence = candidate["mandatory"]["evidence"]

        for skill, references in evidence.items():

            chunk_ids = [
                item["chunk_id"]
                for item in references
            ]

            report.append(
                f"- {skill}: {', '.join(chunk_ids)}"
            )

        report.append("---")

    report.append(
        "Recommendations require final human review."
    )

    return "\n\n".join(report)


def explain_ranking_changes(
    previous: list[dict],
    current: list[dict],
    feedback: str,
    excluded: list[dict],
) -> str:

    old_ranks = {
        candidate["candidate_id"]: rank
        for rank, candidate in enumerate(previous[:10], start=1)
    }

    new_ranks = {
        candidate["candidate_id"]: rank
        for rank, candidate in enumerate(current, start=1)
    }

    exclusion_reasons = {
        candidate["candidate_id"]: (
            candidate["failures"] + candidate["review_reasons"]
        )
        for candidate in excluded
    }

    report = [
        "## Ranking Changes",
        f"**Updated request:** {feedback}",
        "",
        "| Candidate | Previous Rank | New Rank |",
        "|---|---|---|",
    ]

    for cid, rank in new_ranks.items():

        old_rank = old_ranks.get(cid, "New")

        report.append(
            f"| {cid} | {old_rank} | {rank} |"
        )

    removed = old_ranks.keys() - new_ranks.keys()

    for cid in sorted(removed):

        report.append(
            f"| {cid} | {old_ranks[cid]} | Removed |"
        )

    if removed:

        report.append("\n### Reasons for Removal")

        for cid in sorted(removed):

            reasons = exclusion_reasons.get(
                cid,
                ["Outside the updated top 10"],
            )

            report.append(
                f"- **{cid}:** {', '.join(reasons)}"
            )

    return "\n".join(report)