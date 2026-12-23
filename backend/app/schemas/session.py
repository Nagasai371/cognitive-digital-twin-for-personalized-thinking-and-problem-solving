from datetime import datetime

from pydantic import BaseModel, Field


class SessionCreate(BaseModel):
    problem_id: int = Field(gt=0)


class SessionResponse(BaseModel):
    id: int
    user_id: int
    problem_id: int
    started_at: datetime
    ended_at: datetime | None
    status: str
    final_submission: str | None
    passed_all_tests: bool
    total_time_seconds: int

    model_config = {"from_attributes": True}


class SessionBrief(BaseModel):
    id: int
    problem_id: int
    problem_title: str
    status: str
    started_at: datetime
    passed_all_tests: bool

    model_config = {"from_attributes": True}
