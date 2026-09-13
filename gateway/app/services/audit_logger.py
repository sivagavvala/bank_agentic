import asyncio
import threading
from datetime import datetime
from pathlib import Path

import redis.asyncio as redis
from pydantic import BaseModel, Field

from app.config import settings

AUDIT_STREAM_KEY = "stream:audit"


class AuditEvent(BaseModel):
    timestamp: datetime = Field(default_factory=datetime.now)
    correlation_id: str
    session_id: str
    customer_id: str
    event_type: str  # "tool_call", "agent_decision", "auth_check", "guardrail_trigger"
    action: str  # "get_balance", "classify_intent", etc.
    input_summary: str  # redacted/truncated input
    output_summary: str  # redacted/truncated output
    status: str  # "success", "denied", "error", "blocked"
    metadata: dict[str, object] = Field(default_factory=dict)


class AuditLogger:
    """Dual-write, append-only audit trail.

    1. Structured JSON log to file (audit.jsonl)
    2. Redis stream (stream:audit) for real-time monitoring

    Every tool call, auth decision, guardrail trigger, and agent routing
    decision gets an entry here — non-negotiable for banking.

    Two entry points, because callers run in genuinely different execution
    contexts:
    - `log()`: the FastAPI request path, one long-lived event loop — reuses
      `self._redis` (constructed once in that loop).
    - `log_sync()`: CrewAI tool code, which runs inside a worker thread via
      `asyncio.to_thread()` with no running loop. It opens its own short-lived
      loop *and* its own Redis client scoped to that loop's lifetime —
      async Redis connections are bound to the loop that created them, so
      reusing `self._redis` (bound to a different, possibly-closed loop)
      here would raise "Event loop is closed" on the second call.

    `threading.Lock` (not `asyncio.Lock`) guards the file append in both
    paths: `log_sync()` calls land on arbitrary worker threads, and
    `asyncio.Lock` only serializes coroutines within one loop — it provides
    no cross-thread safety at all.
    """

    def __init__(self, redis_client: "redis.Redis[bytes]", log_path: Path) -> None:
        self._redis = redis_client
        self._log_path = log_path
        self._write_lock = threading.Lock()

    def _append_line(self, line: str) -> None:
        with self._write_lock:
            with self._log_path.open("a", encoding="utf-8") as f:
                f.write(line + "\n")

    async def log(self, event: AuditEvent) -> None:
        line = event.model_dump_json()
        self._append_line(line)
        await self._redis.xadd(AUDIT_STREAM_KEY, {"data": line})

    def log_sync(self, event: AuditEvent) -> None:
        line = event.model_dump_json()
        self._append_line(line)

        async def _publish() -> None:
            client = redis.from_url(settings.redis_url)
            try:
                await client.xadd(AUDIT_STREAM_KEY, {"data": line})
            finally:
                await client.aclose()

        asyncio.run(_publish())


def get_audit_logger() -> AuditLogger:
    client = redis.from_url(settings.redis_url)
    return AuditLogger(client, Path(settings.audit_log_path))
