from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


# --- Sessions ---


class SessionCreateRequest(BaseModel):
    player_name: str


class SessionCreateResponse(BaseModel):
    session_id: int
    message: str


# --- Mistake ---


class MistakeRequest(BaseModel):
    piece_id: str
    group_id: str
    expected_group: str
    reason: str
    mistake_count: int
    elapsed_time: float


class HintResponse(BaseModel):
    hint: str


# --- Stuck ---


class StuckRequest(BaseModel):
    current_group: str
    placed_count: int
    required_count: int
    idle_seconds: float
    elapsed_time: float


# --- Complete ---


class CompleteRequest(BaseModel):
    completion_time: float
    mistake_count: int


class CompleteResponse(BaseModel):
    score: int
    feedback: str


# --- Read models ---


class MistakeLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    piece_id: str
    group_id: str
    expected_group: str
    reason: str
    occurred_at: datetime


class SessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    player_name: str
    started_at: datetime
    completed_at: Optional[datetime] = None
    completion_time: Optional[float] = None
    mistake_count: int
    score: Optional[int] = None
    is_complete: bool


class SessionDetailOut(SessionOut):
    mistakes: list[MistakeLogOut] = []
