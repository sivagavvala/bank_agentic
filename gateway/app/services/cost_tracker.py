"""Per-session token usage and estimated cost tracking.

Fed from CrewAI's `crew.usage_metrics` after `kickoff()` (Stage 11's chat
route) — prompt_tokens/completion_tokens come straight from there, this
module just persists and prices them.
"""

import redis.asyncio as redis
from pydantic import BaseModel

from app.config import LLMProvider, settings

# (USD per 1K input tokens, USD per 1K output tokens)
_PRICING: dict[LLMProvider, tuple[float, float]] = {
    LLMProvider.OLLAMA: (0.0, 0.0),  # local — no per-token cost
    LLMProvider.AZURE_OPENAI: (0.005, 0.015),  # GPT-4o
    LLMProvider.BEDROCK: (0.003, 0.015),  # Claude on Bedrock
    LLMProvider.GROQ: (0.0, 0.0),  # free tier — no per-token cost
}


def estimate_cost_usd(provider: LLMProvider, prompt_tokens: int, completion_tokens: int) -> float:
    input_rate, output_rate = _PRICING[provider]
    return (prompt_tokens / 1000) * input_rate + (completion_tokens / 1000) * output_rate


class CostUsage(BaseModel):
    session_id: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0


class CostTracker:
    """Redis hash per session: cost:{session_id} -> prompt_tokens,
    completion_tokens, total_tokens, estimated_cost_usd. Accumulates
    across every turn in the session."""

    def __init__(self, client: "redis.Redis[bytes]") -> None:
        self._client = client

    @staticmethod
    def _key(session_id: str) -> str:
        return f"cost:{session_id}"

    async def record_usage(
        self,
        session_id: str,
        provider: LLMProvider,
        prompt_tokens: int,
        completion_tokens: int,
    ) -> None:
        total_tokens = prompt_tokens + completion_tokens
        cost = estimate_cost_usd(provider, prompt_tokens, completion_tokens)
        key = self._key(session_id)
        await self._client.hincrby(key, "prompt_tokens", prompt_tokens)
        await self._client.hincrby(key, "completion_tokens", completion_tokens)
        await self._client.hincrby(key, "total_tokens", total_tokens)
        await self._client.hincrbyfloat(key, "estimated_cost_usd", cost)

    async def get_usage(self, session_id: str) -> CostUsage:
        data = await self._client.hgetall(self._key(session_id))
        if not data:
            return CostUsage(session_id=session_id)
        return CostUsage(
            session_id=session_id,
            prompt_tokens=int(data.get(b"prompt_tokens", 0)),
            completion_tokens=int(data.get(b"completion_tokens", 0)),
            total_tokens=int(data.get(b"total_tokens", 0)),
            estimated_cost_usd=float(data.get(b"estimated_cost_usd", 0.0)),
        )


def get_cost_tracker() -> CostTracker:
    client = redis.from_url(settings.redis_url)
    return CostTracker(client)
