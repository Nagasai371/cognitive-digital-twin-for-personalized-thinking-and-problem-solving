from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.models.intervention import Intervention, InterventionOutcome
from app.models.session import Session as SessionModel
from app.models.problem import Problem
from app.models.behavior_event import BehaviorEvent
from app.services.ai_hint_service import generate_ai_hint, get_learning_style
from app.services.cognitive_twin_service import (
    get_or_create_profile,
    get_current_state,
    update_profile_from_session,
)
from app.services.learning_style_service import derive_learning_style
from app.services.outcome_service import calculate_reward, record_outcome
from app.services.strategy_service import predict_strategy


# Intervention content templates - used as a FALLBACK when the AI engine is
# unavailable. The AI engine is the primary path; this template exists so that
# learners are never left without a hint if the AI call fails.
INTERVENTION_TEMPLATES: dict[str, str] = {
    "DIRECT_HINT": (
        "Consider using {data_structure}. The key insight is that {key_insight}."
    ),
    "CONCEPTUAL_HINT": (
        "Think about the time complexity. What if you could reduce the lookup "
        "from O(n) to O(1)? {additional_guidance}"
    ),
    "QUESTION_BASED_GUIDANCE": (
        "What data structure would allow you to efficiently check if an element "
        "already exists? How might you track elements you have seen so far?"
    ),
    "STEP_BY_STEP_GUIDANCE": (
        "Let us break this down:\n"
        "1. First, consider what information you need to track.\n"
        "2. Then, think about how to efficiently store and retrieve that information.\n"
        "3. Finally, iterate through the input applying your approach."
    ),
    "DEBUGGING_GUIDANCE": (
        "Your approach is on the right track. Look carefully at your {error_type}. "
        "Consider the edge case: {edge_case_suggestion}."
    ),
    "EXAMPLE_BASED_GUIDANCE": (
        "Consider a similar problem: finding duplicates in an array. The efficient "
        "solution uses a hash set. Can you apply a similar pattern here?"
    ),
    "NO_INTERVENTION": "",
}


# Category-specific guidance for fallback templates
CATEGORY_GUIDANCE: dict[str, dict[str, str]] = {
    "arrays": {
        "data_structure": "a hash set or dictionary for O(1) lookups",
        "key_insight": "you can trade space for time by using auxiliary data structures",
        "additional_guidance": "Think about what you need to look up repeatedly and how a hash-based structure can help.",
        "error_type": "loop boundaries or index handling",
        "edge_case_suggestion": "what happens with an empty input or a single element?",
    },
    "stacks": {
        "data_structure": "a stack (LIFO) to track opening brackets",
        "key_insight": "a stack naturally handles nested structures by matching the most recent opening",
        "additional_guidance": "Push opening brackets and pop when you see a closing one, checking for matches.",
        "error_type": "stack underflow or mismatched bracket types",
        "edge_case_suggestion": "what if the string has only opening brackets or only closing brackets?",
    },
    "math": {
        "data_structure": "mathematical operations without extra data structures",
        "key_insight": "you can reverse a number using modulo and division operations",
        "additional_guidance": "Think about how to extract digits and build the reversed number step by step.",
        "error_type": "integer overflow or negative number handling",
        "edge_case_suggestion": "what about negative numbers or numbers ending in zero?",
    },
    "dynamic programming": {
        "data_structure": "an array or dictionary for memoization",
        "key_insight": "you can break the problem into overlapping sub-problems",
        "additional_guidance": "Think about what the optimal substructure looks like and how to combine sub-problem solutions.",
        "error_type": "base case handling or recurrence relation",
        "edge_case_suggestion": "what if all numbers are negative? Does your base case handle that?",
    },
    "sliding window": {
        "data_structure": "a hash set to track characters in the current window",
        "key_insight": "you can maintain a window that grows and shrinks as you find duplicates",
        "additional_guidance": "Use two pointers to define the window boundaries and a set to detect duplicates.",
        "error_type": "window boundary management or character tracking",
        "edge_case_suggestion": "what if all characters are the same? What about an empty string?",
    },
    "two pointers": {
        "data_structure": "two pointers starting from both ends of the array",
        "key_insight": "by moving the pointer at the shorter line, you maximize the area",
        "additional_guidance": "Think about which pointer to move and why moving the shorter one is always better.",
        "error_type": "pointer movement logic or area calculation",
        "edge_case_suggestion": "what if the array has only two elements? What about equal heights?",
    },
    "hash maps": {
        "data_structure": "a hash map with sorted keys as the grouping key",
        "key_insight": "anagrams have the same sorted character sequence",
        "additional_guidance": "Think about how to create a canonical form for each group of anagrams.",
        "error_type": "key generation or hash collision handling",
        "edge_case_suggestion": "what about empty strings or strings with different lengths?",
    },
    "sorting": {
        "data_structure": "a sorted list to process intervals in order",
        "key_insight": "sorting intervals by start time lets you merge overlapping ones in a single pass",
        "additional_guidance": "After sorting, compare each interval with the last merged one to check for overlap.",
        "error_type": "overlap comparison logic or sorting key",
        "edge_case_suggestion": "what about intervals that are completely contained within another?",
    },
}


_DEFAULT_GUIDANCE = {
    "data_structure": "appropriate data structures",
    "key_insight": "the key pattern or property of the problem",
    "additional_guidance": "Think step by step about the problem requirements.",
    "error_type": "logic or boundary condition",
    "edge_case_suggestion": "consider the simplest edge cases first",
}


def _get_problem_and_category(db: Session, session_id: int) -> tuple[Problem | None, str]:
    """Get the problem and its category for a session."""
    session = db.query(SessionModel).filter(SessionModel.id == session_id).first()
    if session is None:
        return None, ""
    problem = db.query(Problem).filter(Problem.id == session.problem_id).first()
    category = problem.category.lower() if problem else ""
    return problem, category


def _generate_fallback_content(
    strategy: str,
    category: str,
    error_info: dict[str, Any] | None = None,
    *,
    level: int = 1,
) -> str:
    """Generate intervention content using the rule-based templates.

    Only called when the AI engine fails or is unavailable. The level
    parameter controls how detailed the fallback is — level 1 is a single
    short sentence, level 3 includes a code pattern.
    """
    if strategy == "NO_INTERVENTION":
        return ""

    guidance = CATEGORY_GUIDANCE.get(category, _DEFAULT_GUIDANCE)

    # Level 1: ONE short sentence — friendly, actionable.
    if level == 1:
        if strategy == "DEBUGGING_GUIDANCE" and error_info:
            return f"Check your {error_info.get('error_type', 'logic')} — start with the simplest edge case."
        if strategy == "DIRECT_HINT":
            return f"Try {guidance['data_structure'].split(' for ')[0]}."
        if strategy == "CONCEPTUAL_HINT":
            return f"What if you could look things up in O(1) instead of O(n)?"
        if strategy == "QUESTION_BASED_GUIDANCE":
            return "What would you need to remember as you loop through the input?"
        if strategy == "STEP_BY_STEP_GUIDANCE":
            return "Start by writing the loop — don't worry about the body yet."
        if strategy == "EXAMPLE_BASED_GUIDANCE":
            return "Think about finding duplicates in a list — same pattern applies here."
        return "Try breaking the problem into one small first step."

    # Level 2: 2-3 sentences — specific step.
    if level == 2:
        if strategy == "DEBUGGING_GUIDANCE" and error_info:
            return (
                f"Your {error_info.get('error_type', 'logic')} is likely the issue. "
                f"{guidance['edge_case_suggestion'].capitalize()}. "
                "Add a print statement right before the failing line to see the values."
            )
        return (
            f"Use {guidance['data_structure']}. {guidance['key_insight'].capitalize()}. "
            "Write the loop first, then add the lookup inside it."
        )

    # Level 3: includes a code pattern (different variable names than problem).
    if level == 3:
        if strategy == "DEBUGGING_GUIDANCE" and error_info:
            return (
                f"# Probe this spot:\n"
                f"print(f'before line: value={{value}}')\n"
                f"Check if {error_info.get('error_type', 'the logic')} handles {guidance['edge_case_suggestion']}."
            )
        return (
            f"# Pattern: {guidance['data_structure']}\n"
            f"seen = {{}}\n"
            f"for x in items:\n"
            f"    if target - x in seen:\n"
            f"        return [seen[target - x], i]\n"
            f"    seen[x] = i\n"
            f"{guidance['key_insight'].capitalize()}."
        )

    # Fallback of the fallback.
    template = INTERVENTION_TEMPLATES.get(strategy, INTERVENTION_TEMPLATES["CONCEPTUAL_HINT"])
    if strategy == "DEBUGGING_GUIDANCE" and error_info:
        error_type = error_info.get("error_type", guidance["error_type"])
        edge_case = error_info.get("edge_case_suggestion", guidance["edge_case_suggestion"])
        return template.format(error_type=error_type, edge_case_suggestion=edge_case)

    return template.format(
        data_structure=guidance["data_structure"],
        key_insight=guidance["key_insight"],
        additional_guidance=guidance["additional_guidance"],
        error_type=guidance["error_type"],
        edge_case_suggestion=guidance["edge_case_suggestion"],
    )


def _get_recent_user_code(db: Session, session_id: int) -> str:
    """Pull the most recent code snapshot.

    Prefers the latest CODE_EDIT heartbeat (so we always have the user's
    current typing, not just the last time they pressed Run). Falls back to
    the CODE_RUN snapshot if no heartbeats exist yet.
    """
    # Try CODE_EDIT first — it has the freshest code.
    edit = (
        db.query(BehaviorEvent)
        .filter(
            BehaviorEvent.session_id == session_id,
            BehaviorEvent.event_type == "CODE_EDIT",
        )
        .order_by(BehaviorEvent.timestamp.desc())
        .limit(1)
        .first()
    )
    if edit is not None and edit.metadata_json:
        code = edit.metadata_json.get("code", "") or ""
        if code:
            return code

    # Fall back to CODE_RUN snapshot.
    runs = (
        db.query(BehaviorEvent)
        .filter(
            BehaviorEvent.session_id == session_id,
            BehaviorEvent.event_type == "CODE_RUN",
        )
        .order_by(BehaviorEvent.timestamp.desc())
        .limit(1)
        .first()
    )
    if runs is None or not runs.metadata_json:
        return ""
    return runs.metadata_json.get("code", "") or runs.metadata_json.get("code_snapshot", "")


def _get_latest_cursor_line(db: Session, session_id: int) -> int | None:
    """Pull the latest cursor line from CODE_EDIT events."""
    edit = (
        db.query(BehaviorEvent)
        .filter(
            BehaviorEvent.session_id == session_id,
            BehaviorEvent.event_type == "CODE_EDIT",
        )
        .order_by(BehaviorEvent.timestamp.desc())
        .limit(1)
        .first()
    )
    if edit is None or not edit.metadata_json:
        return None
    return edit.metadata_json.get("cursor_line")


def _get_latest_selection(db: Session, session_id: int) -> str | None:
    """Pull the latest selected text from selection events.

    The frontend stores selection text in the CODE_EDIT metadata when the
    user has highlighted something. Returns None if no selection.
    """
    edit = (
        db.query(BehaviorEvent)
        .filter(
            BehaviorEvent.session_id == session_id,
            BehaviorEvent.event_type == "CODE_EDIT",
        )
        .order_by(BehaviorEvent.timestamp.desc())
        .limit(1)
        .first()
    )
    if edit is None or not edit.metadata_json:
        return None
    return edit.metadata_json.get("selected_text")


def _get_attempt_count(db: Session, session_id: int) -> int:
    """Count the number of CODE_RUN events (each run is an attempt)."""
    return (
        db.query(BehaviorEvent)
        .filter(
            BehaviorEvent.session_id == session_id,
            BehaviorEvent.event_type == "CODE_RUN",
        )
        .count()
    )


def _get_time_since_last_edit(db: Session, session_id: int) -> float:
    """Seconds since the last CODE_EDIT event."""
    from datetime import datetime
    edit = (
        db.query(BehaviorEvent)
        .filter(
            BehaviorEvent.session_id == session_id,
            BehaviorEvent.event_type == "CODE_EDIT",
        )
        .order_by(BehaviorEvent.timestamp.desc())
        .limit(1)
        .first()
    )
    if edit is None:
        return 0.0
    return max(0.0, (datetime.utcnow() - edit.timestamp).total_seconds())


def _get_recent_errors(db: Session, session_id: int, limit: int = 3) -> list[dict[str, Any]]:
    """Pull the most recent error events for the AI prompt context."""
    err_events = (
        db.query(BehaviorEvent)
        .filter(
            BehaviorEvent.session_id == session_id,
            BehaviorEvent.event_type.in_(["COMPILATION_ERROR", "TEST_FAILURE"]),
        )
        .order_by(BehaviorEvent.timestamp.desc())
        .limit(limit)
        .all()
    )
    out: list[dict[str, Any]] = []
    for e in err_events:
        if e.metadata_json:
            out.append({
                "event_type": e.event_type,
                "error_message": e.metadata_json.get("error_message", ""),
                "first_error": e.metadata_json.get("first_error", ""),
                "failed_tests": e.metadata_json.get("failed_tests"),
                "total_tests": e.metadata_json.get("total_tests"),
            })
    return out


def create_intervention(
    db: Session,
    user_id: int,
    session_id: int,
    *,
    triggered_by: str = "manual",
    level: int = 1,
    micro_state: str | None = None,
) -> Intervention:
    """Create a personalised intervention for a user in a session.

    Parameters:
      triggered_by: "manual" (user clicked hint) or "silent" (observer auto-fired)
      level: hint depth — 1=nudge (1 sentence), 2=specific step, 3=concrete pattern
      micro_state: the user's current micro-state (stuck/hesitating/exploring/
                   debugging/typing/thinking/etc). If None, we infer it from
                   recent events.

    Steps:
      1. Get cognitive profile + current state
      2. Pull all the context the AI needs (code, cursor, selection, errors,
         attempt count, time since last edit)
      3. Call strategy_service.predict_strategy
      4. Generate hint content via the AI engine (with the new state-aware,
         level-aware prompt). Fall back to rule-based template on failure.
      5. Store and return the intervention
    """
    profile = get_or_create_profile(db, user_id)
    current_state = get_current_state(db, session_id)
    prediction = predict_strategy(db, user_id, session_id)

    strategy = prediction["strategy"]
    confidence = prediction["confidence"]
    reason = prediction["reason"]

    problem, category = _get_problem_and_category(db, session_id)

    # If no micro_state was passed in, derive one from the session state.
    # The session_state is coarser (focused/struggling/etc.) but it's a
    # reasonable fallback when the live signal stream hasn't classified yet.
    if micro_state is None:
        state_map = {
            "focused": "typing",
            "struggling": "hesitating",
            "exploring": "exploring",
            "about_to_give_up": "stuck",
            "debugging_loop": "debugging",
            "rapid_progress": "rapid_progress",
        }
        micro_state = state_map.get(current_state, "stuck")

    # Pull all the context the AI needs.
    user_code = _get_recent_user_code(db, session_id)
    cursor_line = _get_latest_cursor_line(db, session_id)
    selected_text = _get_latest_selection(db, session_id)
    attempt_count = _get_attempt_count(db, session_id)
    time_since_last_edit = _get_time_since_last_edit(db, session_id)

    error_info = None
    recent_errors: list[dict[str, Any]] = []
    if strategy == "DEBUGGING_GUIDANCE" or micro_state == "debugging":
        recent_errors = _get_recent_errors(db, session_id)
        if recent_errors:
            err = recent_errors[0]
            err_msg = err.get("error_message") or err.get("first_error") or ""
            err_lower = err_msg.lower()
            if "index" in err_lower or "range" in err_lower:
                etype = "loop boundaries or index handling"
            elif "type" in err_lower:
                etype = "type handling"
            elif "name" in err_lower:
                etype = "variable name or scope"
            elif "key" in err_lower:
                etype = "dictionary key lookup"
            else:
                etype = "logic or boundary condition"
            error_info = {
                "error_type": etype,
                "edge_case_suggestion": "consider the simplest edge cases first",
            }

    # ---- PRIMARY: AI engine (state-aware + level-aware) ----------------
    content = ""
    used_ai = False
    try:
        content, used_ai = generate_ai_hint(
            strategy=strategy,
            profile=profile,
            problem=problem,
            user_code=user_code,
            recent_errors=recent_errors,
            micro_state=micro_state,
            level=level,
            cursor_line=cursor_line,
            selected_text=selected_text,
            attempt_count=attempt_count,
            time_since_last_edit_s=time_since_last_edit,
        )
    except Exception:
        used_ai = False
        content = ""

    # ---- FALLBACK: rule-based template (kept short) -------------------
    if not content:
        content = _generate_fallback_content(strategy, category, error_info, level=level)

    # Prepend markers so dashboards can distinguish ai vs template + level.
    level_marker = f"L{level}"
    if used_ai:
        reason = f"[ai|{triggered_by}|{level_marker}|{micro_state}] {reason}"
    else:
        reason = f"[template|{triggered_by}|{level_marker}|{micro_state}] {reason}"

    intervention = Intervention(
        session_id=session_id,
        user_id=user_id,
        strategy=strategy,
        confidence=confidence,
        reason=reason,
        content=content,
        created_at=datetime.utcnow(),
    )
    db.add(intervention)
    db.commit()
    db.refresh(intervention)

    return intervention


def evaluate_intervention(
    db: Session,
    intervention_id: int,
    session_id: int,
    outcome_data: dict[str, Any],
) -> InterventionOutcome:
    """Evaluate an intervention's effectiveness.

    Steps:
      1. Calculate reward
      2. Store outcome
      3. Trigger cognitive twin update
      4. Return outcome
    """
    intervention = db.query(Intervention).filter(Intervention.id == intervention_id).first()
    if intervention is None:
        raise ValueError(f"Intervention {intervention_id} not found")

    outcome = record_outcome(db, intervention_id, session_id, outcome_data)

    session_obj = db.query(SessionModel).filter(SessionModel.id == session_id).first()
    if session_obj:
        update_profile_from_session(db, session_obj.user_id, session_id)

    return outcome


def get_intervention_explanation(db: Session, intervention_id: int) -> dict[str, Any]:
    """Return a human-readable explanation of why an intervention was selected."""
    intervention = db.query(Intervention).filter(Intervention.id == intervention_id).first()
    if intervention is None:
        raise ValueError(f"Intervention {intervention_id} not found")

    strategy = intervention.strategy
    reason = intervention.reason
    confidence = intervention.confidence
    content = intervention.content

    # Detect whether this was AI or template-generated
    source = "template"
    if reason.startswith("[ai|"):
        source = "ai"
    elif reason.startswith("[template|"):
        source = "template"
    # Strip the prefix from the displayed reason for the user
    displayed_reason = reason
    if "]" in reason and reason.startswith("["):
        displayed_reason = reason.split("]", 1)[1].strip()

    # Also surface the learning style so the UI can show "personalized for: X"
    profile = get_or_create_profile(db, intervention.user_id)
    style = derive_learning_style(profile)

    explanations: dict[str, str] = {
        "DIRECT_HINT": (
            "A DIRECT_HINT was selected because the user needs clear, actionable "
            "information to proceed. This strategy provides specific guidance about "
            "data structures or algorithms to use."
        ),
        "CONCEPTUAL_HINT": (
            "A CONCEPTUAL_HINT was selected to guide the user's thinking without "
            "revealing the solution. This encourages the user to reason about the "
            "problem from a higher level."
        ),
        "QUESTION_BASED_GUIDANCE": (
            "QUESTION_BASED_GUIDANCE was chosen to prompt the user's own thinking "
            "through carefully crafted questions. This approach builds problem-solving "
            "skills by encouraging self-discovery."
        ),
        "STEP_BY_STEP_GUIDANCE": (
            "STEP_BY_STEP_GUIDANCE breaks the problem into manageable pieces. "
            "This was selected because the user appears to need structured support "
            "to make progress."
        ),
        "DEBUGGING_GUIDANCE": (
            "DEBUGGING_GUIDANCE targets specific errors in the user's approach. "
            "This strategy was selected because the user has strong debugging potential "
            "but needs help identifying the root cause."
        ),
        "EXAMPLE_BASED_GUIDANCE": (
            "EXAMPLE_BASED_GUIDANCE provides a related example to inspire new "
            "thinking. This was selected because the user may benefit from seeing "
            "a similar pattern applied to a different problem."
        ),
        "NO_INTERVENTION": (
            "NO_INTERVENTION was selected because the user is making good "
            "independent progress. Intervening now could disrupt their flow."
        ),
    }

    explanation = explanations.get(
        strategy,
        "The intervention strategy was selected based on the user's cognitive "
        "profile and current session state.",
    )

    return {
        "strategy": strategy,
        "reason": displayed_reason,
        "source": source,  # "ai" or "template"
        "learning_style": style.name,
        "learning_style_label": style.label,
        "confidence": confidence,
        "explanation": explanation,
        "content": content,
    }
