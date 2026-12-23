"""Derive the user's learning-style preference from the 8 cognitive dimensions.

The 8 cognitive dimensions are the result of the deep research that underpins
this project:

    planning_score, debugging_score, persistence_score, exploration_score,
    verification_score, hint_dependency, strategy_switching, optimization_awareness

Each dimension is a float in [0, 100] and is updated via EWMA after every
session. The dimensions themselves are *measurements* of behaviour; what the
user's brain actually prefers is a *derived* signal. This module computes a
small set of human-readable "thinking styles" that the AI hint generator uses
to tailor its phrasing.

The mapping below is intentionally conservative: only when the evidence is
strong (a dimension clearly above 65 AND a counter-dimension clearly below 45)
do we commit to a specific style. Otherwise we fall back to "balanced", which
the AI prompt interprets as "use a mix of analogy + logic + concrete steps".
"""
from __future__ import annotations

from dataclasses import dataclass

from app.models.cognitive_profile import CognitiveProfile


@dataclass(frozen=True)
class LearningStyle:
    """A derived thinking-style preference for a user."""

    name: str  # one of: "analogy", "math", "experiment", "balanced"
    label: str  # human-readable label for the UI
    description: str  # one-sentence explanation for the AI prompt
    confidence: float  # 0..1 - how strongly the profile supports this style
    dominant_dimensions: list[str]  # which dimensions drove the decision


# ---------------------------------------------------------------------------
# Thresholds (kept in one place so we can tune them together)
# ---------------------------------------------------------------------------
_HIGH = 65.0   # "strongly exhibits this dimension"
_LOW = 45.0    # "weak in this dimension"
_SUPER_HIGH = 75.0  # "very strong"


def derive_learning_style(profile: CognitiveProfile) -> LearningStyle:
    """Compute the user's preferred thinking style from their cognitive profile.

    The decision is rule-based and looks at *combinations* of dimensions
    (not single dimensions in isolation) because real thinking preferences
    only emerge from patterns:

      * analogy learners tend to explore widely but struggle with strict logic
      * math/logic learners tend to plan carefully and verify rigorously
      * experiment learners retry fast and debug aggressively
      * everyone else is "balanced"
    """
    p = profile

    # --- Analogy / example-based learner ------------------------------------
    # Strong exploration + low hint dependency + low verification
    # => learner who absorbs new patterns by seeing many examples and
    #    stories, not by step-by-step logic.
    if (
        p.exploration_score >= _HIGH
        and p.hint_dependency < _LOW
        and p.verification_score < _LOW
    ):
        return LearningStyle(
            name="analogy",
            label="Analogies & Examples",
            description=(
                "This learner absorbs new patterns through concrete stories, "
                "everyday analogies, and side-by-side examples. Lead with a "
                "real-world metaphor before any abstract reasoning."
            ),
            confidence=_confidence(p.exploration_score, p.hint_dependency),
            dominant_dimensions=["exploration_score", "hint_dependency", "verification_score"],
        )

    # --- Math / logic learner -----------------------------------------------
    # Strong planning + strong verification + low strategy switching
    # => learner who reasons top-down with formal logic and checks every step.
    if (
        p.planning_score >= _HIGH
        and p.verification_score >= _HIGH
        and p.strategy_switching < _LOW
    ):
        return LearningStyle(
            name="math",
            label="Math & Formal Logic",
            description=(
                "This learner reasons with formal structure: invariants, "
                "complexity bounds, and mathematical notation. Lead with the "
                "formula or invariant, then explain how the code expresses it."
            ),
            confidence=_confidence(p.planning_score, p.verification_score),
            dominant_dimensions=["planning_score", "verification_score", "strategy_switching"],
        )

    # --- Experiment / trial-and-error learner -------------------------------
    # Strong debugging + high persistence + high retry rate (debugging freq)
    # => learner who learns by *running* things and watching them fail fast.
    if (
        p.debugging_score >= _HIGH
        and p.persistence_score >= _HIGH
        and p.optimization_awareness < _LOW
    ):
        return LearningStyle(
            name="experiment",
            label="Experiment & Iterate",
            description=(
                "This learner builds intuition by running small experiments. "
                "Suggest a tiny print/observe probe they can add right now, "
                "rather than explaining the whole theory."
            ),
            confidence=_confidence(p.debugging_score, p.persistence_score),
            dominant_dimensions=["debugging_score", "persistence_score", "optimization_awareness"],
        )

    # --- Strong planner with high optimization awareness --------------------
    # Treat them as a math-adjacent learner, but softer confidence.
    if (
        p.planning_score >= _SUPER_HIGH
        and p.optimization_awareness >= _HIGH
    ):
        return LearningStyle(
            name="math",
            label="Math & Formal Logic",
            description=(
                "This learner thinks in terms of complexity and structure. "
                "Lead with the time/space complexity of the intended approach."
            ),
            confidence=0.55,
            dominant_dimensions=["planning_score", "optimization_awareness"],
        )

    # --- Default: balanced --------------------------------------------------
    return LearningStyle(
        name="balanced",
        label="Balanced",
        description=(
            "No single dominant style yet. Use a short concrete example "
            "followed by one formal property of the solution."
        ),
        confidence=0.3,
        dominant_dimensions=[],
    )


def _confidence(*scores: float) -> float:
    """Map one or more dimension scores (each 0..100) to a confidence in [0.4, 0.95]."""
    avg = sum(scores) / len(scores)
    # 50 -> 0.40, 100 -> 0.95
    val = 0.40 + (max(0.0, avg - 50.0) / 50.0) * 0.55
    return round(min(0.95, val), 2)


# Convenience for the UI / API responses
LEARNING_STYLE_LABELS: dict[str, str] = {
    "analogy": "Analogies & Examples",
    "math": "Math & Formal Logic",
    "experiment": "Experiment & Iterate",
    "balanced": "Balanced",
}
