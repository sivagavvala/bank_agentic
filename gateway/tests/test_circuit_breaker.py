import time

from app.services.circuit_breaker import CircuitBreaker, CircuitState


def test_starts_closed_and_allows_requests():
    cb = CircuitBreaker()
    assert cb.get_state("accounts") == CircuitState.CLOSED
    assert cb.allow_request("accounts") is True


def test_opens_after_consecutive_failures():
    cb = CircuitBreaker(failure_threshold=3)
    for _ in range(2):
        cb.record_failure("accounts")
    assert cb.get_state("accounts") == CircuitState.CLOSED  # not yet at threshold

    cb.record_failure("accounts")
    assert cb.get_state("accounts") == CircuitState.OPEN
    assert cb.allow_request("accounts") is False


def test_success_resets_failure_count():
    cb = CircuitBreaker(failure_threshold=3)
    cb.record_failure("accounts")
    cb.record_failure("accounts")
    cb.record_success("accounts")
    cb.record_failure("accounts")
    cb.record_failure("accounts")
    # Two more failures after a reset shouldn't be enough to trip a
    # threshold-of-3 breaker.
    assert cb.get_state("accounts") == CircuitState.CLOSED


def test_transitions_to_half_open_after_recovery_timeout():
    cb = CircuitBreaker(failure_threshold=1, recovery_timeout=0.05, half_open_max_calls=2)
    cb.record_failure("accounts")
    assert cb.get_state("accounts") == CircuitState.OPEN
    assert cb.allow_request("accounts") is False  # still within recovery window

    time.sleep(0.06)
    assert cb.allow_request("accounts") is True  # first half-open test call
    assert cb.get_state("accounts") == CircuitState.HALF_OPEN


def test_half_open_success_closes_circuit():
    cb = CircuitBreaker(failure_threshold=1, recovery_timeout=0.05, half_open_max_calls=2)
    cb.record_failure("accounts")
    time.sleep(0.06)
    assert cb.allow_request("accounts") is True
    cb.record_success("accounts")
    assert cb.get_state("accounts") == CircuitState.CLOSED
    assert cb.allow_request("accounts") is True


def test_half_open_failure_reopens_circuit():
    cb = CircuitBreaker(failure_threshold=1, recovery_timeout=0.05, half_open_max_calls=2)
    cb.record_failure("accounts")
    time.sleep(0.06)
    assert cb.allow_request("accounts") is True  # enters half-open
    cb.record_failure("accounts")
    assert cb.get_state("accounts") == CircuitState.OPEN
    assert cb.allow_request("accounts") is False


def test_half_open_call_limit_enforced():
    cb = CircuitBreaker(failure_threshold=1, recovery_timeout=0.05, half_open_max_calls=2)
    cb.record_failure("accounts")
    time.sleep(0.06)
    assert cb.allow_request("accounts") is True  # test call 1
    assert cb.allow_request("accounts") is True  # test call 2
    assert cb.allow_request("accounts") is False  # exceeds half_open_max_calls


def test_services_track_independent_state():
    cb = CircuitBreaker(failure_threshold=1)
    cb.record_failure("accounts")
    assert cb.get_state("accounts") == CircuitState.OPEN
    assert cb.get_state("transactions") == CircuitState.CLOSED
    assert cb.allow_request("transactions") is True
