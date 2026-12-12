import re
from dataclasses import dataclass
from typing import Literal, Optional

IntentType = Literal[
    "greeting",
    "appreciation",
    "explicit_human",
    "support_problem",
    "knowledge_base",
]

# Whole-message greeting patterns (never hijack messages that also ask a real question)
_GREETING_CORE = (
    r"(?:hi|hello|hey|heyy+|hii+|greetings|good\s+(?:morning|afternoon|evening)|"
    r"howdy|yo|what'?s\s+up|whats\s+up|sup|how\s+are\s+you(?:\s+doing)?|how'?s\s+it\s+going)"
)
_GREETING_SUFFIX = (
    r"(?:there|team|bot|assistant|support|supportpilot|friend|"
    r"how\s+are\s+you(?:\s+doing)?|what'?s\s+up|whats\s+up|good\s+(?:morning|afternoon|evening))"
)
GREETING_PATTERN = re.compile(
    rf"^\s*{_GREETING_CORE}(?:[\s,!?.]+{_GREETING_SUFFIX})*[\s!?.,]*$",
    re.I,
)

# Whole-message appreciation / acknowledgment / casual closing patterns
_APPRECIATION_CORE = (
    r"(?:thanks?(?:\s+you)?(?:\s+(?:so\s+much|a\s+lot|very\s+much))?|"
    r"thx|ty|appreciated|much\s+appreciated|"
    r"ok(?:ay)?|got\s+it|understood|makes\s+sense|sounds\s+good|"
    r"great|awesome|cool|perfect|nice|wonderful|"
    r"that(?:'s|\s+is|\s+was)?\s+(?:very\s+)?helpful|"
    r"no\s+(?:problem|worries)|all\s+good|bye|goodbye|see\s+you(?:\s+later)?)"
)
APPRECIATION_PATTERN = re.compile(
    rf"^\s*{_APPRECIATION_CORE}(?:[\s,!?.]+(?:thanks?(?:\s+you)?|ok(?:ay)?|got\s+it|great|bye))?[\s!?.,]*$",
    re.I,
)

# Follow-up cues indicating the query relies on prior conversation context
FOLLOW_UP_PATTERN = re.compile(
    r"^(?:what|how|and\s+what|and\s+how)\s+about\b|"
    r"\b(?:it|that|this|those|them|they|the\s+fee|the\s+cost|the\s+policy|the\s+timeline|same)\b",
    re.I,
)


@dataclass
class IntentResult:
    intent: IntentType
    direct_reply: Optional[str] = None


def detect_casual_intent(message: str) -> Optional[IntentResult]:
    """
    Detect casual greetings and appreciation messages BEFORE escalation or RAG.

    Returns IntentResult with a natural conversational reply, or None if the
    message requires escalation evaluation or knowledge-base retrieval.
    """
    cleaned = message.strip()
    if not cleaned:
        return None

    if GREETING_PATTERN.match(cleaned):
        lowered = cleaned.lower()
        if "how are you" in lowered or "how's it going" in lowered:
            return IntentResult(
                intent="greeting",
                direct_reply=(
                    "I'm doing great, thank you for asking! Welcome to SupportPilot. "
                    "How can I help you today? You can ask me about returns, refunds, shipping, or any policy in our knowledge base."
                ),
            )
        if "what's up" in lowered or "whats up" in lowered or lowered.rstrip("!?. ") == "sup":
            return IntentResult(
                intent="greeting",
                direct_reply=(
                    "Hello! I'm here and ready to help. "
                    "Ask me anything about our policies, shipping, or returns, or let me know if you need support."
                ),
            )
        return IntentResult(
            intent="greeting",
            direct_reply=(
                "Hello! Welcome to SupportPilot. How can I help you today? "
                "You can ask me about returns, refunds, shipping, or any information in our knowledge base."
            ),
        )

    if AppreciationMatch := APPRECIATION_PATTERN.match(cleaned):
        _ = AppreciationMatch
        lowered = cleaned.lower()
        if any(w in lowered for w in ("bye", "goodbye", "see you")):
            return IntentResult(
                intent="appreciation",
                direct_reply="You're welcome! Have a great day, and reach out anytime if you need anything else.",
            )
        if any(w in lowered for w in ("thank", "thx", "ty", "helpful", "appreciated")):
            return IntentResult(
                intent="appreciation",
                direct_reply="You're very welcome! Glad I could help. Let me know if you have any other questions.",
            )
        return IntentResult(
            intent="appreciation",
            direct_reply="Got it! Let me know if there's anything else I can help you with.",
        )

    return None


def build_contextual_retrieval_query(
    current_message: str,
    prior_customer_messages: list[str],
) -> str:
    """
    Enrich short follow-up questions (e.g. 'What about the shipping fee?', 'What about refunds?')
    with the preceding customer question so vector similarity search stays grounded in context.
    """
    if not prior_customer_messages:
        return current_message

    words = current_message.strip().split()
    is_short_followup = len(words) <= 8 or bool(FOLLOW_UP_PATTERN.search(current_message))
    if not is_short_followup:
        return current_message

    # Avoid appending a prior casual greeting as retrieval context
    relevant_prior = [
        m for m in prior_customer_messages if detect_casual_intent(m) is None
    ]
    if not relevant_prior:
        return current_message

    previous = relevant_prior[-1].strip()
    return f"{previous} {current_message.strip()}"
