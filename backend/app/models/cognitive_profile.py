from datetime import datetime

from sqlalchemy import Integer, Float, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class CognitiveProfile(Base):
    __tablename__ = "cognitive_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False, unique=True, index=True
    )
    planning_score: Mapped[float] = mapped_column(Float, default=50.0, nullable=False)
    debugging_score: Mapped[float] = mapped_column(Float, default=50.0, nullable=False)
    persistence_score: Mapped[float] = mapped_column(Float, default=50.0, nullable=False)
    exploration_score: Mapped[float] = mapped_column(Float, default=50.0, nullable=False)
    verification_score: Mapped[float] = mapped_column(Float, default=50.0, nullable=False)
    hint_dependency: Mapped[float] = mapped_column(Float, default=50.0, nullable=False)
    strategy_switching: Mapped[float] = mapped_column(Float, default=50.0, nullable=False)
    optimization_awareness: Mapped[float] = mapped_column(Float, default=50.0, nullable=False)
    sessions_completed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_hints_requested: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_problems_attempted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_problems_solved: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="cognitive_profile")
    history: Mapped[list["CognitiveProfileHistory"]] = relationship(
        "CognitiveProfileHistory", back_populates="profile", cascade="all, delete-orphan",
        foreign_keys="CognitiveProfileHistory.profile_id"
    )

    def __repr__(self) -> str:
        return f"<CognitiveProfile id={self.id} user_id={self.user_id}>"


class CognitiveProfileHistory(Base):
    __tablename__ = "cognitive_profile_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    profile_id: Mapped[int] = mapped_column(Integer, ForeignKey("cognitive_profiles.id"), nullable=False, index=True)
    planning_score: Mapped[float] = mapped_column(Float, nullable=False)
    debugging_score: Mapped[float] = mapped_column(Float, nullable=False)
    persistence_score: Mapped[float] = mapped_column(Float, nullable=False)
    exploration_score: Mapped[float] = mapped_column(Float, nullable=False)
    verification_score: Mapped[float] = mapped_column(Float, nullable=False)
    hint_dependency: Mapped[float] = mapped_column(Float, nullable=False)
    strategy_switching: Mapped[float] = mapped_column(Float, nullable=False)
    optimization_awareness: Mapped[float] = mapped_column(Float, nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    profile: Mapped["CognitiveProfile"] = relationship("CognitiveProfile", back_populates="history", foreign_keys=[profile_id])

    def __repr__(self) -> str:
        return f"<CognitiveProfileHistory id={self.id} user_id={self.user_id} recorded_at={self.recorded_at}>"
