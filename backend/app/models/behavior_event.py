from datetime import datetime

from sqlalchemy import Integer, String, DateTime, ForeignKey, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


VALID_EVENT_TYPES = [
    "SESSION_START",
    "PROBLEM_VIEW",
    "CODE_EDIT",
    "CODE_RUN",
    "COMPILATION_ERROR",
    "TEST_FAILURE",
    "TEST_SUCCESS",
    "HINT_REQUEST",
    "HINT_VIEW",
    "HINT_FEEDBACK",
    "SUBMISSION",
    "SUBMISSION_SUCCESS",
    "SUBMISSION_FAILURE",
    "SESSION_END",
    "STRATEGY_CHANGE",
]


class BehaviorEvent(Base):
    __tablename__ = "behavior_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(Integer, ForeignKey("sessions.id"), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    metadata_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    # Relationships
    session: Mapped["Session"] = relationship("Session", back_populates="behavior_events")

    def __repr__(self) -> str:
        return f"<BehaviorEvent id={self.id} session_id={self.session_id} type='{self.event_type}'>"
