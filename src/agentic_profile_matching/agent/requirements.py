import json
import cohere

from agentic_profile_matching.config import (
    COHERE_API_KEY,
    LLM_MODEL_NAME,
    LLM_TEMPERATURE,
)

from agentic_profile_matching.agent.schemas import JobRequirements


client = cohere.ClientV2(api_key=COHERE_API_KEY)

SYSTEM_PROMPT = """
You are a technical recruitment requirement extraction assistant.

Your responsibility is to extract structured job requirements
from recruiter messages.

Rules:

1. Extract the requested job role.
2. Separate mandatory skills from preferred skills.
3. Extract minimum and maximum experience in years.
4. If minimum experience is unspecified, use 0.
5. If maximum experience is unspecified, use null.
6. If the recruiter requests freshers only, set both
   minimum and maximum experience to 0.
7. Extract important technical keywords for BM25 search.
8. Exclude generic words such as developer, engineer,
   experience, years, candidate and required from keywords.
9. Do not invent skills or requirements.
10. Return empty lists for unspecified skill categories.
11. If the recruiter modifies existing requirements,
    preserve all unchanged requirements.
12. If the recruiter explicitly requests a completely
    different position, replace the previous requirements.
13. A skill cannot be both mandatory and preferred.
14. Update search keywords whenever requirements change.

Return a JSON object following the provided schema.
"""
def prepare_schema() -> dict:

    schema = JobRequirements.model_json_schema()

    def clean_schema(obj):

        if isinstance(obj, dict):
            return {
                key: clean_schema(value)
                for key, value in obj.items()
                if key not in {"minimum", "maximum"}
            }

        if isinstance(obj, list):
            return [clean_schema(item) for item in obj]

        return obj

    return clean_schema(schema)

def extract_requirements(
    jd: str,
    previous_requirements: dict | None = None,
) -> dict:

    if not jd.strip():
        raise ValueError("Job description cannot be empty")

    user_prompt = f"""
    Previous requirements:
    {json.dumps(previous_requirements or {}, indent=2)}

    Current recruiter message:
    {jd}

    Generate the complete updated requirements as JSON.
    """

    response = client.chat(
        model=LLM_MODEL_NAME,
        temperature=LLM_TEMPERATURE,
        messages=[
            {
                "role": "system",
                "content": SYSTEM_PROMPT,
            },
            {
                "role": "user",
                "content": user_prompt,
            },
        ],
        response_format={
            "type": "json_object",
            "schema": prepare_schema(),
        },
    )

    raw_response = response.message.content[0].text

    requirements = JobRequirements.model_validate_json(
        raw_response
    )

    return requirements.model_dump()