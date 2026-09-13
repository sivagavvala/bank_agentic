import os

# Must run before any `app.*` import — Settings() is constructed once at
# import time and reads REDIS_URL then. The production default
# ("redis://redis:6379/0") is a Docker-internal hostname; tests run outside
# Docker need it pointed at localhost instead.
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")

from datetime import datetime
from pathlib import Path

import pytest

from app.services.audit_logger import AuditEvent, AuditLogger
from app.services.auth_service import CustomerTier, build_auth_context
from app.services.circuit_breaker import CircuitBreaker
from app.services.session_store import SessionData
from app.services.tool_call_tracker import ToolCallTracker


class FakeAuditLogger(AuditLogger):
    """Records events in memory instead of writing to a file + Redis.

    Subclasses the real AuditLogger (rather than duck-typing) because
    BaseMCPTool's `audit_logger` field is strictly typed — pydantic's
    isinstance check rejects an unrelated class even with
    arbitrary_types_allowed=True, which only permits non-pydantic *types*,
    not structural substitutes for them.
    """

    def __init__(self) -> None:
        super().__init__(redis_client=None, log_path=Path("/dev/null"))  # type: ignore[arg-type]  # never touched — both methods overridden
        self.events: list[AuditEvent] = []

    def log_sync(self, event: AuditEvent) -> None:
        self.events.append(event)

    async def log(self, event: AuditEvent) -> None:
        self.events.append(event)


@pytest.fixture
def fake_audit_logger() -> FakeAuditLogger:
    return FakeAuditLogger()


@pytest.fixture
def circuit_breaker() -> CircuitBreaker:
    return CircuitBreaker()


@pytest.fixture
def basic_auth():
    return build_auth_context("CUST001", CustomerTier.BASIC)


@pytest.fixture
def standard_auth():
    return build_auth_context("CUST002", CustomerTier.STANDARD)


@pytest.fixture
def premium_auth():
    return build_auth_context("CUST003", CustomerTier.PREMIUM)


@pytest.fixture
def empty_session() -> SessionData:
    now = datetime.now()
    return SessionData(session_id="test-session", customer_id="CUST001", created_at=now, updated_at=now)


@pytest.fixture
def tool_call_tracker() -> ToolCallTracker:
    return ToolCallTracker()
