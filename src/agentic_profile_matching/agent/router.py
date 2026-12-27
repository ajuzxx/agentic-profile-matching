import json

from agentic_profile_matching.agent.requirements import client

from agentic_profile_matching.config import (
    LLM_MODEL_NAME,
    LLM_TEMPERATURE,
)

from agentic_profile_matching.agent.state import AgentState


ROUTER_PROMPT = """
You are an intent classifier for a recruitment assistant.

Classify the user's message into exactly one action:

search:
A new candidate search or completely new job description.

refine:
Modify existing requirements, skills, experience or preferences.

compare:
Compare shortlisted candidates.

interview:
Generate interview or screening questions.

explain:
Explain candidate selection, scores or ranking differences.

finalize:
Generate the final hiring recommendation report.

list_files:
List all available resume files.

read_file:
Read or display a specific candidate's resume.

search_file:
Search for a keyword inside a specific resume.

export:
Save the current match report to a file.

For file operations also return these JSON fields:

"filename": "C086.pdf",
"keyword": "Django"

Use empty strings when these fields are unnecessary.

Return JSON only.

Example:
{
    "action": "compare",
    "candidate_ids": ["C086", "C092"],
    "top_n": 3
}

Rules:
- Extract explicitly mentioned candidate IDs.
- If no candidate IDs are provided, return an empty list.
- Extract the requested number of candidates.
- Default top_n to 3.
- Never invent candidate IDs.
"""

def router_node(state: AgentState) -> dict:

    message = state["messages"][-1].content



    response = client.chat(
        model=LLM_MODEL_NAME,
        temperature=LLM_TEMPERATURE,
        messages=[
            {
                "role": "system",
                "content": ROUTER_PROMPT,
            },
            {
                "role": "user",
                "content": message,
            },
        ],
        response_format={"type": "json_object"},
    )

    result = json.loads(response.message.content[0].text)

    allowed =  {
        "search",
        "refine",
        "compare",
        "interview",
        "explain",
        "finalize",
        "list_files",
        "read_file",
        "search_file",
        "export",
    }

    action = result.get("action")

    if action not in allowed:
        raise ValueError("Invalid routing action")

    return {
        "next_action": action,
        "selected_candidates": result.get("candidate_ids") or [],
        "top_n": max(1, min(int(result.get("top_n") or 3), 10)),
        "user_feedback": message,
        "filename": result.get("filename") or "",
        "keyword": result.get("keyword") or "",
    }