from dataclasses import dataclass


@dataclass
class ToolActivity:
    """One tool-call attempt, whatever its outcome — used to replay the
    turn's tool activity in the UI (see chat.py's "step" SSE events)."""

    tool_name: str
    status: str  # "success" | "denied" | "blocked" | "error"
    summary: str


class ToolCallTracker:
    """Tracks tool activity during a single coordinator turn. Constructed
    fresh per request (like CircuitBreaker and AuditLogger, one instance
    shared across that turn's tool instances).

    `called_tools`/`any_called` track successes only — read by the output
    guard's hallucination heuristic: a response citing a specific balance
    or amount is only trustworthy if a tool call actually backed it.
    `activity` records every attempt regardless of outcome, for the UI's
    step-by-step replay, and must not be used for the hallucination check
    (a denied or failed call backs nothing)."""

    def __init__(self) -> None:
        self.called_tools: list[str] = []
        self.activity: list[ToolActivity] = []

    def record(self, tool_name: str) -> None:
        self.called_tools.append(tool_name)

    def record_activity(self, tool_name: str, status: str, summary: str) -> None:
        self.activity.append(ToolActivity(tool_name=tool_name, status=status, summary=summary))

    @property
    def any_called(self) -> bool:
        return bool(self.called_tools)
