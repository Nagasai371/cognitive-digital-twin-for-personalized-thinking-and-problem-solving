from collections import Counter
from typing import Any

from sqlalchemy.orm import Session

from app.models.behavior_event import BehaviorEvent
from app.services.behavior_service import get_session_events


# Keywords that suggest a brute-force approach in code edits
BRUTE_FORCE_KEYWORDS = ["for i in range", "for j in range", "nested for", "n * n", "n**2", "n^2", "O(n^2)", "O(n^3)"]

# Keywords that suggest optimization awareness
OPTIMIZATION_KEYWORDS = ["dict", "set", "hash", "cache", "memo", "dp[", "dynamic", "binary search", "two pointer", "sliding window", "sorted", "bisect"]


def analyze_session(db: Session, session_id: int) -> dict[str, Any]:
    """Analyze a session's behavior events and compute all behavioral features.

    Returns a dict matching the BehaviorFeatures schema with all computed values.
    """
    events = get_session_events(db, session_id)
    if not events:
        return _default_features()

    features: dict[str, Any] = {}

    # --- Time features ---
    features["time_to_first_attempt"] = _compute_time_to_first_attempt(events)
    features["average_attempt_time"] = _compute_average_attempt_time(events)
    features["time_between_attempts"] = _compute_time_between_attempts(events)
    features["idle_duration"] = _compute_idle_duration(events)

    # --- Error features ---
    features["error_rate"] = _compute_error_rate(events)
    features["compilation_error_rate"] = _compute_compilation_error_rate(events)
    features["same_error_frequency"] = _compute_same_error_frequency(events)
    features["retry_rate"] = _compute_retry_rate(events)

    # --- Help-seeking features ---
    features["hint_frequency"] = _compute_hint_frequency(events)
    features["time_after_hint"] = _compute_time_after_hint(events)
    features["hint_to_solution_ratio"] = _compute_hint_to_solution_ratio(events)

    # --- Strategy features ---
    features["strategy_switch_frequency"] = _compute_strategy_switch_frequency(events)
    features["brute_force_attempt"] = _compute_brute_force_attempt(events)
    features["optimization_attempt"] = _compute_optimization_attempt(events)
    features["debugging_frequency"] = _compute_debugging_frequency(events)

    # --- Persistence features ---
    features["number_of_retries"] = _compute_number_of_retries(events)
    features["time_before_giving_up"] = _compute_time_before_giving_up(events)

    return features


def _default_features() -> dict[str, Any]:
    """Return default feature values when no events exist."""
    return {
        "time_to_first_attempt": 0.0,
        "average_attempt_time": 0.0,
        "time_between_attempts": 0.0,
        "idle_duration": 0.0,
        "error_rate": 0.0,
        "compilation_error_rate": 0.0,
        "same_error_frequency": 0.0,
        "retry_rate": 0.0,
        "hint_frequency": 0.0,
        "time_after_hint": 0.0,
        "hint_to_solution_ratio": 0.0,
        "strategy_switch_frequency": 0.0,
        "brute_force_attempt": 0.0,
        "optimization_attempt": 0.0,
        "debugging_frequency": 0.0,
        "number_of_retries": 0,
        "time_before_giving_up": 0.0,
    }


def _compute_time_to_first_attempt(events: list[BehaviorEvent]) -> float:
    """Time from SESSION_START to first CODE_RUN in seconds."""
    start_event = None
    first_run = None

    for evt in events:
        if evt.event_type == "SESSION_START" and start_event is None:
            start_event = evt
        if evt.event_type == "CODE_RUN" and first_run is None:
            first_run = evt
            break

    if start_event is None or first_run is None:
        return 0.0

    delta = (first_run.timestamp - start_event.timestamp).total_seconds()
    return max(0.0, delta)


def _compute_average_attempt_time(events: list[BehaviorEvent]) -> float:
    """Average time between consecutive CODE_RUN events."""
    run_times = [evt.timestamp for evt in events if evt.event_type == "CODE_RUN"]

    if len(run_times) < 2:
        return 0.0

    deltas = []
    for i in range(1, len(run_times)):
        delta = (run_times[i] - run_times[i - 1]).total_seconds()
        if delta >= 0:
            deltas.append(delta)

    return sum(deltas) / len(deltas) if deltas else 0.0


def _compute_time_between_attempts(events: list[BehaviorEvent]) -> float:
    """Median time between consecutive CODE_RUN events."""
    run_times = [evt.timestamp for evt in events if evt.event_type == "CODE_RUN"]

    if len(run_times) < 2:
        return 0.0

    deltas = []
    for i in range(1, len(run_times)):
        delta = (run_times[i] - run_times[i - 1]).total_seconds()
        if delta >= 0:
            deltas.append(delta)

    if not deltas:
        return 0.0

    sorted_deltas = sorted(deltas)
    mid = len(sorted_deltas) // 2
    if len(sorted_deltas) % 2 == 0:
        return (sorted_deltas[mid - 1] + sorted_deltas[mid]) / 2.0
    return float(sorted_deltas[mid])


def _compute_idle_duration(events: list[BehaviorEvent]) -> float:
    """Total duration of gaps > 60 seconds between consecutive events."""
    if len(events) < 2:
        return 0.0

    idle_total = 0.0
    for i in range(1, len(events)):
        delta = (events[i].timestamp - events[i - 1].timestamp).total_seconds()
        if delta > 60.0:
            idle_total += delta

    return idle_total


def _compute_error_rate(events: list[BehaviorEvent]) -> float:
    """Ratio of error events (COMPILATION_ERROR, TEST_FAILURE) to total events."""
    if not events:
        return 0.0

    error_types = {"COMPILATION_ERROR", "TEST_FAILURE"}
    error_count = sum(1 for evt in events if evt.event_type in error_types)
    return error_count / len(events)


def _compute_compilation_error_rate(events: list[BehaviorEvent]) -> float:
    """Ratio of COMPILATION_ERROR events to total CODE_RUN + COMPILATION_ERROR events."""
    code_runs = sum(1 for evt in events if evt.event_type == "CODE_RUN")
    comp_errors = sum(1 for evt in events if evt.event_type == "COMPILATION_ERROR")
    total = code_runs + comp_errors

    if total == 0:
        return 0.0

    return comp_errors / total


def _compute_same_error_frequency(events: list[BehaviorEvent]) -> float:
    """Frequency of duplicate error messages. Normalized by total error count."""
    error_messages = []
    for evt in events:
        if evt.event_type in ("COMPILATION_ERROR", "TEST_FAILURE"):
            msg = ""
            if evt.metadata_json:
                msg = evt.metadata_json.get("error_message", "") or evt.metadata_json.get("error", "")
            error_messages.append(msg)

    if not error_messages:
        return 0.0

    counter = Counter(error_messages)
    total_errors = len(error_messages)
    duplicates = sum(count - 1 for count in counter.values() if count > 1)
    return duplicates / total_errors


def _compute_retry_rate(events: list[BehaviorEvent]) -> float:
    """Ratio of CODE_RUN events that follow a TEST_FAILURE within 30 seconds."""
    code_runs_after_failure = 0
    total_code_runs = 0

    for i, evt in enumerate(events):
        if evt.event_type == "CODE_RUN":
            total_code_runs += 1
            # Check if there was a TEST_FAILURE in the previous events within 30 seconds
            for j in range(i - 1, max(i - 5, -1), -1):
                prev = events[j]
                if prev.event_type == "TEST_FAILURE":
                    delta = (evt.timestamp - prev.timestamp).total_seconds()
                    if 0 <= delta <= 30:
                        code_runs_after_failure += 1
                        break
                elif prev.event_type in ("CODE_RUN", "HINT_REQUEST", "HINT_VIEW"):
                    break

    if total_code_runs == 0:
        return 0.0

    return code_runs_after_failure / total_code_runs


def _compute_hint_frequency(events: list[BehaviorEvent]) -> float:
    """Number of hints per 10 minutes of session duration."""
    if len(events) < 2:
        return 0.0

    session_duration_minutes = (events[-1].timestamp - events[0].timestamp).total_seconds() / 60.0
    if session_duration_minutes <= 0:
        return 0.0

    hint_count = sum(1 for evt in events if evt.event_type == "HINT_REQUEST")
    return (hint_count / session_duration_minutes) * 10.0


def _compute_time_after_hint(events: list[BehaviorEvent]) -> float:
    """Average time from HINT_REQUEST to next CODE_RUN."""
    hint_indices = [i for i, evt in enumerate(events) if evt.event_type == "HINT_REQUEST"]

    if not hint_indices:
        return 0.0

    times: list[float] = []
    for idx in hint_indices:
        for j in range(idx + 1, len(events)):
            if events[j].event_type == "CODE_RUN":
                delta = (events[j].timestamp - events[idx].timestamp).total_seconds()
                if delta >= 0:
                    times.append(delta)
                break

    return sum(times) / len(times) if times else 0.0


def _compute_hint_to_solution_ratio(events: list[BehaviorEvent]) -> float:
    """Ratio of hints requested to total CODE_RUN attempts."""
    hint_count = sum(1 for evt in events if evt.event_type == "HINT_REQUEST")
    run_count = sum(1 for evt in events if evt.event_type == "CODE_RUN")

    if run_count == 0:
        return 0.0

    return hint_count / run_count


def _compute_strategy_switch_frequency(events: list[BehaviorEvent]) -> float:
    """Number of STRATEGY_CHANGE events per minute of session duration."""
    if len(events) < 2:
        return 0.0

    session_duration_minutes = (events[-1].timestamp - events[0].timestamp).total_seconds() / 60.0
    if session_duration_minutes <= 0:
        return 0.0

    switch_count = sum(1 for evt in events if evt.event_type == "STRATEGY_CHANGE")
    return switch_count / session_duration_minutes


def _compute_brute_force_attempt(events: list[BehaviorEvent]) -> float:
    """Detect brute force attempts from CODE_EDIT metadata. Returns 0.0 or 1.0."""
    for evt in events:
        if evt.event_type == "CODE_EDIT" and evt.metadata_json:
            code = evt.metadata_json.get("code", "") or evt.metadata_json.get("content", "")
            code_lower = code.lower()
            for keyword in BRUTE_FORCE_KEYWORDS:
                if keyword.lower() in code_lower:
                    return 1.0
    return 0.0


def _compute_optimization_attempt(events: list[BehaviorEvent]) -> float:
    """Detect optimization-aware code edits. Returns 0.0 or 1.0."""
    for evt in events:
        if evt.event_type == "CODE_EDIT" and evt.metadata_json:
            code = evt.metadata_json.get("code", "") or evt.metadata_json.get("content", "")
            code_lower = code.lower()
            for keyword in OPTIMIZATION_KEYWORDS:
                if keyword.lower() in code_lower:
                    return 1.0
    return 0.0


def _compute_debugging_frequency(events: list[BehaviorEvent]) -> float:
    """Frequency of CODE_RUN events that follow a TEST_FAILURE (debugging attempts per minute)."""
    if len(events) < 2:
        return 0.0

    session_duration_minutes = (events[-1].timestamp - events[0].timestamp).total_seconds() / 60.0
    if session_duration_minutes <= 0:
        return 0.0

    debug_attempts = 0
    for i, evt in enumerate(events):
        if evt.event_type == "CODE_RUN":
            for j in range(i - 1, max(i - 5, -1), -1):
                prev = events[j]
                if prev.event_type == "TEST_FAILURE":
                    delta = (evt.timestamp - prev.timestamp).total_seconds()
                    if 0 <= delta <= 30:
                        debug_attempts += 1
                        break
                elif prev.event_type in ("CODE_RUN", "HINT_REQUEST", "HINT_VIEW"):
                    break

    return debug_attempts / session_duration_minutes


def _compute_number_of_retries(events: list[BehaviorEvent]) -> int:
    """Total number of CODE_RUN events (each run is a retry)."""
    return sum(1 for evt in events if evt.event_type == "CODE_RUN")


def _compute_time_before_giving_up(events: list[BehaviorEvent]) -> float:
    """Time from the last CODE_RUN to SESSION_END or the last event (if abandoned)."""
    last_run = None
    session_end = None
    last_event = events[-1] if events else None

    for evt in events:
        if evt.event_type == "CODE_RUN":
            last_run = evt
        if evt.event_type == "SESSION_END":
            session_end = evt

    if last_run is None:
        return 0.0

    reference = session_end or last_event
    if reference is None or reference == last_run:
        return 0.0

    delta = (reference.timestamp - last_run.timestamp).total_seconds()
    return max(0.0, delta)
