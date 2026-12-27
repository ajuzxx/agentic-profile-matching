import uuid

import streamlit as st
from langchain_core.messages import HumanMessage

from agentic_profile_matching.matching_agent import build_agent


st.set_page_config(
    page_title="TalentMatch AI",
    page_icon="🎯",
    layout="wide",
)


@st.cache_resource
def load_agent():
    return build_agent()


agent = load_agent()


# Session management
if "thread_id" not in st.session_state:
    st.session_state.thread_id = str(uuid.uuid4())

if "messages" not in st.session_state:
    st.session_state.messages = []

if "result" not in st.session_state:
    st.session_state.result = {}


config = {
    "configurable": {
        "thread_id": st.session_state.thread_id
    }
}


# Sidebar
with st.sidebar:

    st.title("🎯 TalentMatch AI")

    st.caption("Intelligent recruitment assistant")

    if st.button("＋ New conversation", use_container_width=True):

        st.session_state.thread_id = str(uuid.uuid4())
        st.session_state.messages = []
        st.session_state.result = {}

        st.rerun()

    st.divider()

    result = st.session_state.result

    if result.get("requirements"):

        requirements = result["requirements"]

        st.subheader("Job Requirements")

        st.write(
            "**Role:**",
            requirements.get("job_role") or "Unspecified"
        )

        st.write("**Mandatory skills**")

        st.write(
            ", ".join(requirements["must_have"]) or "None"
        )

        st.write("**Preferred skills**")

        st.write(
            ", ".join(requirements["nice_to_have"]) or "None"
        )

        st.write(
            "**Minimum experience:**",
            requirements["minimum_experience"],
            "years"
        )

        st.divider()

        st.subheader("Screening Results")

        st.metric(
            "Retrieved candidates",
            len(result.get("retrieved_candidates", []))
        )

        st.metric(
            "Eligible candidates",
            len(result.get("eligible_candidates", []))
        )

        st.metric(
            "Shortlisted",
            len(result.get("shortlisted_candidates", []))
        )

        st.metric(
            "Needs review",
            len(result.get("review_candidates", []))
        )

    if result.get("match_report"):

        st.download_button(
            label="Download Match Report",
            data=result["match_report"],
            file_name="candidate_report.md",
            mime="text/markdown",
            use_container_width=True,
        )

    st.divider()

    st.caption("Powered by LangGraph, Cohere and ChromaDB")


# Main interface
st.title("TalentMatch AI")

st.caption(
    "Search resumes, compare candidates and generate "
    "evidence-backed screening reports."
)


if not st.session_state.messages:

    st.info(
        "Start by entering a job description or recruitment query."
    )

    col1, col2 = st.columns(2)

    with col1:

        st.markdown("#### Search candidates")

        st.code(
            "Find Python developers with Django "
            "and 3+ years of experience.",
            language=None,
        )

        st.markdown("#### Compare candidates")

        st.code(
            "Compare the top 3 candidates.",
            language=None,
        )

    with col2:

        st.markdown("#### Refine requirements")

        st.code(
            "Make AWS mandatory.",
            language=None,
        )

        st.markdown("#### Interview questions")

        st.code(
            "Generate interview questions for C086.",
            language=None,
        )


# Display conversation history
for message in st.session_state.messages:

    with st.chat_message(message["role"]):
        st.markdown(message["content"])


# Accept user input
if prompt := st.chat_input("Ask TalentMatch AI..."):

    st.session_state.messages.append({
        "role": "user",
        "content": prompt,
    })

    with st.chat_message("user"):
        st.markdown(prompt)

    try:

        with st.spinner("Processing your request..."):

            result = agent.invoke(
                {
                    "messages": [
                        HumanMessage(content=prompt)
                    ]
                },
                config=config,
            )

        response = result["response"]

        st.session_state.result = result

        st.session_state.messages.append({
            "role": "assistant",
            "content": response,
        })

        st.rerun()

    except Exception as error:

        st.error(f"Unable to process request: {error}")