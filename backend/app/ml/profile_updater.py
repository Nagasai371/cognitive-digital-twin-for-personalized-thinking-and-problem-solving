def ewma_update(old_value: float, new_value: float, alpha: float = 0.3) -> float:
    """Exponentially Weighted Moving Average.

    new = (1 - alpha) * old + alpha * new

    Args:
        old_value: The previous value.
        new_value: The new observation.
        alpha: Smoothing factor (0 < alpha < 1). Higher alpha gives more weight to new values.

    Returns:
        The smoothed value.
    """
    if not (0.0 < alpha < 1.0):
        raise ValueError(f"alpha must be between 0 and 1 (exclusive), got {alpha}")
    return (1 - alpha) * old_value + alpha * new_value


def detect_drift(
    history_scores: list[float],
    window: int = 3,
) -> dict:
    """Detect cognitive drift by comparing recent window average to previous window average.

    Args:
        history_scores: List of historical score values (chronological order, oldest first).
        window: Number of recent entries to compare against the previous window.

    Returns:
        Dict with keys:
            - drift_detected (bool): Whether significant drift was detected.
            - direction (str): 'improving', 'declining', or 'stable'.
            - magnitude (float): Absolute difference between window averages.
            - details (str): Human-readable description.
    """
    if len(history_scores) < window * 2:
        return {
            "drift_detected": False,
            "direction": "stable",
            "magnitude": 0.0,
            "details": f"Not enough data points ({len(history_scores)}) to detect drift. Need at least {window * 2}.",
        }

    recent_window = history_scores[-window:]
    previous_window = history_scores[-(window * 2):-window]

    recent_avg = sum(recent_window) / len(recent_window)
    previous_avg = sum(previous_window) / len(previous_window)

    magnitude = abs(recent_avg - previous_avg)

    # Threshold for significant drift: 5 points
    DRIFT_THRESHOLD = 5.0

    if magnitude < DRIFT_THRESHOLD:
        return {
            "drift_detected": False,
            "direction": "stable",
            "magnitude": round(magnitude, 2),
            "details": f"Score is stable: recent average {recent_avg:.1f} vs previous {previous_avg:.1f} (diff: {magnitude:.1f}).",
        }

    if recent_avg > previous_avg:
        direction = "improving"
        details = (
            f"Score is improving: recent average {recent_avg:.1f} vs "
            f"previous {previous_avg:.1f} (+{magnitude:.1f} points)."
        )
    else:
        direction = "declining"
        details = (
            f"Score is declining: recent average {recent_avg:.1f} vs "
            f"previous {previous_avg:.1f} (-{magnitude:.1f} points)."
        )

    return {
        "drift_detected": True,
        "direction": direction,
        "magnitude": round(magnitude, 2),
        "details": details,
    }


def calculate_improvement_percentage(old_val: float, new_val: float) -> float:
    """Calculate the percentage change from old value to new value.

    Args:
        old_val: The original value.
        new_val: The new value.

    Returns:
        Percentage change as a float. Returns 0.0 if old_val is 0.
    """
    if old_val == 0:
        return 0.0
    return ((new_val - old_val) / abs(old_val)) * 100.0
