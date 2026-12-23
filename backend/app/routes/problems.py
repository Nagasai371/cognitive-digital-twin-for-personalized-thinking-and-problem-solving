from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.problem import Problem
from app.models.user import User
from app.schemas.problem import ProblemResponse, ProblemBrief, ProblemCreate, TestCase
from app.services.auth_service import get_current_user

router = APIRouter(prefix="/problems", tags=["Problems"])


@router.get("", response_model=list[ProblemBrief])
def list_problems(
    difficulty: str | None = Query(None, description="Filter by difficulty: easy, medium, hard"),
    category: str | None = Query(None, description="Filter by category"),
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    """List all problems in brief format with optional filters."""
    query = db.query(Problem)

    if difficulty:
        query = query.filter(Problem.difficulty == difficulty.lower())
    if category:
        query = query.filter(Problem.category.ilike(f"%{category}%"))

    problems = query.order_by(Problem.id.asc()).all()
    return problems


@router.get("/{problem_id}", response_model=ProblemResponse)
def get_problem(
    problem_id: int,
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    """Get full problem details. Hidden test cases return input only."""
    problem = db.query(Problem).filter(Problem.id == problem_id).first()
    if not problem:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Problem with id {problem_id} not found",
        )

    # Filter hidden test cases: remove expected_output for hidden ones
    filtered_test_cases = []
    for tc in problem.test_cases:
        if tc.get("is_hidden", False):
            filtered_test_cases.append({
                "input": tc["input"],
                "expected_output": "",
                "is_hidden": True,
            })
        else:
            filtered_test_cases.append(tc)

    # Create a response dict with filtered test cases
    response_data = ProblemResponse(
        id=problem.id,
        title=problem.title,
        difficulty=problem.difficulty,
        category=problem.category,
        description=problem.description,
        starter_code=problem.starter_code,
        test_cases=filtered_test_cases,
        time_limit=problem.time_limit,
        memory_limit=problem.memory_limit,
        created_at=problem.created_at,
    )
    return response_data


@router.get("/{problem_id}/starter-code")
def get_starter_code(
    problem_id: int,
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    """Get only the starter code for a problem."""
    problem = db.query(Problem).filter(Problem.id == problem_id).first()
    if not problem:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Problem with id {problem_id} not found",
        )
    return {"problem_id": problem.id, "starter_code": problem.starter_code}


@router.post("", response_model=ProblemResponse, status_code=status.HTTP_201_CREATED)
def create_problem(
    problem_data: ProblemCreate,
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    """Create a new problem (admin endpoint for seeding)."""
    test_cases_list = [tc.model_dump() for tc in problem_data.test_cases]

    problem = Problem(
        title=problem_data.title,
        difficulty=problem_data.difficulty,
        category=problem_data.category,
        description=problem_data.description,
        starter_code=problem_data.starter_code,
        test_cases=test_cases_list,
        solution=problem_data.solution,
        time_limit=problem_data.time_limit,
        memory_limit=problem_data.memory_limit,
    )
    db.add(problem)
    db.commit()
    db.refresh(problem)

    return problem
