import uuid
from datetime import datetime
from typing import Literal

import redis.asyncio as redis
from pydantic import BaseModel, Field

from app.config import settings

SESSION_TTL_SECONDS = 30 * 60  # 30 minutes, sliding window


class ChatMessage(BaseModel):
    role: Literal["user", "assistant", "system"]
    content: str
    timestamp: datetime = Field(default_factory=datetime.now)


class SessionData(BaseModel):
    session_id: str
    customer_id: str
    messages: list[ChatMessage] = Field(default_factory=list)
    metadata: dict[str, object] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class SessionNotFoundError(Exception):
    """Raised when an operation targets a session_id that doesn't exist (or expired)."""


class SessionStore:
    """Redis-backed session store. Key pattern: session:{session_id}.

    TTL is a sliding 30-minute window: every read and write refreshes it,
    so an active conversation never expires mid-use.
    """

    def __init__(self, client: "redis.Redis[bytes]") -> None:
        self._client = client

    @staticmethod
    def _key(session_id: str) -> str:
        return f"session:{session_id}"

    async def create_session(self, customer_id: str) -> SessionData:
        now = datetime.now()
        session = SessionData(
            session_id=str(uuid.uuid4()),
            customer_id=customer_id,
            created_at=now,
            updated_at=now,
        )
        await self._client.set(self._key(session.session_id), session.model_dump_json(), ex=SESSION_TTL_SECONDS)
        return session

    async def get_session(self, session_id: str) -> SessionData | None:
        raw = await self._client.get(self._key(session_id))
        if raw is None:
            return None
        session = SessionData.model_validate_json(raw)
        await self._client.expire(self._key(session_id), SESSION_TTL_SECONDS)  # sliding window
        return session

    async def add_message(self, session_id: str, message: ChatMessage) -> None:
        session = await self.get_session(session_id)
        if session is None:
            raise SessionNotFoundError(f"No active session with id {session_id}")
        session.messages.append(message)
        session.updated_at = datetime.now()
        await self._client.set(self._key(session_id), session.model_dump_json(), ex=SESSION_TTL_SECONDS)

    async def get_history(self, session_id: str, last_n: int = 20) -> list[ChatMessage]:
        session = await self.get_session(session_id)
        if session is None:
            raise SessionNotFoundError(f"No active session with id {session_id}")
        return session.messages[-last_n:]

    async def delete_session(self, session_id: str) -> None:
        await self._client.delete(self._key(session_id))


def get_session_store() -> SessionStore:
    client = redis.from_url(settings.redis_url)
    return SessionStore(client)
