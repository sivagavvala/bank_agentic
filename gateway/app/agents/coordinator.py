"""The coordinator agent: a single CrewAI agent holding every domain tool.

Per plan.md's design decision: no hierarchical process, no sub-agent
delegation. With small local Ollama models, multi-hop agent handoffs
(coordinator -> sub-agent -> tool) degrade badly — one agent with all
tools, guided by its goal/backstory on which tool fits which request, is
both simpler and more reliable at this scale.
"""

from crewai import LLM, Agent, Crew, Process, Task
from crewai.tools import BaseTool

from app.agents.tools.accounts_tools import GetAccountInfoTool, GetBalanceTool
from app.agents.tools.service_tools import ChangeAddressTool, RequestChequeBookTool, UpdateKYCTool
from app.agents.tools.transaction_tools import GetStatementTool, GetTransactionsTool
from app.services.audit_logger import AuditLogger
from app.services.auth_service import AuthContext
from app.services.circuit_breaker import CircuitBreaker
from app.services.session_store import SessionData
from app.services.tool_call_tracker import ToolCallTracker

COORDINATOR_ROLE = "Senior Banking Assistant Coordinator"

COORDINATOR_GOAL = (
    "Understand what the customer needs and route it to the correct banking "
    "tool. Never fabricate account data — every balance, transaction, or "
    "request status you state must come from a tool call, not from memory "
    "or guesswork. If the request is ambiguous, ask a clarifying question "
    "instead of guessing. If the customer asks to speak with a human, or "
    "the request falls outside banking services (balances, transactions, "
    "statements, address changes, cheque books, KYC updates), say you'll "
    "connect them with a human representative rather than attempting it "
    "yourself."
)

COORDINATOR_BACKSTORY = (
    "You are an experienced banking operations coordinator with ten years "
    "at a retail bank's contact center. You know the bank's products "
    "inside out, you're precise with numbers, and you never invent account "
    "details — if a tool hasn't given you the information, you say you "
    "don't have it rather than guessing. You're courteous, concise, and "
    "always speak like a professional bank representative."
)

_MAX_HISTORY_MESSAGES = 10


def build_domain_tools(
    circuit_breaker: CircuitBreaker,
    audit_logger: AuditLogger,
    auth_context: AuthContext,
    correlation_id: str,
    session_id: str,
    tool_call_tracker: ToolCallTracker,
) -> list[BaseTool]:
    """Construct every domain tool the coordinator may call, all sharing
    this request's context. `circuit_breaker` should be the process-wide
    singleton (state must persist across requests); the rest are
    request-scoped."""
    kwargs = dict(
        circuit_breaker=circuit_breaker,
        audit_logger=audit_logger,
        auth_context=auth_context,
        correlation_id=correlation_id,
        session_id=session_id,
        tool_call_tracker=tool_call_tracker,
    )
    return [
        GetBalanceTool(**kwargs),
        GetAccountInfoTool(**kwargs),
        GetTransactionsTool(**kwargs),
        GetStatementTool(**kwargs),
        ChangeAddressTool(**kwargs),
        RequestChequeBookTool(**kwargs),
        UpdateKYCTool(**kwargs),
    ]


def build_coordinator_crew(
    user_message: str,
    session: SessionData,
    llm: LLM,
    tools: list[BaseTool],
    auth_context: AuthContext,
) -> Crew:
    """Build a one-agent, one-task, Process.sequential crew for a single
    conversational turn. `tools` is every domain tool the coordinator may
    call, already constructed for this request's auth_context/session."""
    agent = Agent(
        role=COORDINATOR_ROLE,
        goal=COORDINATOR_GOAL,
        backstory=COORDINATOR_BACKSTORY,
        llm=llm,
        tools=tools,
        allow_delegation=False,
        verbose=False,
    )

    task = Task(
        description=(
            f"Conversation so far:\n{_format_history(session)}\n\n"
            f"Customer's new message: {user_message}\n\n"
            f"The authenticated customer is {auth_context.customer_id} "
            f"({auth_context.tier.value} tier). Use the available tools to "
            f"answer with real data — never state a balance, transaction, or "
            f"request status you haven't retrieved via a tool call."
        ),
        expected_output=(
            "A clear, courteous response to the customer's banking request, "
            "grounded in tool results where applicable."
        ),
        agent=agent,
    )

    return Crew(agents=[agent], tasks=[task], process=Process.sequential, verbose=False)


def _format_history(session: SessionData, last_n: int = _MAX_HISTORY_MESSAGES) -> str:
    if not session.messages:
        return "(no previous messages)"
    return "\n".join(f"{msg.role}: {msg.content}" for msg in session.messages[-last_n:])
