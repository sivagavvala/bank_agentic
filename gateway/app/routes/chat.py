"""POST /api/chat — the main chat endpoint.

Ties together everything built in prior stages, in order:
input guard -> human handoff pre-check -> context manager -> coordinator
crew (with every domain tool, RBAC-checked, circuit-breaker-gated,
audit-logged) -> cost tracking -> output guard -> session persistence ->
SSE response.

CrewAI's crew.kickoff() is fully synchronous, so it runs in a worker
thread via asyncio.to_thread() — see llm_factory.py's docstring on why
this codebase doesn't fight that constraint.
"""

import asyncio
import json
import logging
import re
from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.agents.coordinator import build_coordinator_crew, build_domain_tools
from app.agents.llm_factory import create_llm
from app.config import settings
from app.guardrails.input_guard import check_input
from app.guardrails.output_guard import check_output
from app.middleware.pii_redactor import get_pii_redactor
from app.services.audit_logger import AuditEvent
from app.services.circuit_breaker import default_circuit_breaker
from app.services.context_manager import ContextManager
from app.services.human_handoff import build_handoff_response, detect_handoff
from app.services.session_store import ChatMessage
from app.services.tool_call_tracker import ToolActivity, ToolCallTracker

router = APIRouter()

logger = logging.getLogger(__name__)

FRIENDLY_UNEXPECTED_ERROR = (
    "I'm sorry, I'm having trouble processing that right now. Please try "
    "again or contact our customer service at 1800-XXX-XXXX."
)

_STREAM_CHUNK_WORDS = 6
_STREAM_CHUNK_DELAY_SECONDS = 0.03
_STEP_DELAY_SECONDS = 0.4

# Some models (e.g. gpt-oss, using OpenAI's "harmony" response format) emit
# internal <|channel|>analysis<|message|>...<|end|> reasoning segments
# inline in the raw completion text — meant to stay hidden from the end
# user. Only the content after the final-channel marker is the actual
# answer. Observed in practice: Ollama/litellm's handling of these special
# tokens is inconsistent between responses — sometimes the full
# "<|channel|>final<|message|>" survives, sometimes surrounding tokens get
# silently dropped and it collapses to "...assistantfinal<|message|>" with
# no "<|channel|>" at all. Matching on just "final<|message|>" (specific
# enough not to false-positive on ordinary prose) handles both observed
# forms; a second pass mops up any other stray "<|token|>" markers left
# in the extracted text. No-op for models that don't use this format.
_HARMONY_FINAL_CHANNEL = re.compile(r"final<\|message\|>(.*)$", re.DOTALL)
_HARMONY_STRAY_TOKEN = re.compile(r"<\|[a-z_]+\|>")


def _strip_hidden_reasoning_channels(text: str) -> str:
    match = _HARMONY_FINAL_CHANNEL.search(text)
    cleaned = match.group(1) if match else text
    return _HARMONY_STRAY_TOKEN.sub("", cleaned).strip()


class ChatRequest(BaseModel):
    message: str
    session_id: str | None = None


class Step:
    """One entry in a turn's guardrail/tool-call activity, replayed to the
    UI before the final answer (see `_sse_turn`). `kind` is "guardrail",
    "tool", or "handoff"; `status` is "pass"/"blocked"/"denied"/"error"/
    "modified"/"triggered" depending on kind."""

    def __init__(self, kind: str, status: str, label: str, detail: str = "") -> None:
        self.kind = kind
        self.status = status
        self.label = label
        self.detail = detail


def _tool_step(activity: ToolActivity) -> Step:
    return Step("tool", activity.status, activity.tool_name, activity.summary)


def _sse(event_type: str, **fields: object) -> str:
    return f"data: {json.dumps({'type': event_type, **fields})}\n\n"


async def _sse_stream(event_type: str, text: str, session_id: str, extra: dict[str, object] | None = None) -> AsyncIterator[str]:
    """Chunk the final response into small pieces and stream them as SSE
    events. CrewAI's kickoff() only returns a complete result, not a token
    stream — chunking the finished text is plan.md's documented acceptable
    approximation for a POC ("streaming the final response in chunks")."""
    words = text.split(" ")
    for i in range(0, len(words), _STREAM_CHUNK_WORDS):
        chunk_words = words[i : i + _STREAM_CHUNK_WORDS]
        chunk = " ".join(chunk_words) + (" " if i + _STREAM_CHUNK_WORDS < len(words) else "")
        yield _sse(event_type, content=chunk)
        await asyncio.sleep(_STREAM_CHUNK_DELAY_SECONDS)
    yield _sse("done", session_id=session_id, **(extra or {}))


async def _sse_turn(
    steps: list[Step],
    final_event_type: str,
    final_text: str,
    session_id: str,
    extra: dict[str, object] | None = None,
) -> AsyncIterator[str]:
    """Replay this turn's guardrail/tool steps as a short animated
    sequence before streaming the final answer.

    Not literally concurrent with the agent's run — crew.kickoff() has
    already finished by the time this generator starts (it's fully
    synchronous, see the module docstring), so these steps are known
    upfront, not observed live. The per-step delay is the same documented
    approximation `_sse_stream` already uses for the final text: there's
    no token/event stream to tap into mid-run, so a staged replay is what
    "watching the agent work" looks like for this POC.
    """
    for step in steps:
        yield _sse("step", kind=step.kind, status=step.status, label=step.label, detail=step.detail)
        await asyncio.sleep(_STEP_DELAY_SECONDS)
    async for event in _sse_stream(final_event_type, final_text, session_id, extra):
        yield event


@router.post("/api/chat")
async def chat(request: Request, body: ChatRequest) -> StreamingResponse:
    auth_context = request.state.auth_context
    correlation_id = request.state.correlation_id

    session_store = request.app.state.session_store
    audit_logger = request.app.state.audit_logger
    cost_tracker = request.app.state.cost_tracker

    # 1. Resolve session: reuse only if it belongs to this authenticated
    #    customer, otherwise start fresh (never silently attach to
    #    someone else's session_id).
    session = None
    if body.session_id:
        session = await session_store.get_session(body.session_id)
        if session is not None and session.customer_id != auth_context.customer_id:
            raise HTTPException(status_code=403, detail="Session does not belong to the authenticated customer")
    if session is None:
        session = await session_store.create_session(auth_context.customer_id)

    # PII redaction targets what gets persisted (session history, audit
    # log) — the coordinator gets the raw message this turn so a legitimate
    # "update my KYC with PAN ABCDE1234F" still works. See Stage 11 notes.
    redacted_message = get_pii_redactor().redact(body.message)

    # 2. Input guard: fast, deterministic, no LLM call.
    guard_result = check_input(body.message)
    if not guard_result.allowed:
        refusal = guard_result.message or FRIENDLY_UNEXPECTED_ERROR
        await session_store.add_message(session.session_id, ChatMessage(role="user", content=redacted_message))
        await session_store.add_message(session.session_id, ChatMessage(role="assistant", content=refusal))
        await audit_logger.log(
            AuditEvent(
                correlation_id=correlation_id,
                session_id=session.session_id,
                customer_id=auth_context.customer_id,
                event_type="guardrail_trigger",
                action=guard_result.violation.value if guard_result.violation else "unknown",
                input_summary=redacted_message[:500],
                output_summary=refusal[:500],
                status="blocked",
            )
        )
        blocked_step = Step(
            "guardrail",
            "blocked",
            "Input guardrail",
            guard_result.violation.value if guard_result.violation else "blocked",
        )
        return StreamingResponse(
            _sse_turn([blocked_step], "blocked", refusal, session.session_id), media_type="text/event-stream"
        )

    # 3. Human handoff pre-check — deterministic, runs before the coordinator
    #    so an explicit "speak to a human" never waits on an LLM call.
    handoff_reason = detect_handoff(body.message, session)
    if handoff_reason is not None:
        handoff = build_handoff_response(handoff_reason, session)
        await session_store.add_message(session.session_id, ChatMessage(role="user", content=redacted_message))
        await session_store.add_message(session.session_id, ChatMessage(role="assistant", content=handoff.message))
        await audit_logger.log(
            AuditEvent(
                correlation_id=correlation_id,
                session_id=session.session_id,
                customer_id=auth_context.customer_id,
                event_type="agent_decision",
                action="human_handoff",
                input_summary=redacted_message[:500],
                output_summary=handoff.message[:500],
                status="handoff",
                metadata={"reason": handoff_reason.value, "department": handoff.department},
            )
        )
        handoff_steps = [
            Step("guardrail", "pass", "Input guardrail", "no issues detected"),
            Step("handoff", "triggered", "Human handoff", handoff_reason.value),
        ]
        return StreamingResponse(
            _sse_turn(
                handoff_steps,
                "handoff",
                handoff.message,
                session.session_id,
                extra={
                    "reason": handoff_reason.value,
                    "department": handoff.department,
                    "estimated_wait_time": handoff.estimated_wait_time,
                },
            ),
            media_type="text/event-stream",
        )

    # 4. Build the coordinator crew for this turn. circuit_breaker is the
    #    process-wide singleton (state must persist across requests);
    #    everything else is fresh per turn.
    llm = create_llm()
    tool_call_tracker = ToolCallTracker()
    tools = build_domain_tools(
        circuit_breaker=default_circuit_breaker,
        audit_logger=audit_logger,
        auth_context=auth_context,
        correlation_id=correlation_id,
        session_id=session.session_id,
        tool_call_tracker=tool_call_tracker,
    )
    context_messages = ContextManager().build_context(session, llm)
    context_session = session.model_copy(update={"messages": context_messages})

    try:
        crew = build_coordinator_crew(body.message, context_session, llm, tools, auth_context)
        result = await asyncio.to_thread(crew.kickoff)
        raw_response = _strip_hidden_reasoning_channels(result.raw)
    except Exception as exc:
        # Full traceback to the app log stream (stdout/stderr) — the
        # audit_logger entry below only carries str(exc)[:500] and, in
        # deployments with no persistent disk (e.g. Render's free tier
        # writing to /tmp), may not even survive a restart. Without this,
        # a coordinator failure looks identical to a healthy 200 response
        # at the HTTP/log-line level, with zero trace of what broke.
        logger.exception("Coordinator crew failed for session %s", session.session_id)
        await audit_logger.log(
            AuditEvent(
                correlation_id=correlation_id,
                session_id=session.session_id,
                customer_id=auth_context.customer_id,
                event_type="agent_decision",
                action="coordinator_error",
                input_summary=redacted_message[:500],
                output_summary=str(exc)[:500],
                status="error",
            )
        )
        error_steps = [Step("guardrail", "pass", "Input guardrail", "no issues detected")]
        error_steps += [_tool_step(a) for a in tool_call_tracker.activity]
        return StreamingResponse(
            _sse_turn(error_steps, "error", FRIENDLY_UNEXPECTED_ERROR, session.session_id),
            media_type="text/event-stream",
        )

    # 5. Cost tracking, from CrewAI's own usage metrics.
    usage = getattr(crew, "usage_metrics", None)
    if usage is not None:
        await cost_tracker.record_usage(
            session.session_id, settings.llm_provider, usage.prompt_tokens, usage.completion_tokens
        )

    # 6. Output guard: PII masking, financial-advice filter, hallucination
    #    heuristic, response-length cap.
    output_result = check_output(raw_response, tool_call_tracker.any_called)
    final_text = output_result.text

    # 7. Persist this turn.
    await session_store.add_message(session.session_id, ChatMessage(role="user", content=redacted_message))
    await session_store.add_message(session.session_id, ChatMessage(role="assistant", content=final_text))

    await audit_logger.log(
        AuditEvent(
            correlation_id=correlation_id,
            session_id=session.session_id,
            customer_id=auth_context.customer_id,
            event_type="agent_decision",
            action="coordinator_response",
            input_summary=redacted_message[:500],
            output_summary=final_text[:500],
            status="success",
            metadata={
                "guardrail_violations": [v.value for v in output_result.violations],
                "tools_called": tool_call_tracker.called_tools,
            },
        )
    )

    output_guardrail_step = (
        Step("guardrail", "modified", "Output guardrail", ", ".join(v.value for v in output_result.violations))
        if output_result.violations
        else Step("guardrail", "pass", "Output guardrail", "no issues detected")
    )
    steps = (
        [Step("guardrail", "pass", "Input guardrail", "no issues detected")]
        + [_tool_step(a) for a in tool_call_tracker.activity]
        + [output_guardrail_step]
    )

    return StreamingResponse(
        _sse_turn(steps, "message", final_text, session.session_id), media_type="text/event-stream"
    )
