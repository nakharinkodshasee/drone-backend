"""บริการแปลงข้อความเป็นเสียงไทย (FastThaiG2P) เรียกใช้ผ่าน backend เท่านั้น"""
import io
import os
import re
import tempfile
import threading
import time
from contextlib import asynccontextmanager

import numpy
import soundfile
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import Response
from pythainlp import word_tokenize
from pythaitts import TTS

MODEL = "fastthaig2p"
MAX_CHARS = 600

_engine: TTS | None = None
# ไม่ทราบว่าโมเดลใช้พร้อมกันหลาย thread ได้ไหม จึงสร้างเสียงทีละคำขอ
_lock = threading.Lock()


def expand_maiyamok(text: str) -> str:
    """แทน ๆ ด้วยคำก่อนหน้าหนึ่งคำ

    ต้องทำเองก่อนส่งให้ pythaitts เพราะตัวของไลบรารี (1.0.0) ซ้ำทั้งท่อนที่ไม่มีเว้นวรรค
    เช่น "ลองค่อยๆ" กลายเป็น "ลองค่อยลองค่อย"
    """
    first, *rest = text.split("ๆ")
    result = first
    for part in rest:
        words = [w for w in word_tokenize(result) if re.search(r"[ก-ฮA-Za-z0-9]", w)]
        if words:
            word = words[-1]
            # ตัวตัดคำรวมกริยานำหน้าไว้ด้วยในบางคำ เช่น "ดูดีๆ" ต้องอ่าน "ดูดีดี"
            for verb in ("ลอง", "ดู", "คิด"):
                if word.startswith(verb) and len(word) > len(verb):
                    word = word[len(verb):]
            result = result.rstrip() + word
        result += part
    return result


def clean_text(text: str) -> str:
    """ตัดวงเล็บอย่าง (Stand) หรือ [Welcome] ที่ไม่ควรอ่านออกเสียง และกระจาย ๆ"""
    text = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", text)
    return expand_maiyamok(re.sub(r"\s+", " ", text).strip())


def split_half(text: str) -> tuple[str, str]:
    """แบ่งข้อความเป็นสองท่อน ตัดตรงรอยต่อคำที่ใกล้กึ่งกลางที่สุด"""
    cuts, position = [], 0
    for word in word_tokenize(text)[:-1]:
        position += len(word)
        cuts.append(position)
    middle = len(text) // 2
    cut = min(cuts, key=lambda c: abs(c - middle), default=middle)
    return text[:cut].strip(), text[cut:].strip()


def _speak(engine: TTS, text: str) -> tuple[numpy.ndarray, int]:
    """สร้างเสียง ถ้าข้อความยาวเกินที่โมเดลรับได้ (510 phonemes) จะแบ่งครึ่งแล้วต่อเสียงกัน"""
    fd, path = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    try:
        engine.tts(text, filename=path)
        return soundfile.read(path, dtype="int16")
    except ValueError as error:
        if "phonemes" not in str(error) or len(text) < 2:
            raise
    finally:
        os.remove(path)
    left, right = split_half(text)
    first, rate = _speak(engine, left)
    second, _ = _speak(engine, right)
    return numpy.concatenate([first, second]), rate


def synthesize(text: str) -> tuple[bytes, float]:
    """คืน (ไฟล์ wav แบบ PCM16, เวลาที่ใช้สร้างเสียงเป็นวินาที)"""
    global _engine
    with _lock:
        if _engine is None:
            _engine = TTS(pretrained=MODEL)
        started = time.perf_counter()
        data, rate = _speak(_engine, text)
        seconds = time.perf_counter() - started
    buffer = io.BytesIO()
    soundfile.write(buffer, data, rate, format="WAV", subtype="PCM_16")
    return buffer.getvalue(), seconds


@asynccontextmanager
async def lifespan(_: FastAPI):
    synthesize("สวัสดีครับ")  # โหลดโมเดลรอไว้ คำขอแรกจะได้ไม่ช้า
    yield


app = FastAPI(title="TTS", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok", "model": MODEL}


@app.get("/tts")
def tts(text: str = Query(..., max_length=MAX_CHARS)):
    cleaned = clean_text(text)
    if not re.search(r"[ก-๙A-Za-z0-9]", cleaned):
        raise HTTPException(status_code=400, detail="ไม่มีข้อความให้อ่าน")
    audio, seconds = synthesize(cleaned)
    return Response(
        audio, media_type="audio/wav", headers={"X-Synth-Seconds": f"{seconds:.2f}"}
    )
