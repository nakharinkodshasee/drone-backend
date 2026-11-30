# VR Drone Assembly Training Backend

Backend สำหรับแอป VR ฝึกประกอบโดรน (Unity/PICO) สร้างด้วย FastAPI + PostgreSQL
ทำหน้าที่รับ event สำคัญจาก Unity แล้วเรียก LLM (Typhoon) ให้ตัดสินใจว่าจะพูดอะไรกับผู้เรียน

## Setup

### 1. ติดตั้ง dependencies

```bash
python -m venv venv
venv\Scripts\activate       # Windows
# source venv/bin/activate  # macOS/Linux
pip install -r requirements.txt
```

### 2. ตั้งค่า .env

```bash
copy .env.example .env      # Windows
# cp .env.example .env      # macOS/Linux
```

แก้ค่า `LLM_API_KEY` ให้เป็น key จริงของ Typhoon API และแก้ `DATABASE_URL` ให้ตรงกับ
PostgreSQL ของคุณ

ตอน deploy จริงที่ต้องใช้ LLM on-premise (Ollama/vLLM) ให้สลับมาใช้บล็อกคอมเมนต์
"production: on-premise" ใน `.env.example` แทน — ไม่ต้องแก้โค้ดใดๆ

### 3. สร้างฐานข้อมูล

สร้าง database เปล่าไว้ล่วงหน้าใน PostgreSQL ตามชื่อที่ระบุใน `DATABASE_URL`
(ตาราง `training_sessions` และ `mistake_logs` จะถูกสร้างอัตโนมัติตอนรัน app ครั้งแรก)

```sql
CREATE DATABASE drone_training;
```

### 4. รัน server

```bash
uvicorn main:app --reload
```

Server จะรันที่ `http://localhost:8000` เปิดดู API docs ได้ที่ `http://localhost:8000/docs`

## Endpoints

| Method | Path                          | คำอธิบาย                                   |
|--------|-------------------------------|---------------------------------------------|
| POST   | /sessions                     | เริ่ม session ใหม่                          |
| POST   | /sessions/{id}/mistake        | บันทึกความผิดพลาด + ขอ hint จาก AI          |
| POST   | /sessions/{id}/stuck          | แจ้งว่าผู้เรียนติดขัด + ขอ hint จาก AI       |
| POST   | /sessions/{id}/complete       | จบ session + คำนวณคะแนน + ขอสรุปจาก AI       |
| GET    | /sessions                     | ดึงรายการ session ทั้งหมด                   |
| GET    | /sessions/{id}                | ดึงรายละเอียด session พร้อม mistake logs     |
| GET    | /tts?text=...                 | แปลงข้อความเป็นไฟล์เสียง wav                 |

## เสียงพูด (TTS)

`docker compose up -d --build` จะรันบริการเสียงในโฟลเดอร์ `tts/` ไปด้วย
build ครั้งแรกต้องต่อเน็ตเพื่อโหลดแพ็กเกจและโมเดล FastThaiG2P (ประมาณ 325 MB)
ถ้าบริการเสียงไม่ทำงาน `/tts` จะตอบ 503 ส่วน endpoint อื่นทำงานตามปกติ

## หมายเหตุ

- ถ้าเรียก LLM ไม่สำเร็จ (timeout/error) backend จะตอบข้อความ fallback ภาษาไทยแทน
  ไม่ทำให้ request ล้มเหลว
- คะแนนคิดจากจำนวนครั้งที่ผิดเท่านั้น: เริ่มที่ 100 หัก 10 คะแนนต่อความผิดพลาด 1 ครั้ง ต่ำสุด 0
