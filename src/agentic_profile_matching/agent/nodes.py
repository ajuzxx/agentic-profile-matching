import json
from collections import defaultdict
from functools import lru_cache

from agentic_profile_matching.agent.requirements import extract_requirements
from agentic_profile_matching.agent.state import AgentState
from agentic_profile_matching.config import (
    CANDIDATE_PROFILES_PATH,
    CHUNKS_PATH,
    TOP_K_CANDIDATES,
)
from agentic_profile_matching.screening.report import (
    generate_report,
    explain_ranking_changes,
)
from agentic_profile_matching.retrieval.hybrid_search import HybridSearch
from agentic_profile_matching.screening.analysis import analyze_candidates
from agentic_profile_matching.screening.eligibility import verify_eligibility
from agentic_profile_matching.screening.scoring import calculate_score
from agentic_profile_matching.agent.file_tools import (
    list_files,
    read_file,
    search_in_file,
    write_file,
)

def parse_jd_node(state: AgentState) -> dict:

    latest_message = state["messages"][-1]

    jd = latest_message.content.strip()

    if not jd:
        raise ValueError("Job description cannot be empty")

    return {
        "job_description": jd,
    }
def extract_requirements_node(state: AgentState) -> dict:

    jd = state["job_description"]

    previous = (
        state.get("requirements")
        if state.get("next_action") == "refine"
        else None
    )

    requirements = extract_requirements(
        jd,
        previous_requirements=previous,
    )

    return {
        "requirements": requirements,
        "search_keywords": requirements["search_keywords"],
    }
@lru_cache(maxsize=1)
def get_searcher() -> HybridSearch:
    return HybridSearch()

def search_resumes_node(state: AgentState) -> dict:

    searcher = get_searcher()

    requirements = state["requirements"]

    role = requirements["job_role"] or ""

    skills = requirements["must_have"]

    preferred = requirements["nice_to_have"]

    query = (
        f"{role} with {' '.join(skills)} experience. "
        f"Preferred skills: {' '.join(preferred)}. "
        f"Minimum experience: "
        f"{requirements['minimum_experience']} years."
    )

    results = searcher.search(
        query=query,
        keywords=state["search_keywords"],
    )

    candidates = searcher.group_candidates(results)

    return {
        "retrieved_candidates": candidates,
    }
@lru_cache(maxsize=1)
def load_candidate_data():

    with CHUNKS_PATH.open("r", encoding="utf-8") as file:
        chunks = json.load(file)

    with CANDIDATE_PROFILES_PATH.open("r", encoding="utf-8") as file:
        profiles = json.load(file)

    grouped_chunks = defaultdict(list)

    for chunk in chunks:

        candidate_id = chunk["metadata"]["candidate_id"]

        grouped_chunks[candidate_id].append(chunk)

    return profiles, grouped_chunks

def eligibility_node(state: AgentState) -> dict:

    profiles, grouped_chunks = load_candidate_data()

    eligible = []
    review = []
    ineligible = []

    for candidate_id, profile in profiles.items():

        result = verify_eligibility(
            profile,
            grouped_chunks[candidate_id],
            state["requirements"],
        )

        if result["status"] == "eligible":
            eligible.append(result)

        elif result["status"] == "needs_review":
            review.append(result)

        else:
            ineligible.append(result)

    return {
        "eligible_candidates": eligible,
        "review_candidates": review,
        "ineligible_candidates": ineligible,
    }


def rank_candidates_node(state: AgentState) -> dict:

    ranked = []

    retrieval_scores = {
        candidate["candidate_id"]: candidate["retrieval_score"]
        for candidate in state["retrieved_candidates"]
    }

    for candidate in state["eligible_candidates"]:

        scored = calculate_score(
            candidate,
            state["requirements"],
        )

        scored["retrieval_score"] = retrieval_scores.get(
            candidate["candidate_id"], 0
        )

        ranked.append(scored)

    ranked.sort(
        key=lambda item: (
            item["score"],
            item["retrieval_score"],
        ),
        reverse=True,
    )

    return {
        "previous_rankings": state.get("ranked_candidates", []),
        "ranked_candidates": ranked,
        "shortlisted_candidates": ranked[:TOP_K_CANDIDATES],
    }
def deep_analysis_node(state: AgentState) -> dict:

    profiles, _ = load_candidate_data()

    analysis = analyze_candidates(
        state["shortlisted_candidates"],
        profiles,
        state["requirements"],
    )

    return {
        "candidate_analysis": analysis,
        "recommendations": {
            cid: details["recommendation"]
            for cid, details in analysis.items()
        },
    }
def generate_report_node(state: AgentState) -> dict:

    report = generate_report(
        state["shortlisted_candidates"],
        state["candidate_analysis"],
    )

    if state.get("next_action") == "refine":

        changes = explain_ranking_changes(
            previous=state.get("previous_rankings", []),
            current=state["shortlisted_candidates"],
            feedback=state["user_feedback"],
            excluded=(
                state["review_candidates"]
                + state["ineligible_candidates"]
            ),
        )

        report = changes + "\n\n" + report

    return {
        "match_report": report,
    }

def file_tools_node(state: AgentState) -> dict:

    action = state["next_action"]

    filename = state.get("filename", "")
    keyword = state.get("keyword", "")

    try:

        if action == "list_files":

            files = list_files()

            response = (
                f"### Available Resumes ({len(files)})\n\n"
                + "\n".join(f"- {file}" for file in files)
            )

        elif action == "read_file":

            response = read_file(filename)

        elif action == "search_file":

            matches = search_in_file(filename, keyword)

            response = (
                "\n\n".join(matches)
                if matches
                else "No matching content found."
            )

        elif action == "export":

            report = state.get("match_report")

            if not report:
                return {"response": "Generate a report first."}

            saved_file = write_file(report)

            response = f"Report saved to data/reports/{saved_file}"

        else:
            response = "Unsupported file operation."

    except (ValueError, OSError) as error:
        response = str(error)

    return {"response": response}