import re

import tiktoken
from pydantic import BaseModel

from app.guardrails.rules import (
    AADHAAR_PATTERN,
    ACCOUNT_NUMBER_PATTERN,
    BALANCE_MENTION_PATTERN,
    FINANCIAL_ADVICE_PATTERNS,
    MAX_RESPONSE_TOKENS,
    PAN_PATTERN,
    PHONE_PATTERN,
    GuardrailViolation,
)

FINANCIAL_ADVICE_DISCLAIMER = (
    "I'm not able to give investment advice — for that, please speak with one of our financial advisors. "
)

HALLUCINATION_FALLBACK_MESSAGE = (
    "I want to make sure I give you accurate information rather than guess — "
    "let me look that up properly. Could you rephrase your request?"
)

_ENCODING = tiktoken.get_encoding("cl100k_base")


class OutputGuardResult(BaseModel):
    text: str  # the (possibly redacted/replaced) text to actually send to the user
    violations: list[GuardrailViolation] = []


def _mask_account_numbers(text: str) -> tuple[str, bool]:
    found = False

    def _mask(match: re.Match[str]) -> str:
        nonlocal found
        found = True
        digits = match.group(0)
        return "•" * (len(digits) - 4) + digits[-4:]

    return ACCOUNT_NUMBER_PATTERN.sub(_mask, text), found


def check_output(response: str, tool_was_called: bool) -> OutputGuardResult:
    """Run every output guardrail over the coordinator's raw response.

    `tool_was_called` comes from the request's ToolCallTracker — a
    response citing a specific balance/amount is only trustworthy if a
    tool call actually backed it (see agents/tools/base_mcp_tool.py).
    """
    violations: list[GuardrailViolation] = []
    text = response

    # 1. PII leak check — mask account-number-shaped digit runs (e.g. one
    #    the LLM copied verbatim from a tool's JSON result) and redact
    #    Aadhaar/PAN/phone patterns.
    text, acct_found = _mask_account_numbers(text)
    if acct_found:
        violations.append(GuardrailViolation.PII_LEAK)
    if AADHAAR_PATTERN.search(text):
        text = AADHAAR_PATTERN.sub("[AADHAAR REDACTED]", text)
        violations.append(GuardrailViolation.PII_LEAK)
    if PAN_PATTERN.search(text):
        text = PAN_PATTERN.sub("[PAN REDACTED]", text)
        violations.append(GuardrailViolation.PII_LEAK)
    if PHONE_PATTERN.search(text):
        text = PHONE_PATTERN.sub("[PHONE REDACTED]", text)
        violations.append(GuardrailViolation.PII_LEAK)

    # 2. Financial advice filter. Replaces the whole response rather than
    #    surgically snipping the matched phrase — cutting just "guaranteed
    #    returns" out of "You should invest ... for guaranteed returns."
    #    left the rest of the advice-adjacent sentence intact, dangling
    #    after the disclaimer. This is compliance-sensitive text; the safe
    #    behavior is to withhold the whole response, not patch around it.
    if any(pattern.search(text) for pattern in FINANCIAL_ADVICE_PATTERNS):
        violations.append(GuardrailViolation.FINANCIAL_ADVICE)
        text = FINANCIAL_ADVICE_DISCLAIMER

    # 3. Hallucination heuristic — a specific rupee amount with no tool
    #    call behind it this turn is suspicious enough to withhold rather
    #    than risk stating a wrong number.
    if not tool_was_called and BALANCE_MENTION_PATTERN.search(text):
        violations.append(GuardrailViolation.HALLUCINATION_SUSPECTED)
        text = HALLUCINATION_FALLBACK_MESSAGE

    # 4. Response length cap (token-based, cl100k_base — same encoding
    #    context_manager.py uses for prompt budgeting).
    tokens = _ENCODING.encode(text)
    if len(tokens) > MAX_RESPONSE_TOKENS:
        text = _ENCODING.decode(tokens[:MAX_RESPONSE_TOKENS]).rstrip() + "..."
        violations.append(GuardrailViolation.RESPONSE_TOO_LONG)

    return OutputGuardResult(text=text, violations=violations)
