import re
from dataclasses import dataclass
from typing import Optional, Sequence

EXPLICIT_HUMAN_PATTERNS = [
    re.compile(r"\b(talk|speak|chat|connect|transfer|escalate)\b.{0,25}\b(human|agent|person|representative|support rep|someone)\b", re.I),
    re.compile(r"\b(human|live|real)\s+(agent|support|person|representative|help)\b", re.I),
    re.compile(r"\bneed human support\b", re.I),
    re.compile(r"\b(your|this|the|that)\s+(answer\s+)?(didn't|did not|doesn't|does not)\s+(help|work|answer)\b", re.I),
    re.compile(r"\b(didn't|did not|doesn't|does not|not|isn't|wasn't)\s+(helpful|help|solve|resolve)\b", re.I),
    re.compile(r"\bcreate\s+(a\s+)?(support\s+)?ticket\b", re.I),
]

BILLING_DISPUTE_PATTERNS = [
    re.compile(r"\b(charged\s+twice|double\s+charge|double\s+charged|duplicate\s+(payment|charge)|overcharged|unauthorized\s+charge|billing\s+(dispute|error|issue)|wrong\s+amount\s+charged)\b", re.I),
    re.compile(r"\b(my\s+card|my\s+bank|my\s+invoice|my\s+bill|my\s+payment)\b.{0,30}\b(charged|wrong|failed|declined|issue|dispute)\b", re.I),
]

ACCOUNT_REFUND_PATTERNS = [
    re.compile(r"\b(need|want|request|issue|process|give\s+me|check)\b.{0,20}\b(a\s+|my\s+)?refund\b", re.I),
    re.compile(r"\brefund\s+(my|for\s+my|status|now)\b", re.I),
    re.compile(r"\bmy\s+refund\b.{0,30}\b(has\s+not|hasn't|haven't|not\s+arrived|missing|delayed|pending|stuck)\b", re.I),
    re.compile(r"\b(order\s*#?\d+|my\s+last\s+order|my\s+order|my\s+package|my\s+item)\b.{0,30}\b(refund|missing|damaged|broken|defective|cancel|wrong|never\s+arrived)\b", re.I),
    re.compile(r"\b(received|got)\s+(a\s+)?(damaged|broken|defective|wrong)\s+(product|item|order|package)\b", re.I),
]

ACCOUNT_ACCESS_PATTERNS = [
    re.compile(r"\b(locked\s+out|account\s+(is\s+)?locked|account\s+suspended|hacked|compromised|unauthorized\s+access)\b", re.I),
    re.compile(r"\b(can't|cannot|unable\s+to)\s+(log\s*in|sign\s*in|access\s+my\s+account)\b", re.I),
    re.compile(r"\b(verify|check|update|delete|recover)\s+my\s+account\b", re.I),
]

COMPLAINT_PATTERNS = [
    re.compile(r"\b(file\s+a\s+complaint|formal\s+complaint|speak\s+to\s+(a\s+)?(manager|supervisor)|fraud|scam)\b", re.I),
]


@dataclass
class EscalationDecision:
    should_escalate: bool
    reason: Optional[str] = None
    trigger_type: Optional[str] = None
    category: str = "General Inquiry"
    customer_message: Optional[str] = None


def infer_category(text: str, trigger_type: Optional[str] = None) -> str:
    lowered = text.lower()
    if any(p.search(text) for p in BILLING_DISPUTE_PATTERNS) or any(
        w in lowered for w in ("billing", "invoice", "charged", "payment", "card")
    ):
        return "Billing"
    if any(p.search(text) for p in ACCOUNT_REFUND_PATTERNS) or "refund" in lowered or "return" in lowered:
        return "Refund"
    if any(p.search(text) for p in ACCOUNT_ACCESS_PATTERNS) or any(
        w in lowered for w in ("login", "sign in", "password", "account")
    ):
        return "Account Access"
    if any(p.search(text) for p in COMPLAINT_PATTERNS) or "complaint" in lowered:
        return "Complaint"
    if any(w in lowered for w in ("shipping", "delivery", "order", "tracking", "package")):
        return "Order & Shipping"
    if any(w in lowered for w in ("error", "bug", "crash", "broken", "not working", "technical")):
        return "Technical"
    if trigger_type == "explicit_human_request":
        return "General Inquiry"
    return "General Inquiry"


def evaluate_pre_rag_escalation(message: str) -> EscalationDecision:
    """
    Evaluate deterministic escalation rules BEFORE running RAG.

    Priority order:
    1. Explicit human request
    2. Sensitive or account-specific request (billing, account refund, account access, complaint)
    """
    for pattern in EXPLICIT_HUMAN_PATTERNS:
        if pattern.search(message):
            category = infer_category(message, "explicit_human_request")
            return EscalationDecision(
                should_escalate=True,
                reason="Human support requested",
                trigger_type="explicit_human_request",
                category=category,
                customer_message=(
                    "Of course — I can connect you with our support team right away. "
                    "Please provide your name and email below so our team can identify your request and follow up with an update."
                ),
            )

    for pattern in BILLING_DISPUTE_PATTERNS:
        if pattern.search(message):
            return EscalationDecision(
                should_escalate=True,
                reason="Billing and payment verification required",
                trigger_type="sensitive_billing",
                category="Billing",
                customer_message=(
                    "For your security, I don't have access to billing or payment records to resolve duplicate charges directly. "
                    "Would you like me to create a support ticket so our billing team can review this for you?"
                ),
            )

    for pattern in ACCOUNT_REFUND_PATTERNS:
        if pattern.search(message):
            return EscalationDecision(
                should_escalate=True,
                reason="Order or refund verification required",
                trigger_type="sensitive_refund",
                category="Refund",
                customer_message=(
                    "I'm unable to look up individual orders or process refunds directly. "
                    "Would you like to create a support ticket so a specialist can check your order and help right away?"
                ),
            )

    for pattern in ACCOUNT_ACCESS_PATTERNS:
        if pattern.search(message):
            return EscalationDecision(
                should_escalate=True,
                reason="Account security and access verification required",
                trigger_type="account_access",
                category="Account Access",
                customer_message=(
                    "For account security, I cannot unlock accounts or verify credentials directly. "
                    "Would you like to create a support ticket so our team can help restore your access?"
                ),
            )

    for pattern in COMPLAINT_PATTERNS:
        if pattern.search(message):
            return EscalationDecision(
                should_escalate=True,
                reason="Customer experience follow-up requested",
                trigger_type="complaint_sentiment",
                category="Complaint",
                customer_message=(
                    "I'm sorry you've had a frustrating experience. "
                    "Would you like me to create a support ticket so a team member can review this personally?"
                ),
            )

    return EscalationDecision(should_escalate=False, category=infer_category(message))


def build_issue_summary(customer_messages: Sequence[str], fallback: str = "Customer support inquiry") -> str:
    """Create a concise one-line issue summary from recent customer messages."""
    relevant = [
        msg.strip()
        for msg in customer_messages
        if msg.strip() and not any(p.search(msg) for p in EXPLICIT_HUMAN_PATTERNS)
    ]
    source_text = " | ".join(relevant[-2:]) if relevant else (customer_messages[-1].strip() if customer_messages else fallback)
    cleaned = " ".join(source_text.split())
    if len(cleaned) > 180:
        return cleaned[:177].rstrip() + "..."
    return cleaned or fallback
