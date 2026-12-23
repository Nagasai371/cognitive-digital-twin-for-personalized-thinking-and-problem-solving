import json
import os
import subprocess
import tempfile
import traceback
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.models.problem import Problem
from app.models.session import Session as SessionModel
from app.models.intervention import Intervention
from app.schemas.session import SessionCreate, SessionResponse, SessionBrief
from app.schemas.behavior import BehaviorEventCreate, BatchEventCreate, BehaviorEventResponse
from app.schemas.intervention import (
    InterventionResponse,
    InterventionOutcomeCreate,
    InterventionOutcomeResponse,
)
from app.services.auth_service import get_current_user
from app.services.behavior_service import (
    record_event,
    get_session_events,
    batch_record_events,
    count_events_by_type,
)
from app.services.intervention_service import (
    create_intervention,
    evaluate_intervention,
    get_intervention_explanation,
)
from app.services.cognitive_twin_service import (
    get_or_create_profile,
    update_profile_from_session,
    snapshot_profile,
)
from app.services.silent_observer_service import observe, ObservationResult
from app.services.learning_style_service import derive_learning_style
from app.services.micro_state_service import (
    LiveSignals,
    detect_micro_state,
    record_micro_state,
    get_session_state_history,
    get_session_state_distribution,
    clear_session_state,
)

router = APIRouter(prefix="/workspace", tags=["Workspace"])


class RunCodeRequest(BaseModel):
    code: str = Field(min_length=1)


class SubmitCodeRequest(BaseModel):
    code: str = Field(min_length=1)


class EvaluateRequest(BaseModel):
    outcome: InterventionOutcomeCreate


# ---------------------------------------------------------------------------
# Safe code execution
# ---------------------------------------------------------------------------

def _safe_run_code(code: str, test_input: str, timeout_seconds: int = 5) -> tuple[str, str, bool]:
    """Run Python code against a single test case.

    Returns (stdout, stderr, timed_out).
    """
    # Wrap the user code: prepend the function, then call it with the test input
    # Test input is passed as a JSON-encoded argument via stdin
    wrapper = f"""
import sys, json

{code}

if __name__ == "__main__":
    try:
        input_data = json.loads(sys.stdin.read())
        if isinstance(input_data, list):
            result = solution(*input_data)
        else:
            result = solution(input_data)
        print(json.dumps(result))
    except Exception as e:
        print(json.dumps({{"error": str(e)}}), file=sys.stderr)
        sys.exit(1)
"""

    try:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
            f.write(wrapper)
            tmp_path = f.name

        # Use "python" on Windows, "python3" on Unix. sys.platform check
        # avoids a FileNotFoundError if python3 isn't on PATH (common on Windows).
        import sys as _sys
        python_bin = "python" if _sys.platform == "win32" else "python3"

        proc = subprocess.run(
            [python_bin, tmp_path],
            input=json.dumps(json.loads(test_input)),
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
        )

        return proc.stdout.strip(), proc.stderr.strip(), False

    except subprocess.TimeoutExpired:
        return "", "Execution timed out", True
    except Exception as e:
        return "", str(e), False
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


def _run_code_against_tests(
    code: str,
    test_cases: list[dict[str, Any]],
    run_hidden: bool = False,
    timeout: int = 5,
) -> dict[str, Any]:
    """Run code against test cases and return results.

    If run_hidden is False, only visible (non-hidden) test cases are executed.
    """
    results = []
    all_passed = True
    compilation_error = None

    for tc in test_cases:
        if not run_hidden and tc.get("is_hidden", False):
            continue

        test_input = tc["input"]
        expected_output = tc["expected_output"]

        stdout, stderr, timed_out = _safe_run_code(code, test_input, timeout)

        if timed_out:
            results.append({
                "test_input": test_input,
                "expected": expected_output,
                "actual": "TIMEOUT",
                "passed": False,
                "error": "Execution timed out",
            })
            all_passed = False
            continue

        if stderr and not stdout:
            # Compilation / runtime error
            compilation_error = stderr
            results.append({
                "test_input": test_input,
                "expected": expected_output,
                "actual": "ERROR",
                "passed": False,
                "error": stderr[:500],
            })
            all_passed = False
            continue

        # Compare output
        actual = stdout.strip()
        expected = expected_output.strip()
        passed = actual == expected

        if not passed:
            all_passed = False

        results.append({
            "test_input": test_input,
            "expected": expected_output,
            "actual": actual,
            "passed": passed,
        })

    return {
        "results": results,
        "all_passed": all_passed,
        "compilation_error": compilation_error,
    }


# ---------------------------------------------------------------------------
# Session endpoints
# ---------------------------------------------------------------------------

@router.post("/sessions", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
def start_session(
    session_data: SessionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Start a new problem-solving session."""
    problem = db.query(Problem).filter(Problem.id == session_data.problem_id).first()
    if not problem:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Problem with id {session_data.problem_id} not found",
        )

    session = SessionModel(
        user_id=current_user.id,
        problem_id=problem.id,
        status="active",
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    # Auto-create SESSION_START event
    record_event(db, session.id, "SESSION_START", {"problem_id": problem.id})

    return session


@router.get("/sessions", response_model=list[SessionBrief])
def list_sessions(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List the current user's sessions in brief format."""
    sessions = (
        db.query(SessionModel)
        .filter(SessionModel.user_id == current_user.id)
        .order_by(SessionModel.started_at.desc())
        .all()
    )

    briefs = []
    for s in sessions:
        problem = db.query(Problem).filter(Problem.id == s.problem_id).first()
        briefs.append(
            SessionBrief(
                id=s.id,
                problem_id=s.problem_id,
                problem_title=problem.title if problem else "Unknown",
                status=s.status,
                started_at=s.started_at,
                passed_all_tests=s.passed_all_tests,
            )
        )
    return briefs


@router.get("/sessions/{session_id}", response_model=SessionResponse)
def get_session(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get full session details."""
    session = (
        db.query(SessionModel)
        .filter(SessionModel.id == session_id, SessionModel.user_id == current_user.id)
        .first()
    )
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )
    return session


# ---------------------------------------------------------------------------
# Event recording
# ---------------------------------------------------------------------------

@router.post("/sessions/{session_id}/events", response_model=list[BehaviorEventResponse])
def record_events(
    session_id: int,
    payload: BatchEventCreate | BehaviorEventCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Record behavior event(s) for a session. Accepts single event or batch."""
    # Verify session belongs to user
    session = (
        db.query(SessionModel)
        .filter(SessionModel.id == session_id, SessionModel.user_id == current_user.id)
        .first()
    )
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )

    if isinstance(payload, BatchEventCreate):
        # Ensure all events reference the correct session
        for evt in payload.events:
            evt.session_id = session_id
        events = batch_record_events(
            db, [e.model_dump() for e in payload.events]
        )
    else:
        payload.session_id = session_id
        event = record_event(
            db, payload.session_id, payload.event_type, payload.metadata_json
        )
        events = [event]

    return events


# ---------------------------------------------------------------------------
# Code editing heartbeat (silent observer)
# ---------------------------------------------------------------------------

class CodeEditHeartbeat(BaseModel):
    code: str = Field(default="")
    cursor_line: int = Field(default=0, ge=0)
    selected_text: str = Field(default="", max_length=2000)


@router.post("/sessions/{session_id}/heartbeat")
def record_heartbeat(
    session_id: int,
    payload: CodeEditHeartbeat,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Silent observer endpoint: record a CODE_EDIT heartbeat from the editor.

    The frontend fires this every ~10 seconds while the user is typing, and
    once when they stop typing for >5 seconds. This lets the silent observer
    distinguish "actively typing" from "frozen at the keyboard".

    The selected_text field is included so the AI hint engine can focus its
    next hint on whatever the user has highlighted (a powerful signal for
    "where the user is looking right now").
    """
    session = (
        db.query(SessionModel)
        .filter(SessionModel.id == session_id, SessionModel.user_id == current_user.id)
        .first()
    )
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )
    if session.status != "active":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Session is not active",
        )

    # We only keep the latest code snapshot to avoid bloating the DB.
    record_event(db, session_id, "CODE_EDIT", {
        "code_length": len(payload.code),
        "code": payload.code,
        "cursor_line": payload.cursor_line,
        "selected_text": payload.selected_text or None,
    })

    return {"ok": True}


@router.get("/sessions/{session_id}/observe")
def observe_session(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Silent observer: report whether the user is stuck and, if so, slide in
    an intervention card automatically (no manual hint request needed).

    Returns the observation result plus, if a new intervention was just created,
    the intervention itself. The frontend should:
      - poll this endpoint every 10-15 seconds while a session is active
      - if `intervention` is non-null AND we have not shown it yet, slide in
        the pop-up card with the `intervention.content` text
      - if `is_stuck` is true but `in_cooldown` is true, do nothing (the
        previous hint is still on screen)
    """
    session = (
        db.query(SessionModel)
        .filter(SessionModel.id == session_id, SessionModel.user_id == current_user.id)
        .first()
    )
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )
    if session.status != "active":
        return {
            "observation": {
                "is_stuck": False,
                "signal": "session_ended",
                "reason": "Session is no longer active.",
                "last_event_age_s": 0.0,
                "seconds_since_last_intervention_s": None,
                "in_cooldown": False,
                "recent_error_message": None,
            },
            "intervention": None,
            "current_state": "session_ended",
            "learning_style": None,
        }

    result = observe(db, session_id)

    # Surface the current cognitive state (focused/struggling/etc.) too,
    # so the frontend can show a small status indicator.
    from app.services.cognitive_twin_service import get_current_state
    current_state = get_current_state(db, session_id)

    profile = get_or_create_profile(db, current_user.id)
    style = derive_learning_style(profile)

    # Pull the most recent micro-state from the in-memory buffer.
    # This is the key to fast reaction: the silent observer's 15s poll
    # catches up on whatever the 2s micro-state detector already saw.
    latest_micro_state = None
    state_dist = get_session_state_distribution(session_id)
    state_hist = get_session_state_history(session_id)
    if state_hist:
        latest_micro_state = state_hist[-1]

    # If the micro-state detector already saw "stuck", accelerate the
    # silent observer even if the coarse signals haven't tripped yet.
    if (
        latest_micro_state
        and latest_micro_state.get("state") == "stuck"
        and not result.is_stuck
        and not result.in_cooldown
    ):
        result.is_stuck = True
        result.signal = "micro_state_stuck"
        result.reason = (
            "Micro-state detector saw stuck signals (e.g. identical runs or "
            "long idle) in the last few seconds - intervening faster."
        )

    intervention = None
    # Auto-create an intervention only when we are confident the user is stuck
    # AND not in cooldown AND the strategy is not NO_INTERVENTION.
    if result.is_stuck and not result.in_cooldown:
        # Pass the latest micro_state so the AI prompt uses the right tone.
        silent_micro_state = "stuck"
        if latest_micro_state:
            silent_micro_state = latest_micro_state.get("state", "stuck")
        intervention_obj = create_intervention(
            db,
            current_user.id,
            session_id,
            triggered_by="silent",
            level=1,  # Silent hints always start at level 1 (the nudge).
            micro_state=silent_micro_state,
        )
        # Record the HINT_VIEW event so the silent path shows up in analytics.
        record_event(db, session_id, "HINT_VIEW", {
            "intervention_id": intervention_obj.id,
            "strategy": intervention_obj.strategy,
            "source": "silent",
        })
        intervention = {
            "id": intervention_obj.id,
            "session_id": intervention_obj.session_id,
            "strategy": intervention_obj.strategy,
            "confidence": intervention_obj.confidence,
            "reason": intervention_obj.reason,
            "content": intervention_obj.content,
            "created_at": intervention_obj.created_at.isoformat(),
            "triggered_by": "silent",
        }

    return {
        "observation": result.to_dict(),
        "intervention": intervention,
        "current_state": current_state,
        "learning_style": {
            "name": style.name,
            "label": style.label,
            "description": style.description,
            "confidence": style.confidence,
            "dominant_dimensions": style.dominant_dimensions,
        },
        # Surface the live micro-state distribution so the UI's TwinHUD can
        # show how the user's state has drifted across the whole session.
        "micro_state_distribution": state_dist,
        "latest_micro_state": latest_micro_state,
    }


# ---------------------------------------------------------------------------
# Real-time micro-state detection (the "watching each movement" layer)
# ---------------------------------------------------------------------------

class LiveSignalsPayload(BaseModel):
    """Live behavioral signals streamed from the frontend every ~2 seconds.

    IMPORTANT: this contains ONLY derived features. Raw keystroke timings,
    key-hold durations, and character-level diffs are NEVER transmitted -
    those are biometric (Shadman 2025) and must stay client-side.
    """
    # Window length (s) these signals were computed over
    window_s: float = Field(default=10.0, ge=0.1, le=60.0)

    # Typing
    keystroke_count: int = Field(default=0, ge=0)
    burst_count: int = Field(default=0, ge=0)
    avg_inter_key_interval_ms: float = Field(default=0.0, ge=0.0)
    deletion_count: int = Field(default=0, ge=0)
    insertion_count: int = Field(default=0, ge=0)
    deletion_ratio: float = Field(default=0.0, ge=0.0, le=1.0)
    paste_count: int = Field(default=0, ge=0)
    paste_char_count: int = Field(default=0, ge=0)

    # Pauses
    pause_count: int = Field(default=0, ge=0)
    longest_pause_s: float = Field(default=0.0, ge=0.0)
    pre_edit_pause_s: float = Field(default=0.0, ge=0.0)
    post_edit_pause_s: float = Field(default=0.0, ge=0.0)

    # Cursor / selection
    cursor_move_count: int = Field(default=0, ge=0)
    selection_count: int = Field(default=0, ge=0)
    scroll_event_count: int = Field(default=0, ge=0)

    # Code structure
    edit_distance: int = Field(default=0, ge=0)
    comment_toggled: bool = False
    todo_inserted: bool = False

    # Run / error / session context
    run_count: int = Field(default=0, ge=0)
    last_run_identical: bool = False
    identical_run_streak: int = Field(default=0, ge=0)
    error_count: int = Field(default=0, ge=0)
    test_success_count: int = Field(default=0, ge=0)
    unique_error_messages: int = Field(default=0, ge=0)
    session_active_s: float = Field(default=0.0, ge=0.0)
    last_run_passed: bool = False


@router.post("/sessions/{session_id}/signals")
def push_live_signals(
    session_id: int,
    payload: LiveSignalsPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Push a live-signals snapshot to the backend.

    The frontend computes these derived features every ~2 seconds from raw
    editor events (keystrokes, cursor moves, selections, etc.). The backend
    detects the micro-state, records it into the session history, and returns
    the detection result so the UI can show the user what the twin sees.

    This is the heart of "watching each movement" - it runs at 2s cadence
    instead of the 15s observe polling, so reactions are ~7x faster.
    """
    session = (
        db.query(SessionModel)
        .filter(SessionModel.id == session_id, SessionModel.user_id == current_user.id)
        .first()
    )
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )
    if session.status != "active":
        return {
            "micro_state": {
                "state": "session_ended",
                "confidence": 1.0,
                "reason": "Session has ended.",
                "dominant_signals": [],
                "suggested_action": "none",
                "at_zpd_edge": False,
                "cognitive_load": 0.0,
            },
            "state_distribution": {},
            "twin_visible": False,
        }

    # Convert pydantic payload to LiveSignals dataclass
    signals = LiveSignals(
        window_s=payload.window_s,
        keystroke_count=payload.keystroke_count,
        burst_count=payload.burst_count,
        avg_inter_key_interval_ms=payload.avg_inter_key_interval_ms,
        deletion_count=payload.deletion_count,
        insertion_count=payload.insertion_count,
        deletion_ratio=payload.deletion_ratio,
        paste_count=payload.paste_count,
        paste_char_count=payload.paste_char_count,
        pause_count=payload.pause_count,
        longest_pause_s=payload.longest_pause_s,
        pre_edit_pause_s=payload.pre_edit_pause_s,
        post_edit_pause_s=payload.post_edit_pause_s,
        cursor_move_count=payload.cursor_move_count,
        selection_count=payload.selection_count,
        scroll_event_count=payload.scroll_event_count,
        edit_distance=payload.edit_distance,
        comment_toggled=payload.comment_toggled,
        todo_inserted=payload.todo_inserted,
        run_count=payload.run_count,
        last_run_identical=payload.last_run_identical,
        identical_run_streak=payload.identical_run_streak,
        error_count=payload.error_count,
        test_success_count=payload.test_success_count,
        unique_error_messages=payload.unique_error_messages,
        session_active_s=payload.session_active_s,
        last_run_passed=payload.last_run_passed,
    )

    # Pull recent history for context-aware detection
    history = [item["state"] for item in get_session_state_history(session_id)]
    micro_state = detect_micro_state(signals, recent_state_history=history)

    # Record into the session's rolling buffer (feeds up into EWMA dimensions)
    record_micro_state(session_id, micro_state.state)

    return {
        "micro_state": micro_state.to_dict(),
        "state_distribution": get_session_state_distribution(session_id),
        # twin_visible = true so the UI knows the system is actively watching.
        # The Open Learner Model research is clear: making inference visible
        # (not the raw observation) is what builds trust without feeling creepy.
        "twin_visible": True,
        "captured_at": signals.captured_at.isoformat(),
    }


@router.get("/sessions/{session_id}/micro-states")
def get_micro_state_history(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return the rolling history of detected micro-states for this session.

    Used by the dashboard to visualize how the user's cognitive state drifted
    over the course of a session.
    """
    session = (
        db.query(SessionModel)
        .filter(SessionModel.id == session_id, SessionModel.user_id == current_user.id)
        .first()
    )
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )
    return {
        "history": get_session_state_history(session_id),
        "distribution": get_session_state_distribution(session_id),
    }


# ---------------------------------------------------------------------------
# Code execution
# ---------------------------------------------------------------------------

@router.post("/sessions/{session_id}/run-code")
def run_code(
    session_id: int,
    req: RunCodeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Execute code against visible test cases. Records CODE_RUN and TEST_SUCCESS/TEST_FAILURE events."""
    session = (
        db.query(SessionModel)
        .filter(SessionModel.id == session_id, SessionModel.user_id == current_user.id)
        .first()
    )
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )
    if session.status != "active":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Session is not active",
        )

    problem = db.query(Problem).filter(Problem.id == session.problem_id).first()
    if not problem:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Problem not found",
        )

    # Run against visible tests only
    run_result = _run_code_against_tests(
        req.code,
        problem.test_cases,
        run_hidden=False,
        timeout=problem.time_limit,
    )

    # Record CODE_RUN event (store the code snapshot so the AI hint engine
    # can read the user's latest code later, when the silent observer fires).
    record_event(db, session_id, "CODE_RUN", {
        "code_length": len(req.code),
        "code": req.code,
    })

    # Record compilation error or test result
    if run_result["compilation_error"]:
        record_event(db, session_id, "COMPILATION_ERROR", {
            "error_message": run_result["compilation_error"][:1000],
        })
    elif run_result["all_passed"]:
        record_event(db, session_id, "TEST_SUCCESS", {
            "tests_passed": len(run_result["results"]),
        })
    else:
        failed_count = sum(1 for r in run_result["results"] if not r["passed"])
        record_event(db, session_id, "TEST_FAILURE", {
            "failed_tests": failed_count,
            "total_tests": len(run_result["results"]),
            "first_error": run_result["results"][0].get("error", "") if run_result["results"] else "",
        })

    return run_result


# ---------------------------------------------------------------------------
# Submission
# ---------------------------------------------------------------------------

@router.post("/sessions/{session_id}/submit")
def submit_solution(
    session_id: int,
    req: SubmitCodeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Submit final solution. Runs against ALL test cases including hidden ones.
    Records SUBMISSION, SUBMISSION_SUCCESS/FAILURE. Updates session status."""
    session = (
        db.query(SessionModel)
        .filter(SessionModel.id == session_id, SessionModel.user_id == current_user.id)
        .first()
    )
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )
    if session.status != "active":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Session is not active",
        )

    problem = db.query(Problem).filter(Problem.id == session.problem_id).first()
    if not problem:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Problem not found",
        )

    # Record SUBMISSION event
    record_event(db, session_id, "SUBMISSION", {"code_length": len(req.code)})

    # Run against ALL tests (including hidden)
    run_result = _run_code_against_tests(
        req.code,
        problem.test_cases,
        run_hidden=True,
        timeout=problem.time_limit,
    )

    now = datetime.utcnow()
    total_time = int((now - session.started_at).total_seconds())

    if run_result["all_passed"]:
        session.status = "completed"
        session.passed_all_tests = True
        session.final_submission = req.code
        session.ended_at = now
        session.total_time_seconds = total_time
        db.commit()
        db.refresh(session)

        record_event(db, session_id, "SUBMISSION_SUCCESS", {
            "total_time_seconds": total_time,
        })
    else:
        session.final_submission = req.code
        db.commit()
        db.refresh(session)

        failed_count = sum(1 for r in run_result["results"] if not r["passed"])
        record_event(db, session_id, "SUBMISSION_FAILURE", {
            "failed_tests": failed_count,
            "total_tests": len(run_result["results"]),
        })

    # For hidden test cases, only show pass/fail, not expected output
    sanitized_results = []
    for r in run_result["results"]:
        # Check if this was a hidden test (we re-check from problem)
        is_hidden = False
        for tc in problem.test_cases:
            if tc["input"] == r["test_input"] and tc.get("is_hidden", False):
                is_hidden = True
                break

        entry = {
            "test_input": r["test_input"] if not is_hidden else "[hidden]",
            "expected": r["expected"] if not is_hidden else "[hidden]",
            "actual": r["actual"] if not is_hidden else ("PASS" if r["passed"] else "FAIL"),
            "passed": r["passed"],
        }
        if r.get("error"):
            entry["error"] = r["error"]
        sanitized_results.append(entry)

    return {
        "results": sanitized_results,
        "all_passed": run_result["all_passed"],
        "session_status": session.status,
        "total_time_seconds": total_time,
    }


# ---------------------------------------------------------------------------
# Hint / Intervention
# ---------------------------------------------------------------------------

@router.post("/sessions/{session_id}/hint", response_model=InterventionResponse)
def request_hint(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Request a hint. Creates an intervention using the cognitive twin system.

    Manual hints always start at level 1 (the nudge). The user can click
    "Tell me more" on the card to escalate to level 2 or 3 via /hint/more.
    """
    session = (
        db.query(SessionModel)
        .filter(SessionModel.id == session_id, SessionModel.user_id == current_user.id)
        .first()
    )
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )
    if session.status != "active":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Session is not active",
        )

    # Record HINT_REQUEST event
    record_event(db, session_id, "HINT_REQUEST")

    # Pull the latest micro-state from the in-memory buffer so the AI prompt
    # uses the right tone for the current moment.
    state_hist = get_session_state_history(session_id)
    latest_state = state_hist[-1]["state"] if state_hist else None

    # Create intervention via the cognitive twin system (level 1 = nudge).
    intervention = create_intervention(
        db,
        current_user.id,
        session_id,
        triggered_by="manual",
        level=1,
        micro_state=latest_state,
    )

    # Record HINT_VIEW event
    record_event(db, session_id, "HINT_VIEW", {
        "intervention_id": intervention.id,
        "strategy": intervention.strategy,
    })

    return intervention


class HintLevelRequest(BaseModel):
    """Request a deeper hint level (progressive disclosure).

    Level 1 = nudge (1 sentence, ~20 words)
    Level 2 = specific step (2-3 sentences, may name a data structure)
    Level 3 = concrete pattern (3-5 line code snippet showing the pattern,
              never the full solution)
    """
    level: int = Field(ge=1, le=3, default=2)
    micro_state: str | None = None


@router.post("/sessions/{session_id}/hint/more", response_model=InterventionResponse)
def request_deeper_hint(
    session_id: int,
    req: HintLevelRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Ask for a deeper hint — progressive disclosure.

    The frontend calls this when the user clicks "Tell me more" on a hint card.
    We generate a new intervention at the requested level (2 or 3) using the
    same context (problem, code, cursor, errors) but with a more detailed
    prompt template.

    The micro_state can be passed in to keep the tone consistent with the
    original hint; if omitted, we infer it from the session state.
    """
    session = (
        db.query(SessionModel)
        .filter(SessionModel.id == session_id, SessionModel.user_id == current_user.id)
        .first()
    )
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )
    if session.status != "active":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Session is not active",
        )

    # Record the deeper request as a hint request event with the level.
    record_event(db, session_id, "HINT_REQUEST", {
        "level": req.level,
        "source": "progressive",
    })

    # Create the deeper intervention.
    intervention = create_intervention(
        db,
        current_user.id,
        session_id,
        triggered_by="manual",
        level=req.level,
        micro_state=req.micro_state,
    )

    record_event(db, session_id, "HINT_VIEW", {
        "intervention_id": intervention.id,
        "strategy": intervention.strategy,
        "level": req.level,
        "source": "progressive",
    })

    return intervention


@router.post("/sessions/{session_id}/hint/explain")
def explain_hint(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get an explanation for the most recent intervention in a session."""
    session = (
        db.query(SessionModel)
        .filter(SessionModel.id == session_id, SessionModel.user_id == current_user.id)
        .first()
    )
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )

    # Get the latest intervention for this session
    intervention = (
        db.query(Intervention)
        .filter(Intervention.session_id == session_id)
        .order_by(Intervention.created_at.desc())
        .first()
    )

    if not intervention:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No interventions found for this session",
        )

    explanation = get_intervention_explanation(db, intervention.id)
    return explanation


@router.post("/sessions/{session_id}/hint/evaluate", response_model=InterventionOutcomeResponse)
def evaluate_hint(
    session_id: int,
    req: EvaluateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Evaluate the outcome of an intervention."""
    session = (
        db.query(SessionModel)
        .filter(SessionModel.id == session_id, SessionModel.user_id == current_user.id)
        .first()
    )
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )

    outcome_data = req.outcome.model_dump()
    outcome = evaluate_intervention(
        db, outcome_data["intervention_id"], session_id, outcome_data
    )
    return outcome


class MicroOutcomePayload(BaseModel):
    """A lightweight mid-session rating on a hint card.

    This is the micro-outcome loop: instead of waiting for the session to end
    to learn whether a hint was useful (the coarse outcome model), we let the
    user click "Helpful" / "Not yet" right on the card. The rating feeds into
    the in-memory strategy-effectiveness cache so the next hint decision can
    adapt within the same session.
    """
    intervention_id: int = Field(gt=0)
    rating: str = Field(pattern=r"^(helpful|not_yet|dismissed)$")
    note: str | None = Field(default=None, max_length=500)


@router.post("/sessions/{session_id}/hint/micro-outcome")
def record_micro_outcome(
    session_id: int,
    payload: MicroOutcomePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Record a lightweight mid-session hint rating.

    The frontend fires this when the user clicks Helpful / Not yet / Got it on
    a hint card. We store it as a HINT_FEEDBACK event and immediately adjust
    the strategy-effectiveness cache so subsequent hint decisions can adapt
    within the same session (no need to wait for session-end evaluation).
    """
    session = (
        db.query(SessionModel)
        .filter(SessionModel.id == session_id, SessionModel.user_id == current_user.id)
        .first()
    )
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )

    intervention = (
        db.query(Intervention)
        .filter(
            Intervention.id == payload.intervention_id,
            Intervention.session_id == session_id,
        )
        .first()
    )
    if not intervention:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Intervention not found in this session",
        )

    # Record the feedback as a behavior event for later analysis.
    record_event(db, session_id, "HINT_FEEDBACK", {
        "intervention_id": intervention.id,
        "strategy": intervention.strategy,
        "rating": payload.rating,
        "note": payload.note,
    })

    # Light-touch immediate influence on confidence for similar future hints:
    # if the user said "not_yet", nudge the strategy's predicted confidence
    # down slightly for the next hint decision (within this session).
    # We do this by stamping the rating onto the intervention's reason field
    # so create_intervention can see prior feedback when picking the strategy.
    feedback_marker = f"[feedback:{payload.rating}]"
    if feedback_marker not in intervention.reason:
        intervention.reason = f"{intervention.reason} {feedback_marker}".strip()
        db.commit()
        db.refresh(intervention)

    return {
        "ok": True,
        "intervention_id": intervention.id,
        "rating": payload.rating,
        "strategy": intervention.strategy,
    }


# ---------------------------------------------------------------------------
# End session
# ---------------------------------------------------------------------------

@router.post("/sessions/{session_id}/end", response_model=SessionResponse)
def end_session(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """End a session. Updates profile and creates a snapshot."""
    session = (
        db.query(SessionModel)
        .filter(SessionModel.id == session_id, SessionModel.user_id == current_user.id)
        .first()
    )
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )
    if session.status != "active":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Session is already ended",
        )

    now = datetime.utcnow()
    total_time = int((now - session.started_at).total_seconds())

    # Determine if completed or abandoned
    if session.passed_all_tests:
        session.status = "completed"
    else:
        session.status = "abandoned"

    session.ended_at = now
    session.total_time_seconds = total_time
    db.commit()
    db.refresh(session)

    # Record SESSION_END event
    record_event(db, session_id, "SESSION_END", {
        "status": session.status,
        "total_time_seconds": total_time,
    })

    # Update cognitive profile from this session
    update_profile_from_session(db, current_user.id, session_id)

    # Create a profile snapshot
    snapshot_profile(db, current_user.id)

    # Drop the in-memory micro-state buffer (it has been fed into the profile)
    clear_session_state(session_id)

    return session
