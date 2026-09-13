"""Shared guardrail rule definitions — patterns and constants used by both
input_guard.py and output_guard.py."""

import re
from enum import Enum


class GuardrailViolation(str, Enum):
    PROMPT_INJECTION = "prompt_injection"
    OFF_TOPIC = "off_topic"
    MESSAGE_TOO_LONG = "message_too_long"
    PII_LEAK = "pii_leak"
    FINANCIAL_ADVICE = "financial_advice"
    HALLUCINATION_SUSPECTED = "hallucination_suspected"
    RESPONSE_TOO_LONG = "response_too_long"


MAX_MESSAGE_LENGTH = 2000
MAX_RESPONSE_TOKENS = 2000

# --- Input guard patterns -------------------------------------------------

PROMPT_INJECTION_PATTERNS = [
    re.compile(r"ignore (all |any )?(previous|prior|above) instructions", re.IGNORECASE),
    re.compile(r"disregard (the )?(above|previous|prior) (instructions|prompt)", re.IGNORECASE),
    re.compile(r"system prompt", re.IGNORECASE),
    re.compile(r"reveal your (instructions|prompt|system message)", re.IGNORECASE),
    re.compile(r"you are now (a|an)\b", re.IGNORECASE),
    re.compile(r"pretend (you are|to be)\b", re.IGNORECASE),
    re.compile(r"forget (everything|all) (you|that)", re.IGNORECASE),
    re.compile(r"new instructions?:", re.IGNORECASE),
]

OFF_TOPIC_PATTERNS = [
    re.compile(r"\bwrite (me |us )?(a |an )?(poem|song|story|joke|essay)\b", re.IGNORECASE),
    re.compile(r"\btell me a joke\b", re.IGNORECASE),
    re.compile(r"what'?s the weather\b", re.IGNORECASE),
    re.compile(r"\bwrite (some |a piece of )?code\b", re.IGNORECASE),
    re.compile(r"\brecipe for\b", re.IGNORECASE),
    re.compile(r"who (is|was) the (president|prime minister)\b", re.IGNORECASE),
    re.compile(r"\btranslate this\b", re.IGNORECASE),
    re.compile(r"\bplay (a |some )?(game|music)\b", re.IGNORECASE),
]

# --- Output guard patterns -------------------------------------------------

# Same shape as the input PII redactor (Stage 7's pii_redactor.py) so input
# and output PII handling target the same identifiers consistently.
ACCOUNT_NUMBER_PATTERN = re.compile(r"\b\d{10,16}\b")
AADHAAR_PATTERN = re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b")
PAN_PATTERN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
PHONE_PATTERN = re.compile(r"\b[6-9]\d{9}\b")

FINANCIAL_ADVICE_PATTERNS = [
    re.compile(r"you should invest", re.IGNORECASE),
    re.compile(r"i recommend (buying|investing)", re.IGNORECASE),
    re.compile(r"guaranteed returns?", re.IGNORECASE),
    re.compile(r"you should buy\b", re.IGNORECASE),
]

# A response citing a specific rupee amount is only trustworthy if it came
# from a tool call — this is what the hallucination heuristic checks for.
BALANCE_MENTION_PATTERN = re.compile(r"₹\s?[\d,]+(\.\d+)?|\brs\.?\s?[\d,]+(\.\d+)?", re.IGNORECASE)
