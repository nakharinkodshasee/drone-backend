import logging
from datetime import datetime

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from sqlalchemy.orm import Session
from fastapi import Depends

import ai
import models
from config import settings
from database import Base, engine, get_db
from schemas import (
    CompleteRequest,
    CompleteResponse,
    HintResponse,
    MistakeLogOut,
    MistakeRequest,
    SessionCreateRequest,
    SessionCreateResponse,
    SessionDetailOut,
    SessionOut,
    StuckRequest,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("main")

TTS_TIMEOUT_SECONDS = 20.0

Base.metadata.create_all(bind=engine)

app = FastAPI(title="VR Drone Assembly Training Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _get_session_or_404(db: Session, session_id: int) -> models.TrainingSession:
    session = (
        db.query(models.TrainingSession)
        .filter(models.TrainingSession.id == session_id)
        .first()
    )
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return session


def _mistake_history(db: Session, session_id: int) -> list[dict]:
    history = (
        db.query(models.MistakeLog)
        .filter(models.MistakeLog.session_id == session_id)
        .order_by(models.MistakeLog.occurred_at)
        .all()
    )
    return [
        {
            "piece_id": m.piece_id,
            "group_id": m.group_id,
            "expected_group": m.expected_group,
            "reason": m.reason,
        }
        for m in history
    ]


@app.post("/sessions", response_model=SessionCreateResponse)
def create_session(payload: SessionCreateRequest, db: Session = Depends(get_db)):
    player_name = ai.sanitize_player_name(payload.player_name)
    session = models.TrainingSession(player_name=player_name)
    db.add(session)
    db.commit()
    db.refresh(session)

    logger.info("Session %s started for player %s", session.id, session.player_name)
    message = ai.generate_welcome_message(player_name)

    return SessionCreateResponse(session_id=session.id, message=message)


@app.post("/sessions/{session_id}/mistake", response_model=HintResponse)
def report_mistake(
    session_id: int, payload: MistakeRequest, db: Session = Depends(get_db)
):
    session = _get_session_or_404(db, session_id)

    history_dicts = _mistake_history(db, session_id)

    mistake = models.MistakeLog(
        session_id=session_id,
        piece_id=payload.piece_id,
        group_id=payload.group_id,
        expected_group=payload.expected_group,
        reason=payload.reason,
    )
    db.add(mistake)

    session.mistake_count = payload.mistake_count
    db.commit()

    logger.info(
        "Mistake logged for session %s: piece=%s reason=%s",
        session_id,
        payload.piece_id,
        payload.reason,
    )

    hint = ai.generate_mistake_hint(payload.model_dump(), history_dicts)
    return HintResponse(hint=hint)


@app.post("/sessions/{session_id}/stuck", response_model=HintResponse)
def report_stuck(
    session_id: int, payload: StuckRequest, db: Session = Depends(get_db)
):
    _get_session_or_404(db, session_id)

    logger.info(
        "Session %s stuck on group=%s idle=%ss",
        session_id,
        payload.current_group,
        payload.idle_seconds,
    )

    hint = ai.generate_stuck_hint(payload.model_dump())
    return HintResponse(hint=hint)


@app.post("/sessions/{session_id}/complete", response_model=CompleteResponse)
def complete_session(
    session_id: int, payload: CompleteRequest, db: Session = Depends(get_db)
):
    session = _get_session_or_404(db, session_id)

    score = max(0, 100 - payload.mistake_count * 10)

    session.completed_at = datetime.utcnow()
    session.completion_time = payload.completion_time
    session.mistake_count = payload.mistake_count
    session.score = score
    session.is_complete = True
    db.commit()

    logger.info(
        "Session %s completed: score=%s mistakes=%s time=%ss",
        session_id,
        score,
        payload.mistake_count,
        payload.completion_time,
    )

    feedback = ai.generate_feedback(
        score,
        payload.mistake_count,
        _mistake_history(db, session_id),
    )
    return CompleteResponse(score=score, feedback=feedback)


@app.get("/tts")
def text_to_speech(text: str = Query(..., max_length=600)):
    """ส่งต่อไปบริการเสียง แล้วคืนไฟล์ wav ให้ Unity (ใช้พอร์ตเดียวกับ API)"""
    try:
        result = httpx.get(
            f"{settings.tts_url}/tts",
            params={"text": text},
            timeout=TTS_TIMEOUT_SECONDS,
            trust_env=False,
        )
    except httpx.HTTPError as error:
        logger.warning("TTS service unreachable: %s", type(error).__name__)
        raise HTTPException(status_code=503, detail="TTS service unavailable")

    if result.status_code != 200:
        logger.warning("TTS service returned %s", result.status_code)
        status = 400 if result.status_code in (400, 422) else 503
        raise HTTPException(status_code=status, detail="TTS failed")

    return Response(result.content, media_type="audio/wav")


@app.get("/sessions", response_model=list[SessionOut])
def list_sessions(db: Session = Depends(get_db)):
    return db.query(models.TrainingSession).order_by(models.TrainingSession.id).all()


@app.get("/sessions/{session_id}", response_model=SessionDetailOut)
def get_session(session_id: int, db: Session = Depends(get_db)):
    return _get_session_or_404(db, session_id)
