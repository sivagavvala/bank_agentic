import time
from dataclasses import dataclass, field
from enum import Enum

FALLBACK_MESSAGE = "Service temporarily unavailable, please try again shortly."


class CircuitState(str, Enum):
    CLOSED = "closed"  # normal operation
    OPEN = "open"  # failing, reject fast
    HALF_OPEN = "half_open"  # testing recovery


@dataclass
class _Circuit:
    state: CircuitState = CircuitState.CLOSED
    failure_count: int = 0
    opened_at: float = field(default=0.0)
    half_open_calls: int = 0


class CircuitBreaker:
    """In-process, per-service circuit breaker (state not persisted — POC scope).

    - failure_threshold consecutive failures (CLOSED) -> OPEN
    - recovery_timeout seconds in OPEN -> HALF_OPEN
    - half_open_max_calls test calls allowed in HALF_OPEN; any failure -> OPEN,
      exhausting the test calls successfully -> CLOSED

    One instance tracks every service by name (accounts, transactions,
    services), so a single shared CircuitBreaker should be constructed once
    and passed to every tool.
    """

    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout: float = 30.0,
        half_open_max_calls: int = 2,
    ) -> None:
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.half_open_max_calls = half_open_max_calls
        self._circuits: dict[str, _Circuit] = {}

    def _get(self, service_name: str) -> _Circuit:
        if service_name not in self._circuits:
            self._circuits[service_name] = _Circuit()
        return self._circuits[service_name]

    def allow_request(self, service_name: str) -> bool:
        """Call before attempting a call. False means: don't call, use the fallback."""
        circuit = self._get(service_name)

        if circuit.state == CircuitState.CLOSED:
            return True

        if circuit.state == CircuitState.OPEN:
            if time.monotonic() - circuit.opened_at >= self.recovery_timeout:
                circuit.state = CircuitState.HALF_OPEN
                circuit.half_open_calls = 0
            else:
                return False

        # HALF_OPEN
        if circuit.half_open_calls < self.half_open_max_calls:
            circuit.half_open_calls += 1
            return True
        return False

    def record_success(self, service_name: str) -> None:
        circuit = self._get(service_name)
        circuit.state = CircuitState.CLOSED
        circuit.failure_count = 0
        circuit.half_open_calls = 0

    def record_failure(self, service_name: str) -> None:
        circuit = self._get(service_name)
        if circuit.state == CircuitState.HALF_OPEN:
            # A failed test call during recovery re-opens the circuit immediately.
            circuit.state = CircuitState.OPEN
            circuit.opened_at = time.monotonic()
            circuit.failure_count = self.failure_threshold
            return

        circuit.failure_count += 1
        if circuit.failure_count >= self.failure_threshold:
            circuit.state = CircuitState.OPEN
            circuit.opened_at = time.monotonic()

    def get_state(self, service_name: str) -> CircuitState:
        return self._get(service_name).state


# Shared across all tool instances within the process so failures on one
# request affect the breaker's view of the next.
default_circuit_breaker = CircuitBreaker()
