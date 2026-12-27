import re


SKILL_ALIASES = {
    "javascript": ["javascript", "js", "es6"],
    "typescript": ["typescript", "ts"],
    "python": ["python", "python3"],
    "postgresql": ["postgresql", "postgres"],
    "react": ["react", "react.js", "reactjs"],
    "node.js": ["node.js", "nodejs"],
    "kubernetes": ["kubernetes", "k8s"],
    "machine learning": ["machine learning", "ml"],
    "scikit-learn": ["scikit-learn", "sklearn"],
    "spring boot": ["spring boot", "springboot"],
    "tailwind css": ["tailwind css", "tailwind"],
    "aws": ["aws", "amazon web services"],
    "ci/cd": ["ci/cd", "ci-cd"],
    "html": ["html", "html5"],
    "css": ["css", "css3"],
}
def normalize_skill(skill: str) -> str:

    skill = skill.lower().strip()

    for canonical, aliases in SKILL_ALIASES.items():

        if skill in aliases:
            return canonical

    return skill

def contains_skill(text: str, skill: str) -> bool:

    canonical = normalize_skill(skill)

    aliases = SKILL_ALIASES.get(
        canonical,
        [canonical],
    )

    for alias in aliases:

        pattern = rf"(?<!\w){re.escape(alias)}(?!\w)"

        if re.search(pattern, text, re.IGNORECASE):
            return True

    return False

def match_skills(
    chunks: list[dict],
    required_skills: list[str],
) -> dict:

    matched = []
    missing = []
    evidence = {}

    for skill in required_skills:

        skill_evidence = []

        for chunk in chunks:

            if contains_skill(chunk["text"], skill):

                skill_evidence.append({
                    "chunk_id": chunk["id"],
                    "section": chunk["metadata"]["section"],
                    "source": chunk["metadata"]["source"],
                })

        if skill_evidence:

            matched.append(skill)
            evidence[skill] = skill_evidence

        else:
            missing.append(skill)

    return {
        "matched": matched,
        "missing": missing,
        "evidence": evidence,
    }