# คู่มือรับช่วงโปรเจกต์ VR ฝึกประกอบโดรน

เอกสารนี้สำหรับคนที่รับช่วงดูแลต่อ ทำตามได้ด้วยตัวเองตั้งแต่เครื่องเปล่า
คำสั่งทั้งหมดใช้กับ Windows PowerShell

## 1. ภาพรวม

```
แว่น PICO (เกม Unity)
      │  HTTP ผ่าน Wi-Fi/LAN พอร์ต 8000
      ▼
คอมที่รันเซิร์ฟ
  ├─ Docker: backend (FastAPI + SQLite)  พอร์ต 8000
  ├─ Docker: tts (แปลงข้อความเป็นเสียง)   ใช้ภายใน Docker เท่านั้น
  └─ Ollama (ติดตั้งบน Windows ตรงๆ)      โมเดล Typhoon ภาษาไทย
```

- เกมตรวจเองว่าวางชิ้นส่วนถูกหรือผิด ส่วน AI แค่แต่งคำพูด
- ถ้าเซิร์ฟล่ม เกมยังเล่นต่อได้ แค่ไม่มีข้อความและเสียงจาก AI
- ลำดับการประกอบ: Stand → Gimbal → Camera → Fan
- คะแนน: เริ่ม 100 หัก 10 ต่อความผิด 1 ครั้ง ต่ำสุด 0

| Repo | เนื้อหา |
|---|---|
| https://github.com/nakharinkodshasee/drone-backend | เซิร์ฟเวอร์ (โฟลเดอร์นี้) |
| https://github.com/nakharinkodshasee/VRAssembling | โปรเจกต์ Unity |

## 2. สเปกคอมที่รันเซิร์ฟ

- RAM 16 GB ขึ้นไป (โมเดล AI ใช้ราว 3.2 GB บริการ Docker ราว 1.6 GB)
- การ์ดจอ NVIDIA VRAM 6 GB ขึ้นไปจะตอบเร็ว (วัดบน RTX 4060 Ti ได้ราว 0.6 วินาที)
- ไม่มีการ์ดจอก็รันได้ แต่ AI ตอบช้าหลายวินาที (วัดบน Ryzen 5 5600X ได้ราว 4 วินาที)
- ถ้าจะเปิด Unity แก้เกมบนเครื่องเดียวกันด้วย แนะนำ RAM 32 GB
- พื้นที่ว่างราว 40 GB (ประมาณการ)

## 3. ติดตั้งเซิร์ฟเวอร์

### 3.1 โปรแกรมที่ต้องมี

- [Git](https://git-scm.com/download/win)
- [Docker Desktop](https://www.docker.com/products/docker-desktop/)
- [Ollama](https://ollama.com/download)

การติดตั้งครั้งแรกต้องต่ออินเทอร์เน็ต หลังจากนั้นรันแบบไม่ต่อเน็ตได้

### 3.2 ติดตั้งครั้งแรก

เปิด Docker Desktop และ Ollama ก่อน แล้วรันทีละคำสั่ง

```powershell
git clone https://github.com/nakharinkodshasee/drone-backend.git
```

```powershell
cd drone-backend
```

```powershell
ollama pull scb10x/typhoon2.5-qwen3-4b
```

```powershell
Copy-Item .env.example .env
```

```powershell
New-Item -ItemType File training.db
```

```powershell
docker compose up -d --build
```

- **ห้ามข้ามการสร้าง `training.db`** ถ้าไม่มีไฟล์นี้ Docker จะสร้างเป็นโฟลเดอร์แทน แล้วเซิร์ฟจะเปิดฐานข้อมูลไม่ได้
- build ครั้งแรกโหลดโมเดลเสียงราว 325 MB จึงใช้เวลาหลายนาที

### 3.3 ตรวจว่าใช้ได้

1. เปิด http://localhost:8000/docs ต้องเห็นหน้ารายการ API
2. เปิด http://localhost:8000/tts?text=สวัสดีครับ ต้องได้ไฟล์เสียง
3. ในหน้า `/docs` เลือก `POST /sessions` → Try it out → ใส่ชื่อ → Execute ต้องได้ข้อความต้อนรับ
4. ดู log ว่าไม่มีบรรทัด `using fallback message` หรือ `using fallback` (ถ้ามีแปลว่าเรียก AI ไม่สำเร็จ)

```powershell
docker compose logs --tail 50 backend
```

### 3.4 ให้แว่นเชื่อมต่อได้

เปิด PowerShell แบบ **Run as administrator** แล้วเปิดพอร์ต (ทำครั้งเดียว)

```powershell
New-NetFirewallRule -DisplayName "Drone Backend 8000" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private
```

- ตั้งเครือข่ายที่ใช้อยู่เป็น **Private** (Settings → Network & Internet)
- หา IP ของคอมด้วย `ipconfig` ดูค่า IPv4 Address ของ Wi-Fi หรือ Ethernet
- จากอุปกรณ์อื่นในวง Wi-Fi เดียวกัน เปิด `http://<IP ของคอม>:8000/docs` ต้องเข้าได้

เซิร์ฟมีไว้ใช้ในวง LAN เท่านั้น **ไม่มีระบบล็อกอิน** อย่าเปิดออกอินเทอร์เน็ต

## 4. ติดตั้งโปรเจกต์ Unity

### 4.1 โปรแกรมที่ต้องมี

- Unity Hub และ Unity **2022.3.62f3** พร้อมโมดูล Android Build Support, OpenJDK, Android SDK & NDK Tools
- Git (Unity ใช้ดึงแพ็กเกจ ThaiTextCare)
- **PICO Unity Integration SDK 3.4.0** โหลดจาก https://developer.picoxr.com หรือขอโฟลเดอร์จากผู้ส่งมอบ

### 4.2 แก้ที่อยู่ PICO SDK ก่อนเปิด Unity

```powershell
git clone https://github.com/nakharinkodshasee/VRAssembling.git
```

โปรเจกต์ชี้ไปหา SDK ด้วยที่อยู่ของเครื่องเดิม ให้เปิด `Packages/manifest.json` ด้วย Notepad
แล้วแก้บรรทัดนี้ให้ตรงกับที่วาง SDK ในเครื่องคุณ (ใช้ `/` ไม่ใช่ `\`)

```json
"com.unity.xr.picoxr": "file:D:/Download/PICO Unity Integration SDK-3.4.0-20260226",
```

จากนั้นเปิดโปรเจกต์ด้วย Unity Hub ครั้งแรกจะใช้เวลานาน แล้วเปิดซีน `Assets/Scenes/SampleScene`

### 4.3 ตั้งค่าการเชื่อมต่อ

เลือก object `APIClient` ในซีน แล้วดูใน Inspector

| ช่อง | ความหมาย |
|---|---|
| Base Url | `http://127.0.0.1:8000` ถ้าเล่นใน Editor เครื่องเดียวกัน / `http://<IP ของคอม>:8000` ถ้าเล่นบนแว่น |
| Enabled_ | ปิดเพื่อเล่นโดยไม่ใช้เซิร์ฟ |
| Speak AI | เปิด/ปิดเสียงพูด |
| Voice Volume | ความดังเสียงพูด |

แก้แล้วกด **Ctrl+S** (แก้ระหว่างกด Play จะไม่ถูกบันทึก)

### 4.4 Build ลงแว่น

1. เปิด Developer Mode และ USB Debugging ในแว่น (ดูวิธีจากคู่มือ PICO) แล้วต่อสาย USB
2. File → Build Settings → เลือก Android → Switch Platform
3. กด Build And Run

ถ้าติดตั้งไม่ผ่านเพราะมีแอปเดิมในแว่น ให้ถอนแอปเดิมก่อน (build จากคนละเครื่อง ลายเซ็นแอปจะไม่ตรงกัน)

## 5. ใช้งานประจำวัน

1. เปิด Docker Desktop และ Ollama (container จะขึ้นเองเมื่อ Docker พร้อม)
2. ถ้าไม่ขึ้น รันในโฟลเดอร์ `drone-backend`

```powershell
docker compose up -d
```

3. ให้คอมกับแว่นอยู่วง Wi-Fi เดียวกัน
4. ถ้า IP ของคอมเปลี่ยน (เช่น ย้ายสถานที่) ต้องแก้ Base Url แล้ว **build ลงแว่นใหม่**

ปิดเซิร์ฟ

```powershell
docker compose down
```

## 6. แก้ปัญหา

| อาการ | ตรวจอะไร |
|---|---|
| บนจอในเกมขึ้น `ConnectionError ... url=...` | IP ใน url ตรงกับคอมไหม / เซิร์ฟเปิดอยู่ไหม / Wi-Fi วงเดียวกันไหม / firewall |
| เข้า `/docs` บนคอมได้ แต่อุปกรณ์อื่นเข้าไม่ได้ | เครือข่ายเป็น Private ไหม / ใน Windows Firewall มีกฎ Block ของ Docker ไหม / เราเตอร์กันอุปกรณ์คุยกันไหม (เจอบ่อยในเน็ตสาธารณะ) |
| ข้อความ AI เป็นประโยคสำเร็จรูป และ log มี `using fallback` | Ollama เปิดอยู่ไหม / `ollama list` มีโมเดลไหม / ชื่อใน `.env` ตรงไหม |
| มีข้อความแต่ไม่มีเสียง | เปิดลิงก์ `/tts` ในข้อ 3.3 ดู / `docker compose logs tts` / ช่อง Speak AI เปิดอยู่ไหม |
| backend รีสตาร์ตวน, log มี `unable to open database file` | `training.db` กลายเป็นโฟลเดอร์ ให้ `docker compose down` ลบโฟลเดอร์นั้น สร้างเป็นไฟล์ แล้ว `up -d` ใหม่ |
| คำตอบแรกช้ามาก | ปกติ เพราะกำลังโหลดโมเดลเข้าหน่วยความจำ |
| `port is already allocated` | มีโปรแกรมอื่นใช้พอร์ต 8000 อยู่ |

## 7. แก้โค้ด

### เซิร์ฟเวอร์

| ไฟล์ | หน้าที่ |
|---|---|
| `main.py` | รายการ API |
| `ai.py` | พรอมต์ ตัวตรวจคำตอบ และข้อความสำรอง **แก้สิ่งที่ AI พูดที่นี่** |
| `models.py`, `schemas.py`, `database.py` | ฐานข้อมูลและรูปแบบข้อมูล |
| `config.py` | ค่าที่อ่านจาก `.env` |
| `tts/server.py` | บริการเสียง |
| `eval_ai.py` | ชุดทดสอบคุณภาพคำตอบ AI |
| `backend-spec.md` | สเปกตั้งต้น **ไม่ตรงกับปัจจุบันแล้ว** (ยังเขียนว่าใช้ PostgreSQL) |

แก้โค้ดแล้วต้อง build ใหม่

```powershell
docker compose up -d --build
```

ทดสอบคำตอบ AI หลังแก้พรอมต์ (ต้องมี Python 3.11 ขึ้นไป และเปิด Ollama)

```powershell
python -m venv venv
```

```powershell
venv\Scripts\python -m pip install -r requirements.txt
```

```powershell
venv\Scripts\python eval_ai.py 3
```

### Unity (`Assets/Scripts`)

| ไฟล์ | หน้าที่ |
|---|---|
| `AssemblyManager.cs` | ลำดับกลุ่มและการตัดสินถูก/ผิด |
| `AssemblyPiece.cs`, `SnapPoint.cs` | ชิ้นส่วนและจุดเสียบ |
| `AssemblyInfoUI.cs` | แสดงกลุ่มปัจจุบัน เวลา จำนวนผิด |
| `APIClient.cs` | คุยกับเซิร์ฟเวอร์ |
| `AIVoice.cs` | เล่นเสียงพูดของ AI |

## 8. ข้อควรรู้

- ข้อความ AI ค่อนข้างซ้ำกันทุกรอบ เพราะพรอมต์บังคับใจความไว้ และคำต้อนรับลอกประโยคตัวอย่างในพรอมต์
- `training.db` เก็บชื่อผู้เล่น ระวังตอนส่งต่อ
