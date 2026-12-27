from langchain_core.messages import HumanMessage

from agentic_profile_matching.matching_agent import build_agent


agent = build_agent()

config = {
    "configurable": {
        "thread_id": "hr_demo_01"
    }
}


print("TalentMatch AI")
print("Type exit to quit.")


while True:

    query = input("\nHR: ").strip()

    if query.lower() == "exit":
        break

    if not query:
        continue

    try:

        result = agent.invoke(
            {
                "messages": [
                    HumanMessage(content=query)
                ]
            },
            config=config,
        )

        print("\nAction:", result["next_action"])

        print("\nAgent:", result["response"])

    except Exception as error:
        print("\nError:", error)