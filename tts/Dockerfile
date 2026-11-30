FROM python:3.11-slim

WORKDIR /app

# ปิดการเก็บข้อมูลการใช้งาน (telemetry) ของ onnxruntime
ENV ORT_DISABLE_TELEMETRY=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# โหลดโมเดลเสียง (ประมาณ 325 MB) ฝังไว้ใน image ตั้งแต่ตอน build ตอนรันจริงไม่ต้องต่อเน็ต
# ทำก่อน COPY server.py เพื่อให้แก้โค้ดแล้วไม่ต้องโหลดโมเดลใหม่
RUN python -c "from pythaitts import TTS; TTS(pretrained='fastthaig2p').tts('สวัสดีครับ', filename='/tmp/warmup.wav')"

COPY server.py .

CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8001"]
