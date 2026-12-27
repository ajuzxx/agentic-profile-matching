def calculate_score(candidate: dict, requirements: dict) -> dict:

    mandatory = candidate["mandatory"]
    preferred = candidate["preferred"]

    scores = {}
    total_weight = 0

    # Mandatory skills
    if requirements["must_have"]:

        scores["mandatory"] = (
            len(mandatory["matched"])
            / len(requirements["must_have"])
        ) * 40

        total_weight += 40

    # Experience already verified during eligibility
    if (
        requirements["minimum_experience"] > 0
        or requirements["maximum_experience"] is not None
    ):
        scores["experience"] = 25
        total_weight += 25

    # Preferred skills
    if requirements["nice_to_have"]:

        scores["preferred"] = (
            len(preferred["matched"])
            / len(requirements["nice_to_have"])
        ) * 15

        total_weight += 15

    # Practical evidence
    if requirements["must_have"]:

        practical_skills = []

        for skill, evidence in mandatory["evidence"].items():

            if any(
                item["section"] in {"projects", "experience"}
                for item in evidence
            ):
                practical_skills.append(skill)

        scores["practical"] = (
            len(practical_skills)
            / len(requirements["must_have"])
        ) * 20

        total_weight += 20

    final_score = (
        sum(scores.values()) / total_weight * 100
        if total_weight else 0
    )

    return {
        **candidate,
        "score": round(final_score, 2),
        "score_breakdown": scores,
        "total_weight": total_weight,
    }