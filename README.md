# VR Drone Assembly Training Backend

Backend สำหรับแอป VR ฝึกประกอบโดรน (Unity/PICO) สร้างด้วย FastAPI + SQLite
ทำหน้าที่รับ event สำคัญจาก Unity แล้วเรียก LLM (Typhoon บน Ollama) ให้ตัดสินใจว่าจะพูดอะไรกับผู้เรียน

**รับช่วงดูแลโปรเจกต์ต่อ หรือติดตั้งเครื่องใหม่: อ่าน [HANDOVER.md](HANDOVER.md)**

## Setup แบบย่อ

ต้องมี Docker Desktop และ Ollama

```powershell
ollama pull scb10x/typhoon2.5-qwen3-4b
Copy-Item .env.example .env
New-Item -ItemType File training.db   # ต้องสร้างก่อน ไม่งั้น Docker จะสร้างเป็นโฟลเดอร์
docker compose up -d --build
```

เปิดดู API docs ได้ที่ `http://localhost:8000/docs`
(ตาราง `training_sessions` และ `mistake_logs` สร้างอัตโนมัติตอนรันครั้งแรก)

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
