"""Keeps conversation history within a small local model's token budget.

Small Ollama models have limited context windows — sending the full
conversation history on every turn eventually blows past that. Rather
than hard-truncate (losing earlier context the customer referenced), this
summarizes older turns via the LLM once history gets large, keeping the
last few messages verbatim.
"""

import tiktoken
from crewai import LLM

from app.services.session_store import ChatMessage, SessionData

_ENCODING = tiktoken.get_encoding("cl100k_base")

DEFAULT_MAX_CONTEXT_TOKENS = 4096
DEFAULT_SUMMARIZE_THRESHOLD = 0.7
DEFAULT_KEEP_LAST_N = 5

_SUMMARIZATION_FAILED_PLACEHOLDER = "(earlier conversation could not be summarized)"


def count_tokens(messages: list[ChatMessage]) -> int:
    return sum(len(_ENCODING.encode(m.content)) for m in messages)


class ContextManager:
    def __init__(
        self,
        max_context_tokens: int = DEFAULT_MAX_CONTEXT_TOKENS,
        summarize_threshold: float = DEFAULT_SUMMARIZE_THRESHOLD,
        keep_last_n: int = DEFAULT_KEEP_LAST_N,
    ) -> None:
        self.max_context_tokens = max_context_tokens
        self.summarize_threshold = summarize_threshold
        self.keep_last_n = keep_last_n

    def needs_summarization(self, session: SessionData) -> bool:
        return count_tokens(session.messages) > self.max_context_tokens * self.summarize_threshold

    def build_context(self, session: SessionData, llm: LLM) -> list[ChatMessage]:
        """Returns the message list to actually send to the coordinator this
        turn — unchanged if under budget, otherwise a synthesized summary
        system message followed by the last `keep_last_n` messages verbatim."""
        if not self.needs_summarization(session):
            return session.messages

        older = session.messages[: -self.keep_last_n] if self.keep_last_n else session.messages
        recent = session.messages[-self.keep_last_n :] if self.keep_last_n else []

        if not older:
            return recent

        summary_text = self._summarize(older, llm)
        summary_message = ChatMessage(role="system", content=f"Summary of earlier conversation: {summary_text}")
        return [summary_message, *recent]

    def _summarize(self, messages: list[ChatMessage], llm: LLM) -> str:
        transcript = "\n".join(f"{m.role}: {m.content}" for m in messages)
        prompt = (
            "Summarize the following banking customer service conversation in "
            "2-3 sentences, preserving any account details, requests, or "
            "decisions mentioned. Do not invent information not present below.\n\n"
            f"{transcript}"
        )
        try:
            result = llm.call(messages=[{"role": "user", "content": prompt}])
            return result if isinstance(result, str) else str(result)
        except Exception:
            # Summarization failing shouldn't break the conversation.
            return _SUMMARIZATION_FAILED_PLACEHOLDER
