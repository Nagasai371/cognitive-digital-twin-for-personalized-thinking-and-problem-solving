from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.models.behavior_event import BehaviorEvent, VALID_EVENT_TYPES


def record_event(
    db: Session,
    session_id: int,
    event_type: str,
    metadata: dict[str, Any] | None = None,
) -> BehaviorEvent:
    """Record a single behavior event. Auto-sets the timestamp to UTC now."""
    if event_type not in VALID_EVENT_TYPES:
        raise ValueError(
            f"Invalid event_type '{event_type}'. Must be one of: {VALID_EVENT_TYPES}"
        )

    event = BehaviorEvent(
        session_id=session_id,
        event_type=event_type,
        timestamp=datetime.now(timezone.utc).replace(tzinfo=None),
        metadata_json=metadata,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def get_session_events(db: Session, session_id: int) -> list[BehaviorEvent]:
    """Get all behavior events for a session, ordered by timestamp."""
    return (
        db.query(BehaviorEvent)
        .filter(BehaviorEvent.session_id == session_id)
        .order_by(BehaviorEvent.timestamp.asc())
        .all()
    )


def batch_record_events(
    db: Session, events: list[dict[str, Any]]
) -> list[BehaviorEvent]:
    """Record multiple behavior events in a single transaction. Each event dict must have
    session_id, event_type, and optionally metadata_json."""
    created_events: list[BehaviorEvent] = []
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    for evt_data in events:
        event_type = evt_data.get("event_type", "")
        if event_type not in VALID_EVENT_TYPES:
            raise ValueError(
                f"Invalid event_type '{event_type}'. Must be one of: {VALID_EVENT_TYPES}"
            )

        event = BehaviorEvent(
            session_id=evt_data["session_id"],
            event_type=event_type,
            timestamp=now,
            metadata_json=evt_data.get("metadata_json"),
        )
        db.add(event)
        created_events.append(event)

    db.commit()
    for e in created_events:
        db.refresh(e)

    return created_events


def count_events_by_type(
    db: Session, session_id: int, event_type: str
) -> int:
    """Count events of a specific type in a session."""
    return (
        db.query(BehaviorEvent)
        .filter(
            BehaviorEvent.session_id == session_id,
            BehaviorEvent.event_type == event_type,
        )
        .count()
    )
