from datetime import datetime

from sqlalchemy import Integer, String, Text, Float, Boolean, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


VALID_STRATEGIES = [
    "DIRECT_HINT",
    "CONCEPTUAL_HINT",
    "QUESTION_BASED_GUIDANCE",
    "STEP_BY_STEP_GUIDANCE",
    "DEBUGGING_GUIDANCE",
    "EXAMPLE_BASED_GUIDANCE",
    "NO_INTERVENTION",
]


class Intervention(Base):
    __tablename__ = "interventions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(Integer, ForeignKey("sessions.id"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    strategy: Mapped[str] = mapped_column(String(50), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    session: Mapped["Session"] = relationship("Session", back_populates="interventions")
    user: Mapped["User"] = relationship("User", back_populates="interventions")
    outcomes: Mapped[list["InterventionOutcome"]] = relationship(
        "InterventionOutcome", back_populates="intervention", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Intervention id={self.id} strategy='{self.strategy}' confidence={self.confidence}>"


class InterventionOutcome(Base):
    __tablename__ = "intervention_outcomes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    intervention_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("interventions.id"), nullable=False, index=True
    )
    session_id: Mapped[int] = mapped_column(Integer, ForeignKey("sessions.id"), nullable=False, index=True)
    user_solved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    time_after_intervention: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    errors_after_intervention: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    another_hint_requested: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    strategy_changed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reward: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    intervention: Mapped["Intervention"] = relationship("Intervention", back_populates="outcomes")
    session: Mapped["Session"] = relationship("Session", back_populates="intervention_outcomes")

    def __repr__(self) -> str:
        return f"<InterventionOutcome id={self.id} reward={self.reward}>"
