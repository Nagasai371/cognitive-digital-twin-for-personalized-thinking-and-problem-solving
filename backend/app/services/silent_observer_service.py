"""Silent observer: detects when a learner is stuck without them asking.

The user's vision: the workspace runs silent background timers and counters.
If a learner freezes for ~2 minutes OR hits Run 3 times with the exact same
error, the app instantly notices they are stuck and slides in a hint card.

This module is *pure state derivation* - it does not write to the database
itself. The route layer is responsible for recording any events and creating
interventions based on what this observer reports.

Stuck signals (any one is enough):

  1. IDLE_FREEZE         - no events of any kind for > IDLE_THRESHOLD_S seconds
  2. STUCK_LOOP           - the same error message has appeared >= 3 times
                            in the last 10 events, with at least 2 CODE_RUN
                            events between them
  3. RUN_NO_PROGRESS      - >= 4 CODE_RUN events in the last 60 seconds with
                            no TEST_SUCCESS in between
  4. REPEATED_FAILURES   - >= 3 distinct TEST_FAILURE events in the last 30s
  5. LONG_NO_CODE        - the session has been active for > 3 minutes and
                            the user has not made any CODE_RUN yet (still
                            staring at a blank screen)

The observer also reports when NOT to intervene:
  - if the last intervention was created < COOLDOWN_S seconds ago
  - if the user is making rapid progress (recent TEST_SUCCESS, low errors)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.models.behavior_event import BehaviorEvent
from app.models.intervention import Intervention
from app.models.session import Session as SessionModel
from app.services.behavior_service import get_session_events


# Tunable thresholds - kept in one place so the team can experiment with them.
IDLE_THRESHOLD_S = 90.0          # ~1.5 minutes of total silence
LONG_NO_CODE_S = 180.0           # 3 minutes since SESSION_START with no CODE_RUN
STUCK_LOOP_SAME_ERROR_COUNT = 3
RUN_NO_PROGRESS_RUNS = 4
RUN_NO_PROGRESS_WINDOW_S = 60.0
REPEATED_FAILURES_COUNT = 3
REPEATED_FAILURES_WINDOW_S = 30.0
COOLDOWN_S = 75.0                 # don't auto-intervene again within this window


@dataclass
class ObservationResult:
    """The silent observer's verdict on a session at a single point in time."""

    is_stuck: bool = False
    signal: str = "none"  # one of the keys below, or "none"
    reason: str = ""
    last_event_age_s: float = 0.0
    seconds_since_last_intervention_s: float | None = None
    in_cooldown: bool = False
    recent_error_message: str | None = None
    # Which triggering behavior events were observed (for logging / debugging)
    trigger_events: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "is_stuck": self.is_stuck,
            "signal": self.signal,
            "reason": self.reason,
            "last_event_age_s": round(self.last_event_age_s, 1),
            "seconds_since_last_intervention_s": (
                round(self.seconds_since_last_intervention_s, 1)
                if self.seconds_since_last_intervention_s is not None else None
            ),
            "in_cooldown": self.in_cooldown,
            "recent_error_message": self.recent_error_message,
        }


def observe(db: Session, session_id: int, now: datetime | None = None) -> ObservationResult:
    """Run the silent observer against a session and return its verdict.

    The function never raises - any internal error is treated as "not stuck".
    """
    result = ObservationResult()

    try:
        events = get_session_events(db, session_id)
        session = db.query(SessionModel).filter(SessionModel.id == session_id).first()

        if session is None or session.status != "active":
            return result

        now = now or datetime.utcnow()

        # ----- Cooldown check -------------------------------------------------
        last_intervention = (
            db.query(Intervention)
            .filter(Intervention.session_id == session_id)
            .order_by(Intervention.created_at.desc())
            .first()
        )
        if last_intervention is not None:
            gap = (now - last_intervention.created_at).total_seconds()
            result.seconds_since_last_intervention_s = gap
            if gap < COOLDOWN_S:
                result.in_cooldown = True

        if not events:
            # Session was just started - no events recorded yet.
            session_age = (now - session.started_at).total_seconds()
            result.last_event_age_s = session_age
            if session_age > LONG_NO_CODE_S:
                result.is_stuck = True
                result.signal = "long_no_code"
                result.reason = (
                    "The learner has been looking at a blank screen for over "
                    "3 minutes. Likely frozen at the start."
                )
            return result

        # ----- Last-event age -------------------------------------------------
        last_event = events[-1]
        result.last_event_age_s = (now - last_event.timestamp).total_seconds()

        # ----- Signal 1: IDLE_FREEZE -----------------------------------------
        if result.last_event_age_s > IDLE_THRESHOLD_S:
            result.is_stuck = True
            result.signal = "idle_freeze"
            result.reason = (
                f"No activity for {int(result.last_event_age_s)} seconds. "
                "The learner appears frozen."
            )
            result.trigger_events = [
                {"event_id": last_event.id, "type": last_event.event_type}
            ]
            # Don't return yet - cooldown still needs to be respected.

        # ----- Build the recent-window views ---------------------------------
        recent_10 = events[-10:] if len(events) >= 10 else events
        recent_60s = [
            e for e in events
            if (now - e.timestamp).total_seconds() <= 60.0
        ]
        recent_30s = [
            e for e in events
            if (now - e.timestamp).total_seconds() <= 30.0
        ]

        # ----- Signal 2: STUCK_LOOP (same error repeated) --------------------
        error_messages: list[str] = []
        for e in recent_10:
            if e.event_type in ("COMPILATION_ERROR", "TEST_FAILURE"):
                msg = ""
                if e.metadata_json:
                    msg = (
                        e.metadata_json.get("error_message")
                        or e.metadata_json.get("first_error")
                        or ""
                    )
                error_messages.append(msg.strip())

        if error_messages:
            from collections import Counter
            counter = Counter(error_messages)
            most_common_msg, most_common_count = counter.most_common(1)[0]
            runs_between = sum(1 for e in recent_10 if e.event_type == "CODE_RUN")
            if (
                most_common_count >= STUCK_LOOP_SAME_ERROR_COUNT
                and runs_between >= 2
                and most_common_msg
            ):
                if not result.is_stuck:
                    result.is_stuck = True
                    result.signal = "stuck_loop"
                    result.reason = (
                        f"The learner has hit the same error "
                        f"{most_common_count} times in the last 10 events. "
                        "They are stuck in a debugging loop."
                    )
                    result.recent_error_message = most_common_msg

        # ----- Signal 3: RUN_NO_PROGRESS -------------------------------------
        if not result.is_stuck:
            recent_runs = [e for e in recent_60s if e.event_type == "CODE_RUN"]
            recent_success = any(e.event_type == "TEST_SUCCESS" for e in recent_60s)
            if len(recent_runs) >= RUN_NO_PROGRESS_RUNS and not recent_success:
                result.is_stuck = True
                result.signal = "run_no_progress"
                result.reason = (
                    f"{len(recent_runs)} Run presses in the last 60 seconds "
                    "without a single passing test."
                )

        # ----- Signal 4: REPEATED_FAILURES -----------------------------------
        if not result.is_stuck:
            recent_failures = [
                e for e in recent_30s if e.event_type == "TEST_FAILURE"
            ]
            if len(recent_failures) >= REPEATED_FAILURES_COUNT:
                result.is_stuck = True
                result.signal = "repeated_failures"
                result.reason = (
                    f"{len(recent_failures)} failing runs in the last 30 seconds."
                )

        # ----- Signal 5: LONG_NO_CODE ----------------------------------------
        if not result.is_stuck:
            has_any_run = any(e.event_type == "CODE_RUN" for e in events)
            session_age = (now - session.started_at).total_seconds()
            if not has_any_run and session_age > LONG_NO_CODE_S:
                result.is_stuck = True
                result.signal = "long_no_code"
                result.reason = (
                    f"{int(session_age)} seconds into the session and the "
                    "learner has not pressed Run once yet."
                )

        # ----- Respect cooldown: if we are in cooldown, downgrade is_stuck --
        if result.is_stuck and result.in_cooldown:
            # Stay "not stuck" - the previous hint is still on screen.
            result.is_stuck = False
            result.signal = "cooldown"
            result.reason = (
                "Stuck signal detected but a hint was shown recently; "
                "waiting for the cooldown to expire."
            )

        return result

    except Exception:
        # The observer must never break the workspace.
        return result
