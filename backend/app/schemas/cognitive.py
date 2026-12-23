from datetime import datetime

from pydantic import BaseModel


class CognitiveProfileResponse(BaseModel):
    user_id: int
    planning_score: float
    debugging_score: float
    persistence_score: float
    exploration_score: float
    verification_score: float
    hint_dependency: float
    strategy_switching: float
    optimization_awareness: float
    sessions_completed: int
    total_hints_requested: int
    total_problems_attempted: int
    total_problems_solved: int
    updated_at: datetime

    model_config = {"from_attributes": True}


class CognitiveProfileUpdate(BaseModel):
    planning_score: float | None = None
    debugging_score: float | None = None
    persistence_score: float | None = None
    exploration_score: float | None = None
    verification_score: float | None = None
    hint_dependency: float | None = None
    strategy_switching: float | None = None
    optimization_awareness: float | None = None


class CognitiveDriftReport(BaseModel):
    week_label: str
    scores: dict[str, float] = {
        "planning_score": 0.0,
        "debugging_score": 0.0,
        "persistence_score": 0.0,
        "exploration_score": 0.0,
        "verification_score": 0.0,
        "hint_dependency": 0.0,
        "strategy_switching": 0.0,
        "optimization_awareness": 0.0,
    }


class CognitiveDriftAnalysis(BaseModel):
    drift_data: list[CognitiveDriftReport]
    improvements: dict[str, float] = {}


class CognitiveRecommendation(BaseModel):
    current_state: str
    recommended_strategy: str
    confidence: float
    reason: str
    profile_strength: str
