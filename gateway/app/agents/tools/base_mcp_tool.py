"""Base class for CrewAI tools that call MCP backend services over HTTP.

Every subclass gets, for free:
- Per-operation RBAC (checked before anything else touches the network)
- Circuit breaker gating (skip the call entirely while a service is OPEN)
- Retry with exponential backoff (max 3 attempts) for transient failures
- Structured, friendly error responses — the agent (and the user) never
  sees a raw exception or traceback
- Audit logging of every call: auth decisions, successes, and failures

CrewAI's crew.kickoff() runs synchronously inside a worker thread (see
llm_factory.py / plan.md's "No async agent execution" constraint), so tools
here are synchronous too — httpx.Client, not httpx.AsyncClient.

DO NOT use `from __future__ import annotations` in this module or its
subclasses — it breaks CrewAI's Pydantic-based tool schema generation.
"""

import json
from typing import Any, ClassVar

import httpx
from crewai.tools import BaseTool
from pydantic import BaseModel, ConfigDict, Field
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.services.audit_logger import AuditEvent, AuditLogger
from app.services.auth_service import AuthContext, Permission, PermissionDeniedError, check_permission
from app.services.circuit_breaker import FALLBACK_MESSAGE, CircuitBreaker
from app.services.tool_call_tracker import ToolCallTracker

FRIENDLY_ERROR = (
    "I'm sorry, I'm having trouble accessing that information right now. "
    "Please try again or contact our customer service at 1800-XXX-XXXX."
)

_HTTP_TIMEOUT = httpx.Timeout(5.0)


class EmptyArgsSchema(BaseModel):
    """Shared args_schema for tools that take no LLM-supplied arguments —
    they act on the authenticated customer_id from auth_context, never on
    an id the model could supply, so there's nothing for the LLM to pass.

    The `_unused` field is a workaround, not a real argument: CrewAI's
    strict-mode tool schema for a genuinely field-less model comes out as
    `{"type": "object", "properties": {}, "required": []}` (confirmed by
    direct inspection), which is valid JSON Schema, but Groq's real API
    rejects it: "invalid JSON schema for tool ...: 'required' present but
    'properties' is missing" — Groq's schema validator apparently treats a
    present-but-empty `properties` as equivalent to absent for a
    zero-argument strict function, even though the two aren't the same
    thing. A single nullable field with a default keeps `properties`
    genuinely non-empty (CrewAI's strict-schema pass still puts it in
    `required`, same convention as e.g. RequestChequeBookTool's
    `num_leaves` — see `ensure_all_properties_required` in CrewAI's
    schema utilities) without changing any tool's real behavior: every
    `_call_mcp(self, **kwargs)` implementation using this schema ignores
    unknown kwargs already."""

    unused: str | None = Field(
        default=None,
        description="Not used by this tool — always omit or pass null.",
    )


class BaseMCPTool(BaseTool):
    """Subclasses set: name, description, args_schema, service_name,
    service_url, required_permission (class-level, fixed per tool) and
    implement _call_mcp(self, **kwargs) -> dict for the actual request.

    Constructed per-request with: circuit_breaker, audit_logger,
    auth_context, correlation_id, session_id (request-scoped)."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    circuit_breaker: CircuitBreaker = Field(exclude=True)
    audit_logger: AuditLogger = Field(exclude=True)
    auth_context: AuthContext = Field(exclude=True)
    correlation_id: str = Field(exclude=True)
    session_id: str = Field(exclude=True)
    tool_call_tracker: ToolCallTracker | None = Field(default=None, exclude=True)

    service_name: ClassVar[str]
    service_url: ClassVar[str]
    required_permission: ClassVar[Permission]

    def _call_mcp(self, **kwargs: Any) -> dict[str, Any]:
        raise NotImplementedError

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.5, min=0.5, max=4),
        retry=retry_if_exception_type(httpx.HTTPError),
        reraise=True,
    )
    def _call_with_retry(self, **kwargs: Any) -> dict[str, Any]:
        return self._call_mcp(**kwargs)

    def _run(self, **kwargs: Any) -> str:
        try:
            check_permission(self.auth_context, self.required_permission)
        except PermissionDeniedError as exc:
            message = self._permission_denied_message()
            self._audit("auth_check", "denied", str(kwargs), str(exc), "denied")
            if self.tool_call_tracker is not None:
                self.tool_call_tracker.record_activity(self.name, "denied", str(exc))
            return message

        if not self.circuit_breaker.allow_request(self.service_name):
            self._audit("tool_call", "circuit_open", str(kwargs), FALLBACK_MESSAGE, "blocked")
            if self.tool_call_tracker is not None:
                self.tool_call_tracker.record_activity(self.name, "blocked", "circuit breaker open")
            return FALLBACK_MESSAGE

        try:
            result = self._call_with_retry(**kwargs)
        except Exception as exc:
            self.circuit_breaker.record_failure(self.service_name)
            self._audit("tool_call", self.name, str(kwargs), str(exc), "error")
            if self.tool_call_tracker is not None:
                self.tool_call_tracker.record_activity(self.name, "error", str(exc))
            return FRIENDLY_ERROR

        self.circuit_breaker.record_success(self.service_name)
        output = json.dumps(result, default=str)
        if self.tool_call_tracker is not None:
            # Only a successful call backs a claim with real data — a call
            # that errored or was denied gives the LLM nothing to cite, so
            # it isn't recorded in called_tools (see output_guard's
            # hallucination check). record_activity is separate: it's for
            # the UI's step replay and covers every outcome.
            self.tool_call_tracker.record(self.name)
            self.tool_call_tracker.record_activity(self.name, "success", output[:200])
        self._audit("tool_call", self.name, str(kwargs), output[:500], "success")
        return output

    def _permission_denied_message(self) -> str:
        return (
            f"I'm sorry, this service isn't available for your account tier "
            f"({self.auth_context.tier.value.title()}). Please contact customer "
            f"service or visit a branch to upgrade your account."
        )

    def _audit(self, event_type: str, action: str, input_summary: str, output_summary: str, status: str) -> None:
        event = AuditEvent(
            correlation_id=self.correlation_id,
            session_id=self.session_id,
            customer_id=self.auth_context.customer_id,
            event_type=event_type,
            action=action,
            input_summary=input_summary[:500],
            output_summary=output_summary[:500],
            status=status,
        )
        self.audit_logger.log_sync(event)

    def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        with httpx.Client(base_url=self.service_url, timeout=_HTTP_TIMEOUT) as client:
            resp = client.get(path, params=params)
            resp.raise_for_status()
            return resp.json()

    def _post(self, path: str, json_body: dict[str, Any]) -> dict[str, Any]:
        with httpx.Client(base_url=self.service_url, timeout=_HTTP_TIMEOUT) as client:
            resp = client.post(path, json=json_body)
            resp.raise_for_status()
            return resp.json()
