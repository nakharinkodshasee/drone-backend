from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from database import Base


class TrainingSession(Base):
    __tablename__ = "training_sessions"

    id = Column(Integer, primary_key=True, index=True)
    player_name = Column(String, nullable=False)
    started_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    completed_at = Column(DateTime, nullable=True)
    completion_time = Column(Float, nullable=True)
    mistake_count = Column(Integer, default=0, nullable=False)
    score = Column(Integer, nullable=True)
    is_complete = Column(Boolean, default=False, nullable=False)

    mistakes = relationship(
        "MistakeLog", back_populates="session", cascade="all, delete-orphan"
    )


class MistakeLog(Base):
    __tablename__ = "mistake_logs"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("training_sessions.id"), nullable=False)
    piece_id = Column(String, nullable=False)
    group_id = Column(String, nullable=False)
    expected_group = Column(String, nullable=False)
    reason = Column(String, nullable=False)
    occurred_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    session = relationship("TrainingSession", back_populates="mistakes")
