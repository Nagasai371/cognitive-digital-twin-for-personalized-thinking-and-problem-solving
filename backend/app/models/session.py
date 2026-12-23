from datetime import datetime

from sqlalchemy import Integer, String, Text, Boolean, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Session(Base):
    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    problem_id: Mapped[int] = mapped_column(Integer, ForeignKey("problems.id"), nullable=False, index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")  # active/completed/abandoned
    final_submission: Mapped[str | None] = mapped_column(Text, nullable=True)
    passed_all_tests: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    total_time_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="sessions")
    problem: Mapped["Problem"] = relationship("Problem", back_populates="sessions")
    behavior_events: Mapped[list["BehaviorEvent"]] = relationship(
        "BehaviorEvent", back_populates="session", cascade="all, delete-orphan"
    )
    interventions: Mapped[list["Intervention"]] = relationship(
        "Intervention", back_populates="session", cascade="all, delete-orphan"
    )
    intervention_outcomes: Mapped[list["InterventionOutcome"]] = relationship(
        "InterventionOutcome", back_populates="session", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Session id={self.id} user_id={self.user_id} problem_id={self.problem_id} status='{self.status}'>"
