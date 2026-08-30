# Spec: Backend สำหรับ VR Drone Assembly Training

สร้าง backend ใหม่ด้วย FastAPI + PostgreSQL สำหรับแอป VR ฝึกประกอบโดรน (Unity/PICO)

## ภาพรวมระบบ

Unity (VR) ส่ง event มาที่ backend เฉพาะเหตุการณ์สำคัญ → backend เรียก LLM (Typhoon)
ให้ตัดสินใจและสร้างคำแนะนำ → ส่งกลับไปแสดงใน Unity

**สำคัญ:** Unity เป็นคนตรวจถูก/ผิดเอง (rule-based) แต่ **AI เป็นคนตัดสินใจว่าจะพูดอะไร**
โดยดูจากสถานการณ์ที่ส่งมา (agentic — ไม่ใช่แค่แต่งประโยคจาก template)

## Tech Stack

- FastAPI
- PostgreSQL (ใช้ SQLAlchemy)
- OpenAI-compatible client (สำหรับเรียก Typhoon)
- Python 3.10+

## โครงสร้างไฟล์ที่ต้องการ

```
drone-backend/
├── main.py           # FastAPI app + endpoints
├── config.py         # อ่านค่าจาก .env (LLM base_url, api_key, DB url)
├── database.py       # เชื่อม PostgreSQL + session
├── models.py         # SQLAlchemy models
├── schemas.py        # Pydantic request/response
├── ai.py             # เรียก LLM + system prompts ของแต่ละ agent
├── .env.example
└── requirements.txt
```

## ข้อกำหนดสำคัญ: ต้องสลับไป on-premise ได้ง่าย

ตอน dev ใช้ Typhoon API (cloud) แต่ตอน deploy จริงต้องเปลี่ยนเป็น LLM ที่ host เอง
(Ollama/vLLM ในเครื่องลูกค้า)

**ดังนั้น:**
- อย่า hardcode base_url / api_key — อ่านจาก .env ทั้งหมด
- ใช้ OpenAI-compatible client (openai SDK) เพราะทั้ง Typhoon API และ Ollama รองรับ format เดียวกัน
- เปลี่ยน on-premise = แก้แค่ .env ไม่ต้องแตะโค้ด

`.env.example` ควรมีคอมเมนต์อธิบายทั้ง 2 กรณี:
```
# --- dev: Typhoon API (cloud) ---
LLM_BASE_URL=https://api.opentyphoon.ai/v1
LLM_API_KEY=your-key-here
LLM_MODEL=typhoon-v2.5-instruct

# --- production: on-premise (Ollama) ---
# LLM_BASE_URL=http://localhost:11434/v1
# LLM_API_KEY=ollama
# LLM_MODEL=typhoon-local

DATABASE_URL=postgresql://user:password@localhost:5432/drone_training
```

## Database Models

**TrainingSession**
- id (PK)
- player_name (string)
- started_at (datetime)
- completed_at (datetime, nullable)
- completion_time (float, วินาที, nullable)
- mistake_count (int, default 0)
- score (int, nullable)
- is_complete (bool, default False)

**MistakeLog** (บันทึกความผิดพลาดแต่ละครั้ง เพื่อให้ AI วิเคราะห์ pattern ได้)
- id (PK)
- session_id (FK -> TrainingSession)
- piece_id (string) — ชิ้นที่วางผิด เช่น "Fan1"
- group_id (string) — กลุ่มของชิ้น เช่น "Fan"
- expected_group (string) — กลุ่มที่ควรประกอบตอนนั้น
- reason (string) — เหตุผล เช่น "วางผิดจุด" / "ผิดคิว" / "เสียบซ้ำ"
- occurred_at (datetime)

## Endpoints

### 1. POST /sessions
เริ่ม session ใหม่ (เรียกตอนผู้ใช้กด Start)

Request:
```json
{ "player_name": "สมชาย" }
```

Response:
```json
{ "session_id": 1, "message": "ยินดีต้อนรับ..." }
```

หมายเหตุ: message ให้ AI (Instruction Agent) สร้างข้อความต้อนรับ + บอกขั้นตอนแรก

### 2. POST /sessions/{session_id}/mistake
ผู้ใช้ประกอบผิด → บันทึก + ขอ hint จาก AI (Hint Agent)

Request:
```json
{
  "piece_id": "Fan1",
  "group_id": "Fan",
  "expected_group": "Stand",
  "reason": "ผิดคิว",
  "mistake_count": 3,
  "elapsed_time": 45.2
}
```

Response:
```json
{ "hint": "ข้อความคำใบ้จาก AI" }
```

**สำคัญ:** ส่งประวัติ mistake ของ session นี้ไปให้ AI ด้วย เพื่อให้ AI ตัดสินใจได้ว่า
- ผิดครั้งแรก → ใบ้เบาๆ
- ผิดซ้ำจุดเดิมหลายครั้ง → อธิบายละเอียดขึ้น
- ผิดหลายจุด → อธิบายภาพรวม

### 3. POST /sessions/{session_id}/stuck
ผู้ใช้ติด (ไม่ขยับนาน) → ขอความช่วยเหลือจาก AI (Hint Agent)

Request:
```json
{
  "current_group": "Stand",
  "placed_count": 1,
  "required_count": 2,
  "idle_seconds": 30,
  "elapsed_time": 60.5
}
```

Response:
```json
{ "hint": "ข้อความช่วยเหลือจาก AI" }
```

### 4. POST /sessions/{session_id}/complete
ประกอบครบ → คำนวณคะแนน + ขอสรุปจาก AI (Feedback Agent)

Request:
```json
{
  "completion_time": 180.5,
  "mistake_count": 3
}
```

Response:
```json
{
  "score": 85,
  "feedback": "สรุปผลจาก AI"
}
```

**สูตรคะแนน:** คิดจากจำนวนครั้งที่ผิดเท่านั้น (ไม่เอาเวลามาคิด)
- เริ่มที่ 100 คะแนน
- หัก 10 คะแนนต่อความผิดพลาด 1 ครั้ง
- ต่ำสุด 0

### 5. GET /sessions
ดึงรายการ session ทั้งหมด (สำหรับ Dashboard ภายหลัง)

### 6. GET /sessions/{session_id}
ดึงรายละเอียด session เดียว พร้อม mistake logs

## AI Layer (ai.py)

ใช้ LLM ตัวเดียว แต่มี system prompt ต่างกันตามบทบาท (agent):

**Instruction Agent** — บอกขั้นตอนการประกอบ ต้อนรับผู้ใช้
**Hint Agent** — ให้คำใบ้เมื่อผิด/ติด (ห้ามบอกคำตอบตรงๆ ให้ใบ้)
**Feedback Agent** — สรุปผล วิเคราะห์จุดที่ควรปรับปรุง

### ข้อกำหนดของ AI

- ตอบเป็น**ภาษาไทย** ทั้งหมด
- สั้น กระชับ (1-3 ประโยค) เพราะแสดงบนจอ VR
- น้ำเสียงเป็นครูฝึกที่ใจดี ให้กำลังใจ
- **ห้าม** บอกคำตอบตรงๆ ใน Hint Agent — ให้ใบ้เท่านั้น

### SOP (Knowledge Base) ที่ต้องใส่ใน system prompt

ลำดับการประกอบโดรน DJI Phantom 3 ที่ถูกต้อง:
1. **Stand** (ขาตั้ง) — 2 ชิ้น: Stand1, Stand2 (แต่ละชิ้นมีจุดเฉพาะ สลับไม่ได้)
2. **Gimbal** (ชุดกันสั่น) — 1 ชิ้น
3. **Camera** (กล้อง) — 1 ชิ้น
4. **Fan** (ใบพัด) — 4 ชิ้น: Fan1-4 (สลับจุดกันได้)

ต้องประกอบตามลำดับกลุ่มนี้เท่านั้น ข้ามกลุ่มไม่ได้

### Error handling

ถ้าเรียก LLM ไม่สำเร็จ (timeout/error) ให้ตอบ fallback message ภาษาไทยแทน
ไม่ให้ระบบพัง — เพราะ Unity รออยู่

## เพิ่มเติม

- เปิด CORS ให้ Unity เรียกได้
- ใส่ logging พอสมควร
- เขียน README สั้นๆ บอกวิธีรัน (setup .env, สร้าง DB, รัน uvicorn)
