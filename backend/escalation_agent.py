"""Explainable escalation-risk monitor for the AI Support Coaching Assistant.

High-risk routing is deliberately separate from the numeric score: an explicit
request for a senior/supervisor and a repeated serious service failure must
raise an alert even when the sentiment model underestimates frustration.
"""

import re

HIGH_RISK_THRESHOLD = 65
MEDIUM_RISK_THRESHOLD = 30

_STOP = {
    "the", "and", "for", "that", "this", "with", "from", "have", "has",
    "had", "was", "were", "are", "you", "your", "our", "but", "not",
    "been", "just", "about", "would", "could", "should", "will", "can",
    "please", "order", "parcel", "customer", "issue", "problem",
}


def _tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2 and w not in _STOP}


def _history_customer_turns(history):
    turns = []
    for item in history or []:
        if isinstance(item, dict):
            role = str(item.get("role", item.get("sender", ""))).lower()
            content = str(item.get("content", item.get("message", ""))).strip()
            if role in {"customer", "user"} and content:
                turns.append(content)
    return turns


def monitor_escalation(state: dict) -> dict:
    """Return score, risk, alert and actionable routing details."""
    state = state or {}
    message = str(state.get("customer_message", state.get("message", ""))).strip()
    lower = message.lower()
    sentiment = str(state.get("sentiment", "Neutral")).strip().lower()
    emotion = str(state.get("emotion", "Neutral")).strip().lower()
    trend = str(state.get("satisfaction_trend", "Unknown")).strip().lower()
    try:
        frustration = max(0, min(10, int(float(state.get("frustration_level", state.get("frustration", 0)) or 0))))
    except (TypeError, ValueError):
        frustration = 0

    turns = _history_customer_turns(state.get("conversation_history"))
    prior_turns = turns[:-1] if turns and turns[-1].lower() == lower else turns

    score = 0
    reasons = []
    indicators = []

    # Continuous customer-state signals.
    if frustration:
        points = round(frustration * 3.5)
        score += points
        if frustration >= 7:
            reasons.append(f"High customer frustration ({frustration}/10)")
            indicators.append("High frustration")
        elif frustration >= 4:
            reasons.append(f"Moderate customer frustration ({frustration}/10)")
            indicators.append("Moderate frustration")
    if sentiment in {"negative", "very negative", "negative sentiment"}:
        score += 10
        reasons.append("Negative customer sentiment")
        indicators.append("Negative sentiment")
    if any(word in emotion for word in ("angry", "furious", "irate", "enraged", "frustrated")):
        score += 5
        reasons.append(f"Customer emotion indicates distress ({emotion})")
        indicators.append("Anger / frustration detected")
    if trend in {"declining", "decreasing", "worsening"}:
        score += 10
        reasons.append("Customer satisfaction is declining")
        indicators.append("Declining satisfaction")

    # Repetition is scored from the current message itself; it does not require history.
    repeat_patterns = (
        r"\bonce again\b", r"\bagain\b", r"\bthird time\b", r"\bthree times?\b",
        r"\b\d+\s+times?\b", r"\bhappened\s+(?:to me\s+)?(?:again|three times?|\d+ times?)\b",
        r"\balready (?:told|reported|complained)\b", r"\bsame issue\b",
        r"\bkeeps? happening\b", r"\brepeated(?:ly)?\b", r"\bmultiple times\b",
    )
    repeated = any(re.search(p, lower) for p in repeat_patterns)
    if repeated:
        score += 22
        reasons.append("Customer says the problem has happened repeatedly")
        indicators.append("Repeated complaint / repeat failure")
    elif len(prior_turns) >= 1:
        current = _tokens(message)
        if current:
            for previous in prior_turns[-3:]:
                prev = _tokens(previous)
                overlap = current & prev
                if len(overlap) >= 2 and len(overlap) / max(1, min(len(current), len(prev))) >= 0.45:
                    score += 15
                    reasons.append("The same issue has been raised earlier in this conversation")
                    indicators.append("Repeat contact in conversation history")
                    break

    # Failed / damaged delivery or product, especially when repeated.
    damage_patterns = (
        "damaged", "broken", "defective", "faulty", "wrong item", "missing item",
        "poor condition", "spoiled", "leaking", "not working", "incomplete order",
    )
    damage = any(term in lower for term in damage_patterns)
    if damage:
        score += 15
        reasons.append("Customer reports a damaged, defective, incorrect or incomplete order")
        indicators.append("Product / delivery failure")

    # Explicit escalation requests must trigger supervisor routing, not merely add points.
    senior_patterns = (
        "talk to your senior", "speak to your senior", "talk with your senior",
        "speak with your senior", "talk to a senior", "speak to a senior",
        "talk to your manager", "speak to your manager", "talk with your manager",
        "speak with your manager", "speak to a supervisor", "talk to a supervisor",
        "speak with a supervisor", "talk with a supervisor", "supervisor please",
        "connect me to a manager", "transfer me to a manager", "higher authority",
        "someone senior", "senior executive",
    )
    senior_request = any(term in lower for term in senior_patterns)
    formal_threats = (
        "lawyer", "legal action", "consumer court", "consumer forum", "regulator",
        "police complaint", "chargeback", "report this to", "social media",
        "close my account", "cancel my account", "manager immediately",
    )
    formal_threat = any(term in lower for term in formal_threats)
    if senior_request:
        score += 35
        reasons.append("Customer explicitly requests a senior representative or supervisor")
        indicators.append("Explicit supervisor / senior handover request")
    if formal_threat:
        score += 25
        reasons.append("Customer mentions formal action, cancellation or external escalation")
        indicators.append("Formal / external escalation threat")

    public_patterns = (
        "i will not stay quiet", "i won't stay quiet", "i will not stay silent",
        "i won't stay silent", "i will make this public", "i am going to expose",
        "i'll expose", "i will post this online", "i'm posting this online",
        "everyone will know", "warn everyone",
    )
    public_threat = any(term in lower for term in public_patterns)
    if public_threat:
        score += 30
        reasons.append("Customer threatens public exposure or complaint")
        indicators.append("Public complaint threat")

    unresolved_patterns = (
        "no update", "no response", "still waiting", "not resolved", "nobody contacted",
        "no one contacted", "no one has called", "no resolution", "not fixed",
    )
    if any(term in lower for term in unresolved_patterns):
        score += 10
        reasons.append("Customer reports no update or unresolved issue")
        indicators.append("Unresolved / no-update complaint")

    # Serious repeated service failures and explicit handover requests are hard triggers.
    hard_high_risk = senior_request or public_threat or formal_threat or (repeated and damage)
    if hard_high_risk:
        score = max(score, HIGH_RISK_THRESHOLD)
    score = min(100, max(0, int(round(score))))

    if score >= HIGH_RISK_THRESHOLD:
        risk = "High"
        alert = True
        destination = "Supervisor / Senior Customer Support Team"
        urgency = "Immediate — hand over during this interaction"
        intervention = (
            "🚨 Escalate to a supervisor now. Acknowledge the repeated failure, take ownership, "
            "review the order and prior contacts, and provide a named owner plus a specific "
            "follow-up time. Do not promise a refund or replacement until eligibility is verified."
        )
        alert_message = "HIGH RISK: Supervisor intervention required now."
    elif score >= MEDIUM_RISK_THRESHOLD:
        risk = "Medium"
        alert = False
        destination = "Current Support Team — priority follow-up"
        urgency = "Priority — provide a time-bound update in this interaction"
        intervention = (
            "Acknowledge the concern, verify the order and policy, record the issue, and give "
            "a clear time-bound update. Escalate if the customer repeats the complaint or asks for a supervisor."
        )
        alert_message = "Medium risk: proactive follow-up required."
    else:
        risk = "Low"
        alert = False
        destination = "Current Support Team"
        urgency = "Standard support timeframe"
        intervention = "Continue standard support, answer clearly and confirm the next step."
        alert_message = "Low risk: continue standard handling and monitor."

    if not reasons:
        reasons.append("No clear escalation signals detected in the current message or conversation history")

    return {
        "escalation_risk": risk,
        "risk_level": risk,
        "escalation_score": score,
        "risk_score": score,
        "escalation_reason": "; ".join(reasons),
        "risk_reason": "; ".join(reasons),
        "risk_indicators": indicators,
        "intervention": intervention,
        "recommended_intervention": intervention,
        "escalation_team": destination,
        "escalate_to": destination,
        "urgency": urgency,
        "preventive_action": "Log the repeat failure, review previous contacts and confirm ownership of the resolution.",
        "escalation_alert": alert,
        "alert": alert,
        "alert_message": alert_message,
        "supervisor_handover_required": bool(hard_high_risk),
        "escalation_threshold": HIGH_RISK_THRESHOLD,
    }
