"""Real-time micro-state detection service.

Research-grounded micro-states for an adaptive coding tutor. Each one is
detectable on a rolling 2-3 second window of behavioral signals with a
~10 second memory. The micro-state detector runs on the BACKEND based on
features the frontend streams up (NOT raw keystrokes — only derived features
like burst count, deletion ratio, pause duration, etc.).

Micro-states (from the deep research synthesis):
  thinking         - pre-edit pause 5-60s, no edits, recent productive context
  typing           - sustained burst, low deletion ratio, coherent progress
  hesitating       - rising IKI within burst, short pauses between small edits
  exploring        - burst-typing + bulk deletions >=2x with variation
  debugging        - error event + dwell on error output + targeted small edits
  rapid_progress   - high edit-distance velocity, low deletion ratio, runs pass
  stuck            - thrash (>=3 identical runs) OR pause>60s OR same error >=3x
  reflecting       - post-success: refactoring/renaming, TODO toggling

These feed up into the 8 EWMA session-level dimensions, not replace them.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.models.behavior_event import BehaviorEvent
from app.models.session import Session as SessionModel
from app.services.behavior_service import get_session_events


# Tunable thresholds - kept in one place.
PAUSE_BURST_BOUNDARY_S = 2.0      # Rosenqvist 2015 standard
THINKING_PAUSE_MIN_S = 5.0
THINKING_PAUSE_MAX_S = 60.0
STUCK_PAUSE_S = 60.0
STUCK_THRASH_COUNT = 3            # >=3 identical runs with no edit between
STUCK_SAME_ERROR_COUNT = 3
HIGH_DELETION_RATIO = 0.25        # Conijn 2019: >25-30% deletions = high load
RECENT_WINDOW_S = 10.0            # 10-second sliding window for micro-state
SESSION_MEMORY_S = 30.0           # 30-second memory for context


VALID_MICRO_STATES = {
    "thinking", "typing", "hesitating", "exploring", "debugging",
    "rapid_progress", "stuck", "reflecting", "idle",
}


@dataclass
class LiveSignals:
    """A snapshot of behavioral signals computed over the last RECENT_WINDOW_S.

    These are the *derived* features the frontend streams up. We do NOT
    accept raw keystroke timings - only aggregate counts/ratios - because
    keystroke dynamics are biometric (Shadman 2025).
    """
    # Timestamp of this snapshot (server time)
    captured_at: datetime = field(default_factory=datetime.utcnow)
    # Window length over which these signals were computed (seconds)
    window_s: float = RECENT_WINDOW_S

    # Typing signals
    keystroke_count: int = 0           # total keys in window
    burst_count: int = 0               # contiguous typing runs separated by >2s pause
    avg_inter_key_interval_ms: float = 0.0  # within bursts only
    deletion_count: int = 0            # backspace/delete events
    insertion_count: int = 0           # chars added
    deletion_ratio: float = 0.0        # deletion_count / max(1, insertion_count)
    paste_count: int = 0               # paste events detected
    paste_char_count: int = 0          # chars pasted

    # Pause signals
    pause_count: int = 0               # pauses > 2s in window
    longest_pause_s: float = 0.0
    pre_edit_pause_s: float = 0.0      # last pause that ended with an edit
    post_edit_pause_s: float = 0.0     # pause after the last edit

    # Cursor / selection signals
    cursor_move_count: int = 0         # caret repositions
    selection_count: int = 0            # text selections
    scroll_event_count: int = 0         # scroll-into-problem or in-editor scroll

    # Code structure signals
    edit_distance: int = 0              # Levenshtein-ish char delta
    comment_toggled: bool = False      # wrote or removed a # comment
    todo_inserted: bool = False         # wrote TODO/FIXME

    # Run / error signals
    run_count: int = 0                  # CODE_RUN events in window
    last_run_identical: bool = False    # last 2 runs had same code hash
    identical_run_streak: int = 0       # how many in a row
    error_count: int = 0
    test_success_count: int = 0
    unique_error_messages: int = 0      # distinct error strings seen

    # Session-level context (provided by frontend)
    session_active_s: float = 0.0
    last_run_passed: bool = False


@dataclass
class MicroState:
    """The detected micro-state at a single point in time."""
    state: str = "idle"
    confidence: float = 0.0
    reason: str = ""
    dominant_signals: list[str] = field(default_factory=list)
    suggested_action: str = "observe"  # observe | nudge | hint | celebrate | none
    # ZPD edge flag - true when the student is at the boundary of independent capability
    at_zpd_edge: bool = False
    # Cognitive load proxy (0..1) - high values = high load
    cognitive_load: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "confidence": round(self.confidence, 2),
            "reason": self.reason,
            "dominant_signals": self.dominant_signals,
            "suggested_action": self.suggested_action,
            "at_zpd_edge": self.at_zpd_edge,
            "cognitive_load": round(self.cognitive_load, 2),
        }


def detect_micro_state(signals: LiveSignals, recent_state_history: list[str] | None = None) -> MicroState:
    """Detect the current micro-state from live signals.

    Detection is rule-based and uses conjunctions of signals (never a single
    feature in isolation), because the literature is clear that single-signal
    classification has poor precision.

    The function returns a MicroState with the most likely label + confidence +
    a suggested action the UI can take.
    """
    s = signals
    dominant: list[str] = []
    history = recent_state_history or []

    # ----- Compute composite indicators ----------------------------------
    total_events = (
        s.keystroke_count + s.run_count + s.cursor_move_count +
        s.selection_count + s.error_count
    )
    has_recent_activity = total_events > 0
    is_idle = (
        s.keystroke_count == 0 and s.run_count == 0 and
        s.cursor_move_count == 0 and s.selection_count == 0
    )

    # Cognitive load proxy: high deletion ratio + paste-driven + long pauses
    # all raise load. Calibrated to ~[0,1].
    load = 0.0
    if s.deletion_ratio > HIGH_DELETION_RATIO:
        load += min(0.4, s.deletion_ratio * 0.5)
    if s.longest_pause_s > 30:
        load += 0.2
    elif s.longest_pause_s > 10:
        load += 0.1
    if s.paste_count > 0 and s.paste_char_count > 200:
        load += 0.2  # bulk paste = high extraneous load
    load = min(1.0, load)

    # ----- Signal: stuck (thrashing) -------------------------------------
    # >=3 identical runs in a row, OR same error >=3 times, OR long pause >60s
    if s.identical_run_streak >= STUCK_THRASH_COUNT:
        dominant.append("identical_run_streak")
        return MicroState(
            state="stuck",
            confidence=0.85,
            reason=f"Pressed Run {s.identical_run_streak} times in a row with no code changes.",
            dominant_signals=dominant,
            suggested_action="hint",
            cognitive_load=load,
        )
    if s.unique_error_messages == 1 and s.error_count >= STUCK_SAME_ERROR_COUNT:
        dominant.append("same_error_repeated")
        return MicroState(
            state="stuck",
            confidence=0.8,
            reason=f"Same error hit {s.error_count} times - the user is in a debugging loop.",
            dominant_signals=dominant,
            suggested_action="hint",
            cognitive_load=max(load, 0.6),
        )
    if s.pre_edit_pause_s > STUCK_PAUSE_S and s.keystroke_count == 0 and s.run_count == 0:
        dominant.append("long_idle")
        return MicroState(
            state="stuck",
            confidence=0.7,
            reason=f"No activity for {int(s.pre_edit_pause_s)}s - the learner appears frozen.",
            dominant_signals=dominant,
            suggested_action="hint",
            cognitive_load=max(load, 0.5),
        )

    # ----- Signal: rapid_progress (flow) ----------------------------------
    # High edit distance, low deletion ratio, runs passing, low pause
    if (
        s.edit_distance > 50
        and s.deletion_ratio < 0.15
        and s.test_success_count > 0
        and s.error_count == 0
        and s.longest_pause_s < 10
    ):
        dominant.extend(["high_edit_distance", "low_deletion", "passing_runs"])
        return MicroState(
            state="rapid_progress",
            confidence=0.8,
            reason="High-velocity edits, low deletion rate, tests passing - flow state.",
            dominant_signals=dominant,
            suggested_action="none",
            at_zpd_edge=False,
            cognitive_load=max(0.0, load - 0.2),
        )

    # ----- Signal: debugging (active verification loop) -------------------
    # Error present + cursor moves (re-reading) + small targeted edits + re-run
    if (
        s.error_count > 0
        and s.run_count > 0
        and s.cursor_move_count >= 2
        and s.edit_distance < 30
    ):
        dominant.extend(["error_present", "re_reading", "small_targeted_edits"])
        return MicroState(
            state="debugging",
            confidence=0.75,
            reason="Active verification: error present, re-reading code, small targeted edits.",
            dominant_signals=dominant,
            suggested_action="observe",
            at_zpd_edge=True,
            cognitive_load=max(load, 0.4),
        )

    # ----- Signal: reflecting (post-success metacognition) ---------------
    # Recent success + refactoring signals (cursor moves, comment toggling,
    # low edit distance, no new errors)
    if (
        s.last_run_passed
        and s.cursor_move_count >= 2
        and s.comment_toggled
        and s.error_count == 0
        and s.edit_distance < 30
    ):
        dominant.extend(["post_success", "comment_toggled", "low_edit_distance"])
        return MicroState(
            state="reflecting",
            confidence=0.65,
            reason="Post-success refactoring with comment toggling - deliberate reflection.",
            dominant_signals=dominant,
            suggested_action="celebrate",
            at_zpd_edge=False,
            cognitive_load=load,
        )

    # ----- Signal: exploring (productive discovery) ----------------------
    # Burst-typing + bulk deletions >=2x with variation, OR frequent small runs
    # with edits between them.
    if s.burst_count >= 2 and s.deletion_count > 5 and s.edit_distance > 30:
        dominant.extend(["multiple_bursts", "bulk_deletions", "high_edit_distance"])
        return MicroState(
            state="exploring",
            confidence=0.7,
            reason="Multiple typing bursts with bulk deletions - productive exploration.",
            dominant_signals=dominant,
            suggested_action="observe",
            at_zpd_edge=True,
            cognitive_load=max(load, 0.3),
        )

    # ----- Signal: hesitating (confidence wavering) ----------------------
    # Short pauses between small edits, rising IKI, moderate deletions
    if (
        s.pause_count >= 2
        and s.keystroke_count > 0
        and s.deletion_ratio > 0.15
        and s.longest_pause_s < 15
    ):
        dominant.extend(["frequent_short_pauses", "moderate_deletions"])
        return MicroState(
            state="hesitating",
            confidence=0.6,
            reason="Short pauses between small edits with moderate deletions - confidence wavering.",
            dominant_signals=dominant,
            suggested_action="observe",
            at_zpd_edge=True,
            cognitive_load=max(load, 0.3),
        )

    # ----- Signal: thinking (productive planning) ------------------------
    # Pre-edit pause 5-60s, no edits, no runs, recent productive context.
    if (
        THINKING_PAUSE_MIN_S <= s.pre_edit_pause_s <= THINKING_PAUSE_MAX_S
        and s.keystroke_count == 0
        and s.run_count == 0
    ):
        dominant.append("productive_pre_edit_pause")
        return MicroState(
            state="thinking",
            confidence=0.65,
            reason=f"Productive pause of {int(s.pre_edit_pause_s)}s before next action.",
            dominant_signals=dominant,
            suggested_action="observe",
            at_zpd_edge=True,
            cognitive_load=load,
        )

    # ----- Signal: typing (fluent execution) -----------------------------
    # Sustained burst, low deletion ratio, coherent progress.
    if (
        s.keystroke_count > 30
        and s.deletion_ratio < 0.15
        and s.pause_count <= 1
    ):
        dominant.extend(["sustained_burst", "low_deletion", "few_pauses"])
        return MicroState(
            state="typing",
            confidence=0.7,
            reason="Sustained fluent typing with low deletion rate - executing a plan.",
            dominant_signals=dominant,
            suggested_action="none",
            at_zpd_edge=False,
            cognitive_load=load,
        )

    # ----- Signal: idle --------------------------------------------------
    if is_idle and s.session_active_s > 5:
        # If we just started, this is "preparing"; if long, this is "stuck"
        if s.session_active_s > 180:
            return MicroState(
                state="stuck",
                confidence=0.6,
                reason="Long session with no activity yet - blank-screen freeze.",
                dominant_signals=["long_no_activity"],
                suggested_action="hint",
                cognitive_load=0.5,
            )
        return MicroState(
            state="idle",
            confidence=0.5,
            reason="No recent activity.",
            dominant_signals=[],
            suggested_action="observe",
            cognitive_load=0.0,
        )

    # ----- Fallback: low confidence "active" ----------------------------
    return MicroState(
        state="active",
        confidence=0.3,
        reason="Active but no clear pattern detected.",
        dominant_signals=dominant,
        suggested_action="observe",
        cognitive_load=load,
    )


# ---------------------------------------------------------------------------
# Session-scoped micro-state buffer + dimension feed
# ---------------------------------------------------------------------------
# Per-session rolling history of (timestamp, state) for trend analysis.
# Bounded to last N entries to keep memory stable.
_MAX_HISTORY = 240  # ~8 minutes at 2s cadence

_session_state_history: dict[int, deque] = {}
_session_state_distribution: dict[int, dict[str, int]] = {}


def record_micro_state(session_id: int, state: str, captured_at: datetime | None = None) -> None:
    """Record a detected micro-state into the session's rolling history.

    This is what feeds UP into the 8 EWMA dimensions - we accumulate the
    distribution of micro-states over a session, and update_profile uses
    that distribution as additional features.
    """
    if session_id not in _session_state_history:
        _session_state_history[session_id] = deque(maxlen=_MAX_HISTORY)
        _session_state_distribution[session_id] = {}
    _session_state_history[session_id].append((captured_at or datetime.utcnow(), state))
    _session_state_distribution[session_id][state] = _session_state_distribution[session_id].get(state, 0) + 1


def get_session_state_history(session_id: int) -> list[dict[str, Any]]:
    """Return the rolling micro-state history for a session."""
    history = _session_state_history.get(session_id)
    if history is None:
        return []
    return [
        {"captured_at": ts.isoformat(), "state": st}
        for ts, st in history
    ]


def get_session_state_distribution(session_id: int) -> dict[str, float]:
    """Return the normalized distribution of micro-states over the session."""
    dist = _session_state_distribution.get(session_id, {})
    total = sum(dist.values()) or 1
    return {k: round(v / total, 3) for k, v in dist.items()}


def clear_session_state(session_id: int) -> None:
    """Drop the in-memory micro-state buffer for a session (call on session end)."""
    _session_state_history.pop(session_id, None)
    _session_state_distribution.pop(session_id, None)
