from .skills import match_skills
from .experience import extract_experience

def verify_eligibility(
    profile: dict,
    chunks: list[dict],
    requirements: dict,
) -> dict:

    mandatory = match_skills(
        chunks,
        requirements["must_have"],
    )

    preferred = match_skills(
        chunks,
        requirements["nice_to_have"],
    )

    experience = extract_experience(profile)

    months = experience["total_experience_months"]

    minimum = requirements["minimum_experience"]
    maximum = requirements["maximum_experience"]

    failures = []
    review_reasons = []

    # Check mandatory skill evidence
    if mandatory["missing"]:

        missing = ", ".join(mandatory["missing"])

        review_reasons.append(
            f"Missing evidence for mandatory skills: {missing}"
        )

    # Check experience requirements
    if minimum > 0 or maximum is not None:

        if months is None or experience["needs_review"]:

            review_reasons.append(
                "Experience requires manual verification"
            )

        else:

            if months < minimum * 12:
                failures.append(
                    f"Below minimum experience of {minimum} years"
                )

            if maximum is not None and months > maximum * 12:
                failures.append(
                    f"Exceeds maximum experience of {maximum} years"
                )

    # Determine screening status
    if failures:
        status = "ineligible"

    elif review_reasons:
        status = "needs_review"

    else:
        status = "eligible"

    return {
        "candidate_id": profile["candidate_id"],
        "source": profile["source"],
        "mandatory": mandatory,
        "preferred": preferred,
        "experience": experience,
        "status": status,
        "failures": failures,
        "review_reasons": review_reasons,
    }