import sqlite3
from functools import wraps
from time import perf_counter

from agentic_profile_matching.logger import log_event
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.sqlite import SqliteSaver
from langchain_core.messages import AIMessage

from agentic_profile_matching.config import MEMORY_DB

from agentic_profile_matching.agent.state import AgentState

from agentic_profile_matching.agent.router import router_node

from agentic_profile_matching.agent.interactive import (
    interactive_node,
)

from agentic_profile_matching.agent.nodes import (
    parse_jd_node,
    extract_requirements_node,
    search_resumes_node,
    eligibility_node,
    rank_candidates_node,
    deep_analysis_node,
    generate_report_node,
    file_tools_node,
)


def save_response_node(state: AgentState) -> dict:

    action = state["next_action"]

    if action in {"search", "refine"}:
        response = state["match_report"]
    else:
        response = state["response"]

    return {
        "response": response,
        "messages": [AIMessage(content=response)],
    }
def trace_node(func):

    @wraps(func)
    def wrapper(state):

        start = perf_counter()

        try:
            result = func(state)

            log_event("node_completed", {
                "node": func.__name__,
                "duration_seconds": round(
                    perf_counter() - start, 3
                ),
                "updated_fields": list(result.keys()),
                "action": result.get(
                    "next_action",
                    state.get("next_action"),
                ),
            })

            return result

        except Exception as error:

            log_event("node_failed", {
                "node": func.__name__,
                "error_type": type(error).__name__,
            })

            raise

    return wrapper

def build_agent():

    MEMORY_DB.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(
        str(MEMORY_DB),
        check_same_thread=False,
    )

    checkpointer = SqliteSaver(connection)

    graph = StateGraph(AgentState)

    # Register nodes
    nodes = {
        "router": router_node,
        "parse_jd": parse_jd_node,
        "extract_requirements": extract_requirements_node,
        "search_resumes": search_resumes_node,
        "eligibility": eligibility_node,
        "rank_candidates": rank_candidates_node,
        "deep_analysis": deep_analysis_node,
        "generate_report": generate_report_node,
        "interactive": interactive_node,
        "save_response": save_response_node,
        "file_tools": file_tools_node,
    }

    for name, function in nodes.items():
        graph.add_node(name, trace_node(function))

    # Entry point
    graph.add_edge(START, "router")

    # Conditional routing
    graph.add_conditional_edges(
        "router",
        lambda state: state["next_action"],
        {
            "search": "parse_jd",
            "refine": "parse_jd",
            "compare": "interactive",
            "interview": "interactive",
            "explain": "interactive",
            "finalize": "interactive",
            "list_files": "file_tools",
            "read_file": "file_tools",
            "search_file": "file_tools",
            "export": "file_tools",
        },
    )

    # Screening pipeline
    graph.add_edge("parse_jd", "extract_requirements")
    graph.add_edge("extract_requirements", "search_resumes")
    graph.add_edge("search_resumes", "eligibility")
    graph.add_edge("eligibility", "rank_candidates")
    graph.add_edge("rank_candidates", "deep_analysis")
    graph.add_edge("deep_analysis", "generate_report")
    graph.add_edge("file_tools", "save_response")

    # Save conversation
    graph.add_edge("generate_report", "save_response")
    graph.add_edge("interactive", "save_response")
    graph.add_edge("save_response", END)

    return graph.compile(checkpointer=checkpointer)