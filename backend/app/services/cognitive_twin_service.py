from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.behavior_event import BehaviorEvent
from app.models.cognitive_profile import CognitiveProfile, CognitiveProfileHistory
from app.models.session import Session as SessionModel
from app.schemas.cognitive import CognitiveDriftReport
from app.services.analyzer_service import analyze_session
from app.services.behavior_service import count_events_by_type


# EWMA smoothing factor: 0.7 weight on old score, 0.3 weight on new observation
EWMA_ALPHA = 0.3


def get_or_create_profile(db: Session, user_id: int) -> CognitiveProfile:
    """Get the cognitive profile for a user, creating one with defaults if none exists."""
    profile = db.query(CognitiveProfile).filter(CognitiveProfile.user_id == user_id).first()
    if profile is None:
        profile = CognitiveProfile(
            user_id=user_id,
            planning_score=50.0,
            debugging_score=50.0,
            persistence_score=50.0,
            exploration_score=50.0,
            verification_score=50.0,
            hint_dependency=50.0,
            strategy_switching=50.0,
            optimization_awareness=50.0,
            sessions_completed=0,
            total_hints_requested=0,
            total_problems_attempted=0,
            total_problems_solved=0,
            updated_at=datetime.utcnow(),
        )
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return profile


def update_profile_from_session(db: Session, user_id: int, session_id: int) -> CognitiveProfile:
    """Analyze a completed session and update the user's cognitive profile using EWMA.

    Steps:
      1. Get behavior features from the analyzer
      2. Compute dimension scores from features
      3. Apply EWMA smoothing
      4. Update aggregate stats
      5. Save
    """
    profile = get_or_create_profile(db, user_id)
    features = analyze_session(db, session_id)

    # Compute raw dimension scores from features (0-100)
    planning_raw = _compute_planning_score(features)
    debugging_raw = _compute_debugging_score(features)
    persistence_raw = _compute_persistence_score(features, db, session_id)
    exploration_raw = _compute_exploration_score(features)
    verification_raw = _compute_verification_score(features, db, session_id)
    hint_dep_raw = _compute_hint_dependency_score(features)
    strategy_raw = _compute_strategy_switching_score(features)
    opt_raw = _compute_optimization_awareness_score(features)

    # Apply EWMA
    profile.planning_score = _ewma(profile.planning_score, planning_raw)
    profile.debugging_score = _ewma(profile.debugging_score, debugging_raw)
    profile.persistence_score = _ewma(profile.persistence_score, persistence_raw)
    profile.exploration_score = _ewma(profile.exploration_score, exploration_raw)
    profile.verification_score = _ewma(profile.verification_score, verification_raw)
    profile.hint_dependency = _ewma(profile.hint_dependency, hint_dep_raw)
    profile.strategy_switching = _ewma(profile.strategy_switching, strategy_raw)
    profile.optimization_awareness = _ewma(profile.optimization_awareness, opt_raw)

    # Clamp all scores to [0, 100]
    score_fields = [
        "planning_score", "debugging_score", "persistence_score",
        "exploration_score", "verification_score", "hint_dependency",
        "strategy_switching", "optimization_awareness",
    ]
    for field in score_fields:
        val = getattr(profile, field)
        setattr(profile, field, max(0.0, min(100.0, val)))

    # Update aggregate statistics
    session_obj = db.query(SessionModel).filter(SessionModel.id == session_id).first()
    if session_obj:
        if session_obj.status == "completed":
            profile.sessions_completed += 1
        if session_obj.passed_all_tests:
            profile.total_problems_solved += 1

    profile.total_problems_attempted += 1
    profile.total_hints_requested += int(count_events_by_type(db, session_id, "HINT_REQUEST"))
    profile.updated_at = datetime.utcnow()

    db.commit()
    db.refresh(profile)
    return profile


def snapshot_profile(db: Session, user_id: int) -> CognitiveProfileHistory:
    """Create a snapshot of the current cognitive profile for drift tracking."""
    profile = get_or_create_profile(db, user_id)

    history = CognitiveProfileHistory(
        user_id=user_id,
        profile_id=profile.id,
        planning_score=profile.planning_score,
        debugging_score=profile.debugging_score,
        persistence_score=profile.persistence_score,
        exploration_score=profile.exploration_score,
        verification_score=profile.verification_score,
        hint_dependency=profile.hint_dependency,
        strategy_switching=profile.strategy_switching,
        optimization_awareness=profile.optimization_awareness,
        recorded_at=datetime.utcnow(),
    )
    db.add(history)
    db.commit()
    db.refresh(history)
    return history


def get_cognitive_drift(db: Session, user_id: int) -> list[CognitiveDriftReport]:
    """Query profile history grouped by week, return weekly snapshots."""
    history_entries = (
        db.query(CognitiveProfileHistory)
        .filter(CognitiveProfileHistory.user_id == user_id)
        .order_by(CognitiveProfileHistory.recorded_at.asc())
        .all()
    )

    if not history_entries:
        return []

    # Group by ISO week
    from collections import defaultdict

    weekly_data: dict[str, list[CognitiveProfileHistory]] = defaultdict(list)
    for entry in history_entries:
        week_key = entry.recorded_at.strftime("%Y-W%W")
        weekly_data[week_key].append(entry)

    drift_reports: list[CognitiveDriftReport] = []
    for week_label, entries in weekly_data.items():
        # Use the latest entry in the week
        latest = entries[-1]
        report = CognitiveDriftReport(
            week_label=week_label,
            scores={
                "planning_score": latest.planning_score,
                "debugging_score": latest.debugging_score,
                "persistence_score": latest.persistence_score,
                "exploration_score": latest.exploration_score,
                "verification_score": latest.verification_score,
                "hint_dependency": latest.hint_dependency,
                "strategy_switching": latest.strategy_switching,
                "optimization_awareness": latest.optimization_awareness,
            },
        )
        drift_reports.append(report)

    return drift_reports


def get_current_state(db: Session, session_id: int) -> str:
    """Analyze recent events in the current session to determine the user's state.

    Possible states: 'focused', 'struggling', 'exploring', 'about_to_give_up',
    'debugging_loop', 'rapid_progress'.
    """
    events = (
        db.query(BehaviorEvent)
        .filter(BehaviorEvent.session_id == session_id)
        .order_by(BehaviorEvent.timestamp.desc())
        .limit(20)
        .all()
    )

    if not events:
        return "focused"

    # Reverse to chronological order
    events = list(reversed(events))
    recent = events[-10:] if len(events) > 10 else events
    now = events[-1].timestamp

    # Check for about_to_give_up: long idle time (> 120 seconds) with no activity
    if len(recent) >= 2:
        last_gap = (recent[-1].timestamp - recent[-2].timestamp).total_seconds()
        if last_gap > 120:
            return "about_to_give_up"

    # Count recent error types
    error_types = {"COMPILATION_ERROR", "TEST_FAILURE"}
    recent_errors = sum(1 for e in recent if e.event_type in error_types)
    error_ratio = recent_errors / len(recent) if recent else 0

    # Count CODE_RUN events
    recent_runs = sum(1 for e in recent if e.event_type == "CODE_RUN")

    # Check for debugging_loop: many errors interleaved with code runs
    if error_ratio > 0.6 and recent_runs >= 3:
        return "debugging_loop"

    # Check for struggling: high error ratio
    if error_ratio > 0.5:
        return "struggling"

    # Check for rapid_progress: multiple TEST_SUCCESS in recent events
    recent_successes = sum(1 for e in recent if e.event_type == "TEST_SUCCESS")
    if recent_successes >= 2 and error_ratio < 0.2:
        return "rapid_progress"

    # Check for exploring: multiple STRATEGY_CHANGE events
    recent_switches = sum(1 for e in recent if e.event_type == "STRATEGY_CHANGE")
    if recent_switches >= 1 and recent_errors < 2:
        return "exploring"

    # Default state
    return "focused"


# ---------------------------------------------------------------------------
# Internal scoring functions
# ---------------------------------------------------------------------------

def _ewma(old_value: float, new_value: float, alpha: float = EWMA_ALPHA) -> float:
    """Exponentially Weighted Moving Average: new = (1 - alpha) * old + alpha * new."""
    return (1 - alpha) * old_value + alpha * new_value


def _compute_planning_score(features: dict[str, Any]) -> float:
    """Higher time_to_first_attempt (> 30s) suggests planning. Lower strategy_switching is good."""
    score = 50.0
    ttf = features.get("time_to_first_attempt", 0.0)
    ssf = features.get("strategy_switch_frequency", 0.0)

    # Time to first attempt: more time = more planning (up to a point)
    if ttf > 60:
        score += 20
    elif ttf > 30:
        score += 15
    elif ttf > 15:
        score += 5
    elif ttf < 5:
        score -= 15  # Jumping straight in without thinking
    else:
        score -= 5

    # Strategy switching: too much switching = poor planning
    if ssf > 1.0:
        score -= 15
    elif ssf > 0.5:
        score -= 5

    return max(0.0, min(100.0, score))


def _compute_debugging_score(features: dict[str, Any]) -> float:
    """Based on debugging_frequency, error_rate (inversely), retry_rate."""
    score = 50.0
    debug_freq = features.get("debugging_frequency", 0.0)
    error_rate = features.get("error_rate", 0.0)
    retry_rate = features.get("retry_rate", 0.0)
    same_err = features.get("same_error_frequency", 0.0)

    # Debugging frequency: moderate is good
    if 0.5 <= debug_freq <= 2.0:
        score += 15
    elif debug_freq > 2.0:
        score += 5  # High debug freq means they try but maybe not effectively

    # Error rate: lower is better
    if error_rate < 0.2:
        score += 15
    elif error_rate < 0.4:
        score += 5
    elif error_rate > 0.7:
        score -= 15
    else:
        score -= 5

    # Retry rate: higher retry after failure = good debugging
    if retry_rate > 0.5:
        score += 10
    elif retry_rate > 0.2:
        score += 5

    # Same error frequency: making same error repeatedly = bad debugging
    if same_err > 0.5:
        score -= 20
    elif same_err > 0.3:
        score -= 10

    return max(0.0, min(100.0, score))


def _compute_persistence_score(features: dict[str, Any], db: Session, session_id: int) -> float:
    """Based on number_of_retries, time_before_giving_up (higher = more persistent)."""
    score = 50.0
    retries = features.get("number_of_retries", 0)
    time_give_up = features.get("time_before_giving_up", 0.0)
    idle = features.get("idle_duration", 0.0)

    # Number of retries: more retries = more persistent (up to a point)
    if retries >= 10:
        score += 20
    elif retries >= 5:
        score += 15
    elif retries >= 3:
        score += 10
    elif retries >= 1:
        score += 5

    # Time before giving up: if they never gave up, that's great
    session_obj = db.query(SessionModel).filter(SessionModel.id == session_id).first()
    if session_obj and session_obj.status == "completed":
        score += 15  # Completed the session
    elif time_give_up > 0:
        # Gave up after some time - less persistent
        if time_give_up < 30:
            score -= 20
        elif time_give_up < 60:
            score -= 10
        elif time_give_up < 120:
            score -= 5

    # Idle duration: too much idle = less persistent
    if idle > 300:
        score -= 10
    elif idle > 120:
        score -= 5

    return max(0.0, min(100.0, score))


def _compute_exploration_score(features: dict[str, Any]) -> float:
    """Based on strategy_switch_frequency, brute_force_attempt (lower is better), optimization_attempt."""
    score = 50.0
    ssf = features.get("strategy_switch_frequency", 0.0)
    brute = features.get("brute_force_attempt", 0.0)
    opt = features.get("optimization_attempt", 0.0)

    # Strategy switching: some switching = exploration, too much = confusion
    if 0.1 <= ssf <= 0.5:
        score += 15
    elif ssf > 0.5:
        score += 5
    elif ssf == 0:
        score -= 10  # No switching at all

    # Brute force: using brute force = less exploration of optimal solutions
    if brute > 0:
        score -= 15

    # Optimization attempt: using optimized structures = good exploration
    if opt > 0:
        score += 15

    return max(0.0, min(100.0, score))


def _compute_verification_score(features: dict[str, Any], db: Session, session_id: int) -> float:
    """Based on TEST_SUCCESS events, testing after hints."""
    score = 50.0
    hint_to_solution = features.get("hint_to_solution_ratio", 0.0)
    time_after_hint = features.get("time_after_hint", 0.0)

    # Count test successes
    test_successes = count_events_by_type(db, session_id, "TEST_SUCCESS")
    code_runs = count_events_by_type(db, session_id, "CODE_RUN")

    if code_runs > 0:
        success_rate = test_successes / code_runs
        if success_rate > 0.7:
            score += 20
        elif success_rate > 0.4:
            score += 10
        elif success_rate < 0.1:
            score -= 10

    # Testing after hints: if they test quickly after a hint, they verify
    if time_after_hint > 0 and time_after_hint < 60:
        score += 10
    elif time_after_hint > 0 and time_after_hint < 120:
        score += 5

    # Low hint-to-solution ratio = more independent verification
    if hint_to_solution < 0.1:
        score += 10
    elif hint_to_solution > 0.5:
        score -= 10

    return max(0.0, min(100.0, score))


def _compute_hint_dependency_score(features: dict[str, Any]) -> float:
    """Based on hint_frequency and hint_to_solution_ratio.

    NOTE: High hint_dependency score = BAD (more dependent on hints).
    """
    score = 50.0
    hint_freq = features.get("hint_frequency", 0.0)
    hint_ratio = features.get("hint_to_solution_ratio", 0.0)

    # Hint frequency: more hints per 10 min = higher dependency
    if hint_freq > 3.0:
        score += 25
    elif hint_freq > 2.0:
        score += 15
    elif hint_freq > 1.0:
        score += 5
    elif hint_freq == 0:
        score -= 20  # No hints = not dependent

    # Hint to solution ratio: higher ratio = more dependent
    if hint_ratio > 0.5:
        score += 20
    elif hint_ratio > 0.3:
        score += 10
    elif hint_ratio < 0.1 and hint_freq > 0:
        score -= 5  # Used few hints
    elif hint_freq == 0:
        score -= 15

    return max(0.0, min(100.0, score))


def _compute_strategy_switching_score(features: dict[str, Any]) -> float:
    """Based on strategy_switch_frequency."""
    score = 50.0
    ssf = features.get("strategy_switch_frequency", 0.0)

    if ssf > 1.0:
        score += 20
    elif ssf > 0.5:
        score += 10
    elif ssf > 0.2:
        score += 5
    elif ssf == 0:
        score -= 10

    return max(0.0, min(100.0, score))


def _compute_optimization_awareness_score(features: dict[str, Any]) -> float:
    """Based on optimization_attempt and time reduction between attempts."""
    score = 50.0
    opt = features.get("optimization_attempt", 0.0)
    brute = features.get("brute_force_attempt", 0.0)
    avg_attempt = features.get("average_attempt_time", 0.0)

    if opt > 0:
        score += 20
    if brute > 0:
        score -= 10  # Using brute force = less optimization awareness

    # Faster average attempt time could indicate optimization awareness
    if avg_attempt > 0 and avg_attempt < 30:
        score += 10
    elif avg_attempt > 0 and avg_attempt < 60:
        score += 5

    return max(0.0, min(100.0, score))
