from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class TestCase(BaseModel):
    input: str
    expected_output: str
    is_hidden: bool = False


class ProblemResponse(BaseModel):
    id: int
    title: str
    difficulty: str
    category: str
    description: str
    starter_code: str
    test_cases: list[dict[str, Any]]
    time_limit: int
    memory_limit: int
    created_at: datetime

    model_config = {"from_attributes": True}


class ProblemBrief(BaseModel):
    id: int
    title: str
    difficulty: str
    category: str

    model_config = {"from_attributes": True}


class ProblemCreate(BaseModel):
    title: str = Field(max_length=255)
    difficulty: str = Field(pattern=r"^(easy|medium|hard)$")
    category: str = Field(max_length=100)
    description: str
    starter_code: str
    test_cases: list[TestCase]
    solution: str
    time_limit: int = Field(default=5, ge=1, le=60)
    memory_limit: int = Field(default=256, ge=1, le=1024)
