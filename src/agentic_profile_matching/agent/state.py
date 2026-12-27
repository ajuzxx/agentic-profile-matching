from typing import TypedDict, Annotated

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


class AgentState(TypedDict, total=False):

    # Conversation history
    messages: Annotated[list[AnyMessage], add_messages]

    # Job requirements
    job_description: str
    requirements: dict

    # Retrieval
    search_keywords: list[str]
    retrieved_candidates: list[dict]

    # Candidate screening
    eligible_candidates: list[dict]
    ranked_candidates: list[dict]
    previous_rankings: list[dict]
    shortlisted_candidates: list[dict]

    # Deep analysis
    candidate_analysis: dict
    recommendations: dict

    # Reports
    match_report: str
    final_report: str

    # Human feedback
    user_feedback: str
    next_action: str

    review_candidates: list[dict]
    ineligible_candidates: list[dict]

    selected_candidates: list[str]
    top_n: int
    response: str

    filename: str
    keyword: str