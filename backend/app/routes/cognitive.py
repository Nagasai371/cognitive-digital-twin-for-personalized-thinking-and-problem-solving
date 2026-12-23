from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.cognitive import (
    CognitiveProfileResponse,
    CognitiveDriftReport,
    CognitiveDriftAnalysis,
    CognitiveRecommendation,
)
from app.services.auth_service import get_current_user
from app.services.cognitive_twin_service import (
    get_or_create_profile,
    get_cognitive_drift,
    get_current_state,
)
from app.services.learning_style_service import derive_learning_style
from app.services.outcome_service import get_strategy_effectiveness
from app.services.strategy_service import predict_strategy

router = APIRouter(prefix="/cognitive", tags=["Cognitive Profile"])


@router.get("/profile", response_model=CognitiveProfileResponse)
def get_profile(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get the current user's cognitive profile with all 7 scores + stats."""
    profile = get_or_create_profile(db, current_user.id)
    return profile


@router.get("/profile/history", response_model=list[CognitiveDriftReport])
def get_profile_history(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get the user's cognitive profile history (snapshots over time)."""
    return get_cognitive_drift(db, current_user.id)


@router.get("/profile/drift", response_model=CognitiveDriftAnalysis)
def get_drift_analysis(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get cognitive drift analysis with improvement percentages between weeks."""
    drift_data = get_cognitive_drift(db, current_user.id)

    improvements: dict[str, float] = {}

    if len(drift_data) >= 2:
        latest = drift_data[-1].scores
        previous = drift_data[-2].scores

        for score_name in latest:
            old_val = previous.get(score_name, 50.0)
            new_val = latest.get(score_name, 50.0)
            if old_val != 0:
                pct = ((new_val - old_val) / old_val) * 100.0
            else:
                pct = 0.0
            improvements[score_name] = round(pct, 1)

    return CognitiveDriftAnalysis(drift_data=drift_data, improvements=improvements)


@router.get("/profile/recommendation", response_model=CognitiveRecommendation)
def get_recommendation(
    session_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get the current recommendation (what strategy would be used and why)."""
    from app.models.session import Session as SessionModel

    profile = get_or_create_profile(db, current_user.id)

    # Find the most recent active session if no session_id provided
    target_session_id = session_id
    if target_session_id is None:
        active_session = (
            db.query(SessionModel)
            .filter(
                SessionModel.user_id == current_user.id,
                SessionModel.status == "active",
            )
            .order_by(SessionModel.started_at.desc())
            .first()
        )
        if active_session:
            target_session_id = active_session.id

    if target_session_id is None:
        # No active session - return default recommendation
        return CognitiveRecommendation(
            current_state="no_active_session",
            recommended_strategy="CONCEPTUAL_HINT",
            confidence=0.3,
            reason="No active session. Start a problem-solving session to get personalized recommendations.",
            profile_strength="weak" if profile.sessions_completed < 3 else "moderate",
        )

    # Verify session belongs to user
    session = (
        db.query(SessionModel)
        .filter(SessionModel.id == target_session_id, SessionModel.user_id == current_user.id)
        .first()
    )
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )

    current_state = get_current_state(db, target_session_id)
    prediction = predict_strategy(db, current_user.id, target_session_id)

    profile_strength = "weak"
    if profile.sessions_completed >= 10:
        profile_strength = "strong"
    elif profile.sessions_completed >= 3:
        profile_strength = "moderate"

    return CognitiveRecommendation(
        current_state=current_state,
        recommended_strategy=prediction["strategy"],
        confidence=prediction["confidence"],
        reason=prediction["reason"],
        profile_strength=profile_strength,
    )


@router.get("/profile/strategy-effectiveness")
def get_strategy_effectiveness_route(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get the effectiveness of different intervention strategies used by this user."""
    return get_strategy_effectiveness(db, current_user.id)


@router.get("/profile/learning-style")
def get_learning_style_route(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get the derived learning style for the current user.

    The learning style is computed from the 8 cognitive dimensions:
    planning, debugging, persistence, exploration, verification,
    hint_dependency, strategy_switching, optimization_awareness.

    Possible values: analogy | math | experiment | balanced
    """
    profile = get_or_create_profile(db, current_user.id)
    style = derive_learning_style(profile)
    return {
        "name": style.name,
        "label": style.label,
        "description": style.description,
        "confidence": style.confidence,
        "dominant_dimensions": style.dominant_dimensions,
        "profile_scores": {
            "planning_score": profile.planning_score,
            "debugging_score": profile.debugging_score,
            "persistence_score": profile.persistence_score,
            "exploration_score": profile.exploration_score,
            "verification_score": profile.verification_score,
            "hint_dependency": profile.hint_dependency,
            "strategy_switching": profile.strategy_switching,
            "optimization_awareness": profile.optimization_awareness,
        },
    }
