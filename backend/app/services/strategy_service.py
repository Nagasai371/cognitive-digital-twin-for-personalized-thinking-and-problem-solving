from typing import Any

from sqlalchemy.orm import Session

from app.models.cognitive_profile import CognitiveProfile
from app.services.analyzer_service import analyze_session
from app.services.cognitive_twin_service import get_current_state, get_or_create_profile


ALL_STRATEGIES = [
    "DIRECT_HINT",
    "CONCEPTUAL_HINT",
    "QUESTION_BASED_GUIDANCE",
    "STEP_BY_STEP_GUIDANCE",
    "DEBUGGING_GUIDANCE",
    "EXAMPLE_BASED_GUIDANCE",
    "NO_INTERVENTION",
]


def predict_strategy(db: Session, user_id: int, session_id: int) -> dict[str, Any]:
    """Predict the best intervention strategy using a rule-based system.

    Returns dict with keys: strategy (str), confidence (float), reason (str).
    Rules are evaluated in order; first match wins.
    """
    profile = get_or_create_profile(db, user_id)
    features = analyze_session(db, session_id)
    current_state = get_current_state(db, session_id)

    time_to_first = features.get("time_to_first_attempt", 0.0)
    error_rate = features.get("error_rate", 0.0)
    hint_dependency = profile.hint_dependency
    planning_score = profile.planning_score
    debugging_score = profile.debugging_score
    persistence_score = profile.persistence_score
    exploration_score = profile.exploration_score
    strategy_switch_freq = features.get("strategy_switch_frequency", 0.0)

    # Rule 1: About to give up with low hint dependency
    if current_state == "about_to_give_up" and hint_dependency < 40:
        confidence = compute_confidence(1, profile.sessions_completed)
        return {
            "strategy": "STEP_BY_STEP_GUIDANCE",
            "confidence": confidence,
            "reason": (
                "User appears stuck and may abandon. Step-by-step guidance can help them recover momentum."
            ),
        }

    # Rule 2: High hint dependency and quick to ask (doesn't explore)
    if hint_dependency > 70 and time_to_first < 15:
        confidence = compute_confidence(2, profile.sessions_completed)
        return {
            "strategy": "QUESTION_BASED_GUIDANCE",
            "confidence": confidence,
            "reason": (
                "User tends to ask for hints quickly without exploring. "
                "Question-based guidance encourages independent thinking."
            ),
        }

    # Rule 3: Strong debugger stuck in a loop
    if debugging_score > 60 and error_rate > 0.5 and current_state == "debugging_loop":
        confidence = compute_confidence(3, profile.sessions_completed)
        return {
            "strategy": "DEBUGGING_GUIDANCE",
            "confidence": confidence,
            "reason": (
                "User has strong debugging skills but is stuck in a loop. "
                "Targeted debugging guidance can help."
            ),
        }

    # Rule 4: Low planning, jumps to coding immediately
    if planning_score < 40 and time_to_first < 10:
        confidence = compute_confidence(4, profile.sessions_completed)
        return {
            "strategy": "CONCEPTUAL_HINT",
            "confidence": confidence,
            "reason": (
                "User jumps to coding without planning. "
                "A conceptual hint about the approach may help."
            ),
        }

    # Rule 5: High persistence, low errors = independent progress
    if persistence_score > 70 and error_rate < 0.3:
        confidence = compute_confidence(5, profile.sessions_completed)
        return {
            "strategy": "NO_INTERVENTION",
            "confidence": confidence,
            "reason": (
                "User is making good independent progress. No intervention needed."
            ),
        }

    # Rule 6: Low exploration and no strategy switching
    if exploration_score < 35 and strategy_switch_freq < 0.1:
        confidence = compute_confidence(6, profile.sessions_completed)
        return {
            "strategy": "EXAMPLE_BASED_GUIDANCE",
            "confidence": confidence,
            "reason": (
                "User is not exploring alternative approaches. "
                "An example might inspire new thinking."
            ),
        }

    # Rule 7: High hint dependency and low persistence
    if hint_dependency > 50 and persistence_score < 40:
        confidence = compute_confidence(7, profile.sessions_completed)
        return {
            "strategy": "DIRECT_HINT",
            "confidence": confidence,
            "reason": (
                "User has high hint dependency and low persistence. "
                "A direct hint can prevent frustration."
            ),
        }

    # Rule 8: Default
    confidence = compute_confidence(8, profile.sessions_completed)
    return {
        "strategy": "CONCEPTUAL_HINT",
        "confidence": confidence,
        "reason": "Default strategy: provide a conceptual hint to guide thinking.",
    }


def compute_confidence(rules_matched: int, sessions_completed: int) -> float:
    """Compute confidence based on rule specificity and profile data strength.

    Higher confidence when:
    - Profile has more data (sessions_completed > 3)
    - Rule is more specific (lower rule number = more specific)
    """
    # Base confidence from rule specificity (rule 1 is most specific)
    rule_confidence = max(0.3, 1.0 - (rules_matched - 1) * 0.08)

    # Profile strength bonus
    if sessions_completed >= 10:
        profile_bonus = 0.2
    elif sessions_completed >= 5:
        profile_bonus = 0.15
    elif sessions_completed >= 3:
        profile_bonus = 0.1
    else:
        profile_bonus = 0.0

    confidence = rule_confidence + profile_bonus
    return round(min(0.98, max(0.2, confidence)), 2)


def get_all_strategies() -> list[str]:
    """Return all available intervention strategy names."""
    return list(ALL_STRATEGIES)
