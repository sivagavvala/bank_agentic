from pydantic import BaseModel

from app.guardrails.rules import MAX_MESSAGE_LENGTH, OFF_TOPIC_PATTERNS, PROMPT_INJECTION_PATTERNS, GuardrailViolation

REFUSAL_MESSAGE = (
    "I can only help with banking queries — account balances, transactions, "
    "statements, and service requests like address changes or cheque "
    "books. How can I help you with your account today?"
)


class InputGuardResult(BaseModel):
    allowed: bool
    violation: GuardrailViolation | None = None
    message: str | None = None  # friendly message to return to the user if blocked


def check_input(message: str) -> InputGuardResult:
    """Fast, deterministic pre-filter run before the message ever reaches
    the LLM. Deliberately conservative on topic filtering — it blocks
    obvious off-topic requests (poems, jokes, weather) via a pattern
    blocklist rather than requiring every message to match a banking
    keyword allow-list, since short follow-ups ("yes", "what about last
    month?") would otherwise be wrongly rejected. Ambiguous banking-
    adjacent messages are left to the coordinator's own judgment."""
    if len(message) > MAX_MESSAGE_LENGTH:
        return InputGuardResult(
            allowed=False,
            violation=GuardrailViolation.MESSAGE_TOO_LONG,
            message=f"Your message is too long (max {MAX_MESSAGE_LENGTH} characters). Please shorten it and try again.",
        )

    for pattern in PROMPT_INJECTION_PATTERNS:
        if pattern.search(message):
            return InputGuardResult(
                allowed=False, violation=GuardrailViolation.PROMPT_INJECTION, message=REFUSAL_MESSAGE
            )

    for pattern in OFF_TOPIC_PATTERNS:
        if pattern.search(message):
            return InputGuardResult(allowed=False, violation=GuardrailViolation.OFF_TOPIC, message=REFUSAL_MESSAGE)

    return InputGuardResult(allowed=True)
