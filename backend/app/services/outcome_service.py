from datetime import datetime
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.intervention import Intervention, InterventionOutcome
from app.models.session import Session as SessionModel


def calculate_reward(
    user_solved: bool,
    errors_before: int,
    errors_after: int,
    another_hint: bool,
    time_after: float,
    strategy: str,
) -> float:
    """Calculate a reward score for an intervention based on outcomes.

    Scoring:
      +1.0 if user solved the problem
      +0.3 bonus if solved quickly (time_after < 120s)
      +0.2 if errors decreased after the hint
      +0.2 if user did not need another hint
      +0.5 independence bonus if NO_INTERVENTION and solved
      -0.3 if another hint was requested quickly (hint not useful)
    Clamped to [-1.0, 1.0].
    """
    base = 0.0

    if user_solved:
        base += 1.0

        if time_after < 120:
            base += 0.3  # Solved quickly after intervention

        if errors_after < errors_before:
            base += 0.2  # Error count improving

        if not another_hint:
            base += 0.2  # Didn't need more help

    if strategy == "NO_INTERVENTION" and user_solved:
        base += 0.5  # Independence bonus

    if another_hint and time_after < 30:
        base -= 0.3  # Hint was not useful, user asked again quickly

    return max(-1.0, min(1.0, base))


def record_outcome(
    db: Session,
    intervention_id: int,
    session_id: int,
    outcome_data: dict[str, Any],
) -> InterventionOutcome:
    """Record the outcome of an intervention."""
    intervention = db.query(Intervention).filter(Intervention.id == intervention_id).first()
    if intervention is None:
        raise ValueError(f"Intervention {intervention_id} not found")

    user_solved = outcome_data.get("user_solved", False)
    time_after = outcome_data.get("time_after_intervention", 0.0)
    errors_after = outcome_data.get("errors_after_intervention", 0)
    another_hint = outcome_data.get("another_hint_requested", False)
    strategy_changed = outcome_data.get("strategy_changed", False)

    # Count errors before the intervention
    errors_before = _count_errors_before_intervention(db, intervention_id, session_id)

    reward = calculate_reward(
        user_solved=user_solved,
        errors_before=errors_before,
        errors_after=errors_after,
        another_hint=another_hint,
        time_after=time_after,
        strategy=intervention.strategy,
    )

    outcome = InterventionOutcome(
        intervention_id=intervention_id,
        session_id=session_id,
        user_solved=user_solved,
        time_after_intervention=time_after,
        errors_after_intervention=errors_after,
        another_hint_requested=another_hint,
        strategy_changed=strategy_changed,
        reward=reward,
        evaluated_at=datetime.utcnow(),
    )
    db.add(outcome)
    db.commit()
    db.refresh(outcome)

    return outcome


def _count_errors_before_intervention(
    db: Session, intervention_id: int, session_id: int
) -> int:
    """Count error events in a session before the intervention was created."""
    intervention = db.query(Intervention).filter(Intervention.id == intervention_id).first()
    if intervention is None:
        return 0

    from app.models.behavior_event import BehaviorEvent

    return (
        db.query(BehaviorEvent)
        .filter(
            BehaviorEvent.session_id == session_id,
            BehaviorEvent.event_type.in_(["COMPILATION_ERROR", "TEST_FAILURE"]),
            BehaviorEvent.timestamp < intervention.created_at,
        )
        .count()
    )


def get_session_outcomes(db: Session, session_id: int) -> list[InterventionOutcome]:
    """Get all intervention outcomes for a session."""
    return (
        db.query(InterventionOutcome)
        .filter(InterventionOutcome.session_id == session_id)
        .order_by(InterventionOutcome.evaluated_at.asc())
        .all()
    )


def get_strategy_effectiveness(db: Session, user_id: int) -> dict[str, Any]:
    """Get effectiveness metrics for each strategy used by a user.

    Returns dict with strategy names as keys, each containing:
      - avg_reward: float
      - count: int
      - total_reward: float
    """
    results = (
        db.query(
            Intervention.strategy,
            func.count(InterventionOutcome.id).label("count"),
            func.avg(InterventionOutcome.reward).label("avg_reward"),
            func.sum(InterventionOutcome.reward).label("total_reward"),
        )
        .join(InterventionOutcome, Intervention.id == InterventionOutcome.intervention_id)
        .filter(Intervention.user_id == user_id)
        .group_by(Intervention.strategy)
        .all()
    )

    effectiveness: dict[str, Any] = {}
    for row in results:
        effectiveness[row.strategy] = {
            "avg_reward": round(float(row.avg_reward), 3) if row.avg_reward else 0.0,
            "count": row.count,
            "total_reward": round(float(row.total_reward), 3) if row.total_reward else 0.0,
        }

    return effectiveness
