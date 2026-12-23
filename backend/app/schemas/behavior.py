from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class BehaviorEventCreate(BaseModel):
    session_id: int = Field(gt=0)
    event_type: str = Field(max_length=50)
    metadata_json: dict[str, Any] | None = None


class BehaviorEventResponse(BaseModel):
    id: int
    session_id: int
    event_type: str
    timestamp: datetime
    metadata_json: dict[str, Any] | None

    model_config = {"from_attributes": True}


class BehaviorFeatures(BaseModel):
    """Computed behavioral features from raw events."""

    # Time features
    time_to_first_attempt: float = 0.0
    average_attempt_time: float = 0.0
    time_between_attempts: float = 0.0
    idle_duration: float = 0.0

    # Error features
    error_rate: float = 0.0
    compilation_error_rate: float = 0.0
    same_error_frequency: float = 0.0
    retry_rate: float = 0.0

    # Help-seeking
    hint_frequency: float = 0.0
    time_after_hint: float = 0.0
    hint_to_solution_ratio: float = 0.0

    # Strategy
    strategy_switch_frequency: float = 0.0
    brute_force_attempt: float = 0.0
    optimization_attempt: float = 0.0
    debugging_frequency: float = 0.0

    # Persistence
    number_of_retries: int = 0
    time_before_giving_up: float = 0.0

    model_config = {"from_attributes": True}


class BatchEventCreate(BaseModel):
    events: list[BehaviorEventCreate]
