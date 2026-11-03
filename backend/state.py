from typing import TypedDict

class SupportState(TypedDict):
    # Session information
    session_id: str
    mode: str
    scenario: str
    persona: str

    # Customer interaction
    customer_message: str
    conversation_history: list[dict[str, str]]
    session_complete: bool

    # Agent 1: Customer Simulator
    # Generates realistic customer messages.

    # Agent 2: Intent and Sentiment Analysis
    intent: str
    sentiment: str
    emotion: str
    frustration_level: int
    satisfaction_trend: str

    # Agent 3: Knowledge Recommendation
    retrieved_knowledge: list[dict[str, object]]

    # Agent 4: Coaching and Response Suggestion
    suggested_response: str
    coaching_tips: list[str]
    tone_feedback: str

    # Agent 5: Escalation Risk Monitor
    escalation_risk: str
    escalation_score: int
    escalation_reason: str
    intervention: str

    # Agent 6: Post-Interaction Summary
    summary: str
    sentiment_journey: str
    resolution_quality_score: int
    improvement_recommendations: list[str]

