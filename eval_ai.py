"""ชุดทดสอบคุณภาพคำตอบของ AI แบบคงที่ รันซ้ำเพื่อเทียบก่อน/หลังแก้พรอมต์

วิธีรัน (ต้องเปิด Ollama บนเครื่อง ไม่ต้องรัน Docker):
    python eval_ai.py [จำนวนรอบ]

เรียกฟังก์ชันใน ai.py ตรงๆ ด้วยสถานการณ์ตายตัว แล้วพิมพ์ข้อความทั้งหมดให้คนตรวจ
พร้อมธงเตือนอัตโนมัติ และสรุปว่าคำตอบมาจากโมเดลกี่ครั้ง ตกไปใช้ fallback กี่ครั้ง
"""
import os
import sys
from collections import Counter

# ชี้ไป Ollama ที่เครื่อง host โดยตรง (ใน .env ใช้ host.docker.internal ซึ่งใช้ได้แค่ใน container)
os.environ["LLM_BASE_URL"] = os.environ.get("EVAL_LLM_BASE_URL", "http://localhost:11434/v1")

sys.stdout.reconfigure(encoding="utf-8")

import ai  # noqa: E402


def m(piece, group, expected, reason, count):
    return {
        "piece_id": piece, "group_id": group, "expected_group": expected,
        "reason": reason, "mistake_count": count, "elapsed_time": 30.0,
    }


def h(piece, group, expected, reason):
    return {"piece_id": piece, "group_id": group, "expected_group": expected, "reason": reason}


SPOT_GIMBAL = "วางผิดจุด (จุดนี้รับ Gimbal)"
SPOT_FAN = "วางผิดจุด (จุดนี้รับ Fan)"

MISTAKES = [
    ("ผิดจุด ครั้งแรก", m("Stand1", "Stand", "Stand", SPOT_GIMBAL, 1), []),
    ("ผิดจุด ซ้ำชิ้นเดิม", m("Stand1", "Stand", "Stand", SPOT_FAN, 2),
     [h("Stand1", "Stand", "Stand", SPOT_GIMBAL)]),
    ("ผิดจุด Fan", m("Fan3", "Fan", "Fan", "วางผิดจุด (จุดนี้รับ Camera)", 1), []),
    ("ผิดคิว Fan ตอนต้อง Stand", m("Fan1", "Fan", "Stand", "ผิดคิว", 1), []),
    ("ผิดคิว Camera ตอนต้อง Gimbal", m("Camera", "Camera", "Gimbal", "ผิดคิว", 1), []),
    ("ผิดคิว ซ้ำชิ้นเดิม", m("Fan1", "Fan", "Stand", "ผิดคิว", 2),
     [h("Fan1", "Fan", "Stand", "ผิดคิว")]),
    ("เสียบซ้ำ Stand", m("Stand1", "Stand", "Stand", "เสียบซ้ำ", 1), []),
    ("เสียบซ้ำ Fan", m("Fan2", "Fan", "Fan", "เสียบซ้ำ", 1), []),
    ("ผิดหลายจุด (ภาพรวม)", m("Camera", "Camera", "Gimbal", "ผิดคิว", 4),
     [h("Stand1", "Stand", "Gimbal", SPOT_GIMBAL), h("Fan1", "Fan", "Gimbal", "ผิดคิว"),
      h("Stand2", "Stand", "Gimbal", "เสียบซ้ำ")]),
    ("ไม่ระบุประเภท", m("Gimbal", "Gimbal", "Gimbal", "อื่นๆ", 1), []),
]

STUCKS = [
    ("Stand 0/2 นิ่ง 15วิ", {"current_group": "Stand", "placed_count": 0, "required_count": 2, "idle_seconds": 15, "elapsed_time": 40}),
    ("Gimbal 0/1 นิ่ง 30วิ", {"current_group": "Gimbal", "placed_count": 0, "required_count": 1, "idle_seconds": 30, "elapsed_time": 80}),
    ("Camera 0/1 นิ่ง 60วิ", {"current_group": "Camera", "placed_count": 0, "required_count": 1, "idle_seconds": 60, "elapsed_time": 120}),
    ("Fan 2/4 นิ่ง 40วิ", {"current_group": "Fan", "placed_count": 2, "required_count": 4, "idle_seconds": 40, "elapsed_time": 150}),
]

FEEDBACKS = [
    ("100 คะแนน ไม่ผิดเลย", 100, 60, 0, []),
    ("90 คะแนน ผิด 1", 90, 75, 1, [h("Stand1", "Stand", "Stand", SPOT_GIMBAL)]),
    ("70 คะแนน ผิด 3", 70, 100, 3,
     [h("Stand1", "Stand", "Stand", SPOT_GIMBAL), h("Stand1", "Stand", "Stand", SPOT_FAN),
      h("Fan1", "Fan", "Stand", "ผิดคิว")]),
    ("50 คะแนน ผิด 5", 50, 150, 5,
     [h("Fan1", "Fan", "Stand", "ผิดคิว"), h("Fan2", "Fan", "Stand", "ผิดคิว"),
      h("Camera", "Camera", "Gimbal", "ผิดคิว"), h("Stand1", "Stand", "Stand", SPOT_GIMBAL),
      h("Stand2", "Stand", "Stand", "เสียบซ้ำ")]),
    ("20 คะแนน ผิด 8", 20, 240, 8,
     [h("Stand1", "Stand", "Stand", SPOT_GIMBAL)] * 5 + [h("Fan1", "Fan", "Stand", "ผิดคิว")] * 3),
    ("0 คะแนน ผิด 12", 0, 400, 12, [h("Camera", "Camera", "Gimbal", "ผิดคิว")] * 12),
]

NAMES = ["สมชาย", "Peter", "น้องบอส", "คุณครูวิไล", "ต้น"]

PRAISE = ["ทำได้ดี", "ดีมาก", "ยอดเยี่ยม", "เยี่ยม", "เก่ง", "ดีเยี่ยม", "ยินดีด้วย"]


def flags_for(kind, label, text, meta):
    flags = []
    if len(text) > 180:
        flags.append("ยาวเกิน")
    if "ครับ" not in text:
        flags.append("ไม่มีครับ")
    if kind == "mistake" and meta["case"] in ("wrong_spot", "duplicate") and "ยังไม่ถึง" in text:
        flags.append("กลับด้าน(ยังไม่ถึง)")
    if kind == "feedback" and meta["score"] < 60 and any(w in text for w in PRAISE):
        flags.append("ชมทั้งคะแนนต่ำ")
    if kind == "feedback" and any(w in text for w in ["เร็ว", "ช้า", "นาน", "เพียง", "นาที", "วินาที"]):
        flags.append("พูดเรื่องเวลา")
    if kind == "welcome" and meta["name"] not in text:
        flags.append("ชื่อเพี้ยน")
    return flags


def run(repeats):
    rows = []  # (kind, label, text, from_llm, flags)

    def call(kind, label, meta, fn):
        before = ai.STATS["llm_ok"]
        text = fn()
        from_llm = ai.STATS["llm_ok"] > before
        rows.append((kind, label, text, from_llm, flags_for(kind, label, text, meta)))

    for r in range(repeats):
        for name in NAMES:
            call("welcome", name, {"name": name}, lambda n=name: ai.generate_welcome_message(n))
        for label, cur, hist in MISTAKES:
            meta = {"case": ai._classify_mistake(cur)}
            call("mistake", label, meta, lambda c=cur, hh=hist: ai.generate_mistake_hint(c, hh))
        for label, info in STUCKS:
            call("stuck", label, {}, lambda i=info: ai.generate_stuck_hint(i))
        for label, score, secs, count, hist in FEEDBACKS:
            call("feedback", label, {"score": score},
                 lambda s=score, c=count, hh=hist: ai.generate_feedback(s, c, hh))
    return rows


def main():
    repeats = int(sys.argv[1]) if len(sys.argv) > 1 else 2
    rows = run(repeats)

    for kind, label, text, from_llm, flags in rows:
        src = "LLM" if from_llm else "FALLBACK"
        flag_text = f"  <<{', '.join(flags)}>>" if flags else ""
        print(f"[{kind}|{label}|{src}] {text}{flag_text}")

    total = len(rows)
    llm = sum(1 for r in rows if r[3])
    flagged = sum(1 for r in rows if r[4])
    print("\n=== สรุป ===")
    print(f"ทั้งหมด {total} ข้อความ | มาจากโมเดล {llm} | fallback {total - llm} | โดนธง {flagged}")
    print("เหตุผลที่โมเดลถูกปฏิเสธ (ก่อนลองใหม่):")
    for key, n in sorted(ai.STATS.items()):
        if key.startswith("rejected"):
            print(f"  {key}: {n}")

    openings = Counter(r[2][:14] for r in rows if r[0] in ("mistake", "stuck"))
    top, n = openings.most_common(1)[0]
    print(f"คำขึ้นต้นซ้ำสุดของคำใบ้: '{top}' {n}/{sum(openings.values())} ครั้ง")


if __name__ == "__main__":
    main()
