from datetime import datetime

from pydantic import BaseModel, Field


class InterventionCreate(BaseModel):
    session_id: int = Field(gt=0)
    current_state: str | None = None


class InterventionResponse(BaseModel):
    id: int
    session_id: int
    strategy: str
    confidence: float
    reason: str
    content: str
    created_at: datetime

    model_config = {"from_attributes": True}


class InterventionOutcomeCreate(BaseModel):
    intervention_id: int = Field(gt=0)
    session_id: int = Field(gt=0)
    user_solved: bool = False
    time_after_intervention: float = 0.0
    errors_after_intervention: int = 0
    another_hint_requested: bool = False
    strategy_changed: bool = False


class InterventionOutcomeResponse(BaseModel):
    id: int
    intervention_id: int
    reward: float
    evaluated_at: datetime

    model_config = {"from_attributes": True}


class InterventionExplanation(BaseModel):
    strategy: str
    reason: str
    confidence: float
    explanation: str
    content: str