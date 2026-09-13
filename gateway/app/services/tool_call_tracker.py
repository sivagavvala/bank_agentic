class ToolCallTracker:
    """Tracks whether any tool was actually invoked during a single
    coordinator turn. Constructed fresh per request (like CircuitBreaker
    and AuditLogger, one instance shared across that turn's tool
    instances) and read afterward by the output guard's hallucination
    heuristic: a response citing a specific balance or amount is only
    trustworthy if a tool call actually backed it."""

    def __init__(self) -> None:
        self.called_tools: list[str] = []

    def record(self, tool_name: str) -> None:
        self.called_tools.append(tool_name)

    @property
    def any_called(self) -> bool:
        return bool(self.called_tools)
