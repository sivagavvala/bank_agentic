import pytest

from app.agents.llm_factory import create_llm
from app.agents.tools.accounts_tools import GetBalanceTool
from app.agents.tools.service_tools import RequestChequeBookTool
from app.config import LLMProvider
from app.services.circuit_breaker import FALLBACK_MESSAGE, CircuitBreaker

# --- LLM factory ------------------------------------------------------------


def test_create_llm_defaults_to_ollama():
    llm = create_llm()
    assert "llama3.1:8b" in llm.model or llm.model.endswith("llama3.1:8b")


def test_create_llm_explicit_provider_overrides_default():
    llm = create_llm(LLMProvider.OLLAMA)
    assert llm.model  # constructs without error


def test_create_llm_azure_without_config_raises():
    with pytest.raises(ValueError):
        create_llm(LLMProvider.AZURE_OPENAI)


def test_create_llm_bedrock_without_config_raises():
    with pytest.raises(ValueError):
        create_llm(LLMProvider.BEDROCK)


def test_create_llm_groq_without_config_raises():
    with pytest.raises(ValueError):
        create_llm(LLMProvider.GROQ)


def test_create_llm_groq_with_config_builds(monkeypatch):
    monkeypatch.setattr("app.agents.llm_factory.settings.groq_api_key", "test-key")
    llm = create_llm(LLMProvider.GROQ)
    assert "openai/gpt-oss-20b" in llm.model


# --- BaseMCPTool: RBAC, circuit breaker, audit logging ----------------------
# HTTP calls are monkeypatched out — these tests exercise the real
# production tool classes' wiring without needing live MCP services.


def _make_balance_tool(auth, circuit_breaker, audit_logger, tool_call_tracker=None):
    return GetBalanceTool(
        circuit_breaker=circuit_breaker,
        audit_logger=audit_logger,
        auth_context=auth,
        correlation_id="corr-1",
        session_id="sess-1",
        tool_call_tracker=tool_call_tracker,
    )


def test_successful_call_returns_data_and_records_audit_and_tracker(
    monkeypatch, basic_auth, circuit_breaker, fake_audit_logger, tool_call_tracker
):
    monkeypatch.setattr(GetBalanceTool, "_get", lambda self, path, params=None: {"balance": "45230.50"})

    tool = _make_balance_tool(basic_auth, circuit_breaker, fake_audit_logger, tool_call_tracker)
    result = tool.run()

    assert "45230.50" in result
    assert tool_call_tracker.any_called is True
    assert "get_balance" in tool_call_tracker.called_tools
    assert any(e.status == "success" and e.action == "get_balance" for e in fake_audit_logger.events)
    assert len(tool_call_tracker.activity) == 1
    assert tool_call_tracker.activity[0].tool_name == "get_balance"
    assert tool_call_tracker.activity[0].status == "success"


def test_permission_denied_never_calls_http_and_is_audited(
    monkeypatch, basic_auth, circuit_breaker, fake_audit_logger, tool_call_tracker
):
    called = False

    def _fail_if_called(self, path, json_body):
        nonlocal called
        called = True
        return {}

    monkeypatch.setattr(RequestChequeBookTool, "_post", _fail_if_called)

    tool = RequestChequeBookTool(
        circuit_breaker=circuit_breaker,
        audit_logger=fake_audit_logger,
        auth_context=basic_auth,  # Basic tier lacks REQUEST_CHEQUE_BOOK
        correlation_id="corr-1",
        session_id="sess-1",
        tool_call_tracker=tool_call_tracker,
    )
    result = tool.run()

    assert called is False
    assert "Basic" in result
    assert tool_call_tracker.any_called is False
    assert any(e.status == "denied" for e in fake_audit_logger.events)
    assert len(tool_call_tracker.activity) == 1
    assert tool_call_tracker.activity[0].status == "denied"


def test_standard_tier_still_denied_request_cheque_book(monkeypatch, standard_auth, circuit_breaker, fake_audit_logger):
    # REQUEST_CHEQUE_BOOK is Premium-only (see TIER_PERMISSIONS) — confirms
    # the denial path fires for Standard too, not just Basic.
    called = False

    def _fail_if_called(self, path, json_body):
        nonlocal called
        called = True
        return {}

    monkeypatch.setattr(RequestChequeBookTool, "_post", _fail_if_called)
    tool = RequestChequeBookTool(
        circuit_breaker=circuit_breaker,
        audit_logger=fake_audit_logger,
        auth_context=standard_auth,
        correlation_id="corr-1",
        session_id="sess-1",
    )
    result = tool.run()
    assert called is False
    assert "isn't available" in result


def test_premium_tier_granted_request_cheque_book(monkeypatch, premium_auth, circuit_breaker, fake_audit_logger):
    monkeypatch.setattr(
        RequestChequeBookTool, "_post", lambda self, path, json_body: {"request_id": "SR-0099", "status": "pending"}
    )
    tool = RequestChequeBookTool(
        circuit_breaker=circuit_breaker,
        audit_logger=fake_audit_logger,
        auth_context=premium_auth,
        correlation_id="corr-1",
        session_id="sess-1",
    )
    result = tool.run()
    assert "SR-0099" in result


def test_circuit_open_returns_fallback_without_calling_http(
    monkeypatch, premium_auth, fake_audit_logger, tool_call_tracker
):
    cb = CircuitBreaker(failure_threshold=1)
    cb.record_failure("accounts")  # trips the breaker open

    called = False

    def _fail_if_called(self, path, params=None):
        nonlocal called
        called = True
        return {}

    monkeypatch.setattr(GetBalanceTool, "_get", _fail_if_called)

    tool = _make_balance_tool(premium_auth, cb, fake_audit_logger, tool_call_tracker)
    result = tool.run()

    assert called is False
    assert result == FALLBACK_MESSAGE
    assert any(e.status == "blocked" for e in fake_audit_logger.events)
    assert len(tool_call_tracker.activity) == 1
    assert tool_call_tracker.activity[0].status == "blocked"


def test_http_failure_records_circuit_breaker_failure_and_friendly_error(
    monkeypatch, premium_auth, circuit_breaker, fake_audit_logger, tool_call_tracker
):
    def _raise(self, path, params=None):
        raise ConnectionError("simulated network failure")

    monkeypatch.setattr(GetBalanceTool, "_get", _raise)

    tool = _make_balance_tool(premium_auth, circuit_breaker, fake_audit_logger, tool_call_tracker)
    result = tool.run()

    assert "trouble accessing" in result
    # Default failure_threshold is 5 — one failure shouldn't trip it open yet,
    # but it must have been recorded (verified via the threshold test below).
    assert circuit_breaker.get_state("accounts").value == "closed"
    assert any(e.status == "error" for e in fake_audit_logger.events)
    assert len(tool_call_tracker.activity) == 1
    assert tool_call_tracker.activity[0].status == "error"


def test_http_failure_eventually_trips_circuit_open(monkeypatch, premium_auth, fake_audit_logger):
    def _raise(self, path, params=None):
        raise ConnectionError("simulated network failure")

    monkeypatch.setattr(GetBalanceTool, "_get", _raise)
    cb = CircuitBreaker(failure_threshold=3)

    for _ in range(3):
        tool = _make_balance_tool(premium_auth, cb, fake_audit_logger)
        tool.run()

    assert cb.get_state("accounts").value == "open"
