"""Presidio-based PII redaction for user-supplied input.

This is applied explicitly at the point a chat message enters the system
(the chat route, Stage 11) rather than as a blanket ASGI middleware that
rewrites every request body — redaction is a field-level concern (the
message text a user typed) whereas correlation IDs and rate limiting are
transport-level concerns that apply uniformly to every request. It still
lives under `middleware/` per plan.md's structure since it's part of the
same "clean the input before it goes further" concern.

Redacted text goes to: the LLM prompt, and the audit log's input_summary —
so a customer pasting their own account number, phone number, PAN, or
Aadhaar number doesn't leak it into logs or model context.
"""

from functools import lru_cache

from presidio_analyzer import AnalyzerEngine, Pattern, PatternRecognizer, RecognizerRegistry
from presidio_analyzer.nlp_engine import NlpEngineProvider
from presidio_analyzer.predefined_recognizers import (
    CreditCardRecognizer,
    EmailRecognizer,
    IbanRecognizer,
    PhoneRecognizer,
)
from presidio_anonymizer import AnonymizerEngine

# Presidio defaults to en_core_web_lg (~560MB); this POC installs the much
# lighter en_core_web_sm instead. The NLP engine is still required (some
# recognizers depend on tokenization), but nothing here relies on its NER
# output — see the allow-list rationale below.
_NLP_CONFIG = {
    "nlp_engine_name": "spacy",
    "models": [{"lang_code": "en", "model_name": "en_core_web_sm"}],
}

# Presidio's default registry loads every predefined recognizer regardless
# of relevance, and that caused two real false positives when tested
# against this bank's Indian customer data:
#   - A 10-digit Indian mobile number scored a perfect 1.0 match against
#     UK_NHS (also a 10-digit pattern) AND lost to a DATE_TIME match
#     (0.85 vs. PHONE_NUMBER's 0.75) — the actual phone number went
#     un-redacted either way.
#   - The small en_core_web_sm NER model tagged "PAN" and "KYC" — ordinary
#     banking vocabulary — as ORGANIZATION and redacted them.
#
# Rather than keep excluding recognizers one false-positive at a time,
# this builds an explicit allow-list scoped to what plan.md actually
# targets: structured financial/contact identifiers (account numbers,
# phone numbers, PAN, Aadhaar, email, credit card), not general-purpose
# NER (people, places, organizations, dates) that a small local model
# handles unreliably and that isn't PII this bank needs to protect.
_PAN_RECOGNIZER = PatternRecognizer(
    supported_entity="IN_PAN",
    patterns=[Pattern(name="pan", regex=r"\b[A-Z]{5}\d{4}[A-Z]\b", score=0.85)],
)
_AADHAAR_RECOGNIZER = PatternRecognizer(
    supported_entity="IN_AADHAAR",
    patterns=[Pattern(name="aadhaar", regex=r"\b\d{4}\s?\d{4}\s?\d{4}\b", score=0.6)],
)
_ACCOUNT_NUMBER_RECOGNIZER = PatternRecognizer(
    supported_entity="IN_ACCOUNT_NUMBER",
    patterns=[Pattern(name="account_number", regex=r"\b\d{10,16}\b", score=0.4)],
)


def _build_analyzer() -> AnalyzerEngine:
    nlp_engine = NlpEngineProvider(nlp_configuration=_NLP_CONFIG).create_engine()
    registry = RecognizerRegistry()
    registry.add_recognizer(EmailRecognizer())
    registry.add_recognizer(PhoneRecognizer())
    registry.add_recognizer(CreditCardRecognizer())
    registry.add_recognizer(IbanRecognizer())
    registry.add_recognizer(_PAN_RECOGNIZER)
    registry.add_recognizer(_AADHAAR_RECOGNIZER)
    registry.add_recognizer(_ACCOUNT_NUMBER_RECOGNIZER)
    return AnalyzerEngine(nlp_engine=nlp_engine, registry=registry, supported_languages=["en"])


class PIIRedactor:
    def __init__(self) -> None:
        # AnalyzerEngine loads a spaCy model at construction — expensive,
        # so callers should use get_pii_redactor() and build this once.
        self._analyzer = _build_analyzer()
        self._anonymizer = AnonymizerEngine()

    def redact(self, text: str, language: str = "en") -> str:
        results = self._analyzer.analyze(text=text, language=language)
        if not results:
            return text
        return self._anonymizer.anonymize(text=text, analyzer_results=results).text


@lru_cache(maxsize=1)
def get_pii_redactor() -> PIIRedactor:
    return PIIRedactor()
