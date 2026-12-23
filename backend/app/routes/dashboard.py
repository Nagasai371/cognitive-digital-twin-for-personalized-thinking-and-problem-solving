from datetime import datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, case
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.models.session import Session as SessionModel
from app.models.problem import Problem
from app.models.intervention import Intervention, InterventionOutcome
from app.models.cognitive_profile import CognitiveProfile, CognitiveProfileHistory
from app.services.auth_service import get_current_user

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/overview")
def get_overview(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get overview statistics for the dashboard."""
    # Problems attempted
    total_attempted = (
        db.query(func.count(SessionModel.id))
        .filter(SessionModel.user_id == current_user.id)
        .scalar()
        or 0
    )

    # Problems solved
    total_solved = (
        db.query(func.count(SessionModel.id))
        .filter(
            SessionModel.user_id == current_user.id,
            SessionModel.passed_all_tests == True,
        )
        .scalar()
        or 0
    )

    # Accuracy
    accuracy = (total_solved / total_attempted * 100) if total_attempted > 0 else 0.0

    # Average time per session (completed ones)
    avg_time_result = (
        db.query(func.avg(SessionModel.total_time_seconds))
        .filter(
            SessionModel.user_id == current_user.id,
            SessionModel.status == "completed",
        )
        .scalar()
    )
    avg_time = int(avg_time_result) if avg_time_result else 0

    # Total hints
    profile = (
        db.query(CognitiveProfile)
        .filter(CognitiveProfile.user_id == current_user.id)
        .first()
    )
    total_hints = profile.total_hints_requested if profile else 0

    # Current streak: consecutive completed sessions from most recent
    sessions_ordered = (
        db.query(SessionModel)
        .filter(SessionModel.user_id == current_user.id)
        .order_by(SessionModel.ended_at.desc().nullslast(), SessionModel.started_at.desc())
        .all()
    )

    streak = 0
    for s in sessions_ordered:
        if s.status == "completed":
            streak += 1
        else:
            break

    return {
        "problems_attempted": total_attempted,
        "problems_solved": total_solved,
        "accuracy": round(accuracy, 1),
        "average_time_seconds": avg_time,
        "total_hints_requested": total_hints,
        "current_streak": streak,
    }


@router.get("/recent-sessions")
def get_recent_sessions(
    limit: int = 10,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get the most recent sessions with brief info."""
    sessions = (
        db.query(SessionModel)
        .filter(SessionModel.user_id == current_user.id)
        .order_by(SessionModel.started_at.desc())
        .limit(limit)
        .all()
    )

    result = []
    for s in sessions:
        problem = db.query(Problem).filter(Problem.id == s.problem_id).first()
        result.append({
            "id": s.id,
            "problem_id": s.problem_id,
            "problem_title": problem.title if problem else "Unknown",
            "difficulty": problem.difficulty if problem else "unknown",
            "status": s.status,
            "started_at": s.started_at.isoformat() if s.started_at else None,
            "ended_at": s.ended_at.isoformat() if s.ended_at else None,
            "passed_all_tests": s.passed_all_tests,
            "total_time_seconds": s.total_time_seconds,
        })

    return result


@router.get("/cognitive-trends")
def get_cognitive_trends(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get weekly cognitive score trends for charts."""
    history = (
        db.query(CognitiveProfileHistory)
        .filter(CognitiveProfileHistory.user_id == current_user.id)
        .order_by(CognitiveProfileHistory.recorded_at.asc())
        .all()
    )

    if not history:
        return {"trends": []}

    # Group by week
    from collections import defaultdict

    weekly: dict[str, list] = defaultdict(list)
    for entry in history:
        week_key = entry.recorded_at.strftime("%Y-W%W")
        weekly[week_key].append(entry)

    trends = []
    for week_label, entries in weekly.items():
        latest = entries[-1]
        trends.append({
            "week": week_label,
            "date": latest.recorded_at.isoformat() if latest.recorded_at else None,
            "scores": {
                "planning_score": latest.planning_score,
                "debugging_score": latest.debugging_score,
                "persistence_score": latest.persistence_score,
                "exploration_score": latest.exploration_score,
                "verification_score": latest.verification_score,
                "hint_dependency": latest.hint_dependency,
                "strategy_switching": latest.strategy_switching,
                "optimization_awareness": latest.optimization_awareness,
            },
        })

    return {"trends": trends}


@router.get("/intervention-history")
def get_intervention_history(
    limit: int = 20,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get recent interventions with their outcomes."""
    interventions = (
        db.query(Intervention)
        .filter(Intervention.user_id == current_user.id)
        .order_by(Intervention.created_at.desc())
        .limit(limit)
        .all()
    )

    result = []
    for inv in interventions:
        # Get the latest outcome for this intervention
        outcome = (
            db.query(InterventionOutcome)
            .filter(InterventionOutcome.intervention_id == inv.id)
            .order_by(InterventionOutcome.evaluated_at.desc())
            .first()
        )

        result.append({
            "id": inv.id,
            "session_id": inv.session_id,
            "strategy": inv.strategy,
            "confidence": inv.confidence,
            "reason": inv.reason,
            "content": inv.content,
            "created_at": inv.created_at.isoformat() if inv.created_at else None,
            "outcome": {
                "reward": outcome.reward,
                "user_solved": outcome.user_solved,
                "evaluated_at": outcome.evaluated_at.isoformat() if outcome else None,
            } if outcome else None,
        })

    return {"interventions": result}


@router.get("/performance")
def get_performance_over_time(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get performance metrics over time."""
    # Get completed sessions ordered by time
    sessions = (
        db.query(SessionModel)
        .filter(
            SessionModel.user_id == current_user.id,
            SessionModel.status.in_(["completed", "abandoned"]),
        )
        .order_by(SessionModel.ended_at.asc())
        .all()
    )

    if not sessions:
        return {"performance": []}

    # Compute rolling performance metrics
    performance_data = []
    for i, s in enumerate(sessions):
        problem = db.query(Problem).filter(Problem.id == s.problem_id).first()

        # Count hints for this session
        from app.models.behavior_event import BehaviorEvent
        hint_count = (
            db.query(func.count(BehaviorEvent.id))
            .filter(
                BehaviorEvent.session_id == s.id,
                BehaviorEvent.event_type == "HINT_REQUEST",
            )
            .scalar()
            or 0
        )

        performance_data.append({
            "session_id": s.id,
            "problem_title": problem.title if problem else "Unknown",
            "difficulty": problem.difficulty if problem else "unknown",
            "solved": s.passed_all_tests,
            "status": s.status,
            "time_seconds": s.total_time_seconds,
            "hints_used": hint_count,
            "session_number": i + 1,
        })

    # Compute cumulative accuracy
    solved_count = 0
    for p in performance_data:
        if p["solved"]:
            solved_count += 1
        p["cumulative_accuracy"] = round(
            (solved_count / p["session_number"]) * 100, 1
        )

    return {"performance": performance_data}
