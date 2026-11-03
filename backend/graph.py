from langgraph.graph import StateGraph, START, END
from backend.state import SupportState
from backend.customer_simulator import generate_customer_message
from backend.intent_agent import analyze_customer
from backend.knowledge_agent import recommend_knowledge


def customer_simulator(state: SupportState) -> dict:
    message = generate_customer_message(
        scenario=state["scenario"],
        persona=state.get(
            "persona",
            "Frustrated customer",
        ),
        conversation_history=state.get(
            "conversation_history",
            [],
        ),
    )

    print("\n[DEBUG] CUSTOMER SIMULATOR")
    print("Customer message:", message)

    return {
        "customer_message": message
    }


def analyze_customer_debug(state: SupportState) -> dict:
    print("\n[DEBUG] INPUT TO INTENT AGENT")
    print("Customer message:", state.get("customer_message"))

    result = analyze_customer(state)

    print("\n[DEBUG] OUTPUT FROM INTENT AGENT")
    print("Intent:", result.get("intent"))
    print("Sentiment:", result.get("sentiment"))
    print("Emotion:", result.get("emotion"))
    print("Frustration:", result.get("frustration_level"))
    print("Satisfaction trend:", result.get("satisfaction_trend"))

    return result


def recommend_knowledge_debug(state: SupportState) -> dict:
    print("\n[DEBUG] INPUT TO KNOWLEDGE AGENT")
    print("Emotion:", state.get("emotion"))
    print("Frustration:", state.get("frustration_level"))
    print("Satisfaction trend:", state.get("satisfaction_trend"))

    result = recommend_knowledge(state)

    print("\n[DEBUG] KNOWLEDGE AGENT")
    print("Knowledge results:", len(result.get("retrieved_knowledge", [])))

    return result


def build_graph():
    workflow = StateGraph(SupportState)

    workflow.add_node(
        "customer_simulator",
        customer_simulator,
    )

    workflow.add_node(
        "analyze_customer",
        analyze_customer_debug,
    )

    workflow.add_node(
        "recommend_knowledge",
        recommend_knowledge_debug,
    )

    workflow.add_edge(
        START,
        "customer_simulator",
    )

    workflow.add_edge(
        "customer_simulator",
        "analyze_customer",
    )

    workflow.add_edge(
        "analyze_customer",
        "recommend_knowledge",
    )

    workflow.add_edge(
        "recommend_knowledge",
        END,
    )

    return workflow.compile()


support_graph = build_graph()

