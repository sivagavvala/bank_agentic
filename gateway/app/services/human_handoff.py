"""Escalation detection and structured handoff responses.

Deterministic pattern-matching, run alongside (not instead of) the
coordinator — a customer asking for a human should get one immediately,
without waiting on an LLM call to decide that for them.
"""

import re
from enum import Enum

from pydantic import BaseModel

from app.services.session_store import SessionData

CONFIDENCE_THRESHOLD = 0.6


class HandoffReason(str, Enum):
    LOW_CONFIDENCE = "low_confidence"
    USER_REQUESTED = "user_requested"
    SENSITIVE_OPERATION = "sensitive_operation"  # e.g. large transfers, loan queries
    REPEATED_FAILURE = "repeated_failure"  # 3+ consecutive tool failures in a session
    COMPLAINT = "complaint"  # user is expressing frustration/complaint


DEPARTMENT_BY_REASON: dict[HandoffReason, str] = {
    HandoffReason.USER_REQUESTED: "general",
    HandoffReason.LOW_CONFIDENCE: "general",
    HandoffReason.SENSITIVE_OPERATION: "accounts",
    HandoffReason.REPEATED_FAILURE: "general",
    HandoffReason.COMPLAINT: "complaints",
}

_HUMAN_REQUEST_PATTERNS = [
    re.compile(r"\b(speak|talk) (to|with) (a |an )?(human|person|representative|agent|someone)\b", re.IGNORECASE),
    re.compile(r"\breal (person|human)\b", re.IGNORECASE),
    re.compile(r"\b(representative|manager)\b", re.IGNORECASE),
    re.compile(r"\bcustomer service\b", re.IGNORECASE),
]

_COMPLAINT_PATTERNS = [
    re.compile(r"\b(worst|terrible|awful|unacceptable|ridiculous|useless|pathetic)\b", re.IGNORECASE),
    re.compile(r"\b(furious|frustrated|angry|disappointed|fed up)\b", re.IGNORECASE),
    re.compile(r"\bcomplain(t|ing)?\b", re.IGNORECASE),
]

# Requests genuinely outside this bot's scope (balances, transactions,
# statements, address/cheque-book/KYC) — not something a tool exists for,
# so pretending to handle it risks giving wrong information on something
# consequential.
_SENSITIVE_OPERATION_PATTERNS = [
    re.compile(r"\b(loan|mortgage)\b", re.IGNORECASE),
    re.compile(r"\b(large|wire|international) transfer\b", re.IGNORECASE),
    re.compile(r"\bcredit card application\b", re.IGNORECASE),
    re.compile(r"\b(dispute|fraud(ulent)?)\b", re.IGNORECASE),
    re.compile(r"\binvestment advice\b", re.IGNORECASE),
]

REPEATED_FAILURE_THRESHOLD = 3


class HandoffResponse(BaseModel):
    reason: HandoffReason
    summary: str
    department: str
    estimated_wait_time: str = "2-3 minutes"
    message: str


def detect_handoff(
    message: str,
    session: SessionData,
    confidence: float | None = None,
) -> HandoffReason | None:
    """Checked in priority order: an explicit request always wins, then a
    complaint, then an out-of-scope sensitive operation, then low
    confidence (if the caller supplies a score), then repeated failures
    tracked in session.metadata['consecutive_failures']."""
    for pattern in _HUMAN_REQUEST_PATTERNS:
        if pattern.search(message):
            return HandoffReason.USER_REQUESTED

    for pattern in _COMPLAINT_PATTERNS:
        if pattern.search(message):
            return HandoffReason.COMPLAINT

    for pattern in _SENSITIVE_OPERATION_PATTERNS:
        if pattern.search(message):
            return HandoffReason.SENSITIVE_OPERATION

    if confidence is not None and confidence < CONFIDENCE_THRESHOLD:
        return HandoffReason.LOW_CONFIDENCE

    consecutive_failures = session.metadata.get("consecutive_failures", 0)
    if isinstance(consecutive_failures, int) and consecutive_failures >= REPEATED_FAILURE_THRESHOLD:
        return HandoffReason.REPEATED_FAILURE

    return None


def build_handoff_response(reason: HandoffReason, session: SessionData, last_n: int = 5) -> HandoffResponse:
    recent = session.messages[-last_n:]
    summary = (
        "; ".join(f"{m.role}: {m.content}" for m in recent) if recent else "(no prior conversation this session)"
    )
    department = DEPARTMENT_BY_REASON[reason]
    return HandoffResponse(
        reason=reason,
        summary=summary,
        department=department,
        message=(
            f"Let me connect you with a representative from our {department} team who can help further. "
            f"Estimated wait time: 2-3 minutes."
        ),
    )
