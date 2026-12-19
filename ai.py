import logging
import re
import unicodedata
from collections import Counter
from typing import Any, Callable, Optional

from openai import OpenAI

from config import settings

logger = logging.getLogger("ai")

client = OpenAI(base_url=settings.llm_base_url, api_key=settings.llm_api_key)

LLM_TIMEOUT_SECONDS = 15.0
LLM_TEMPERATURE = 0.3
LLM_MAX_TOKENS = 300
# เรียกใหม่ได้กี่ครั้งถ้าคำตอบว่าง มีคำหยาบ หรือไม่ผ่านการตรวจ (รวมครั้งแรก)
LLM_MAX_ATTEMPTS = 3

# ตัวนับผลการเรียก LLM ไว้ให้สคริปต์ทดสอบ (eval_ai.py) อ่าน
STATS: Counter = Counter()

# ตัวกรองคำหยาบแบบรายการคำ (ตัวพิมพ์เล็ก) จับได้เฉพาะคำที่อยู่ในรายการนี้ เติมเองได้
# ระวังคำสั้นที่เป็นส่วนหนึ่งของคำปกติ เช่น "ห่า" ชนกับ "ห่าง" จึงไม่ใส่ไว้
PROFANITY_WORDS = [
    "เหี้ย", "สัส", "เชี่ย", "ควาย", "แม่ง", "มึง", "ชิบหาย", "ระยำ",
    "ตอแหล", "ดอกทอง", "ไอ้สัตว์", "ไอ้บ้า", "ไอ้โง่", "อีบ้า", "ปัญญาอ่อน",
    "กวนตีน", "โง่",
    "fuck", "shit", "bitch", "asshole",
    # คำอุทานที่ฟังแล้วพลังงานล้น ไม่เหมาะกับน้ำเสียงครูฝึก
    "เฮ้ย", "เฮ้", "โอ้โห", "ว้าว",
    # คำลงท้ายเสียงผู้หญิง ไม่ตรงกับ "ครับ" ที่กำหนดไว้ ("คะ" เดี่ยวๆ ชนกับ "คะแนน" จึงไม่ใส่)
    "นะคะ", "ค่ะ",
]

# คำที่ไม่เหมาะกับคำใบ้ตอนผู้เรียนเพิ่งทำผิด
HINT_STYLE_FORBIDDEN = [
    "ยินดีด้วย", "แสดงความยินดี", "ยอดเยี่ยม", "เยี่ยม", "เก่ง",
    "พักสักครู่", "พักผ่อน", "เต็มใจ",
    # ถ้อยคำที่เคยทำให้ความหมายเพี้ยนหรือฟังแปลก
    "ถูกต้อง", "ถูกแล้ว", "ก็โอเค", "ก็ได้นะ", "ยังไม่เสร็จ", "ช้าๆ", "ไว้ให้", "เริ่มต้น", "ดูสิ",
    # โมเดลชอบแต่งข้อมูลที่ระบบไม่ได้ให้ หรือถามกลับแทนที่จะบอก
    "ครั้งแรก", "ปกติ", "หลายชิ้น", "ใช่ไหม", "หรือเปล่า",
    "เพราะ", "ช่วยให้", "เหมือน", "อีกสักพัก", "อีกส่วน", "อีกหน่อย", "ชิ้นถัดไป", "ก่อนหน้าที่", "ให้แน่นอน", "อีกชิ้น", "อีกตัว", "ใจเย็นไปด้วย",
    "ง่ายขึ้น", "วินาที", "นาที", "อยู่ใกล้",
]

_THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_LIST_MARKER = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+", re.MULTILINE)
# เก็บเฉพาะตัวอักษรไทย อังกฤษ ตัวเลข และวรรคตอนพื้นฐาน ที่เหลือ (อีโมจิ markdown สัญลักษณ์) ตัดทิ้ง
# กันตัวสี่เหลี่ยมบนจอ VR ที่เกิดจากฟอนต์ไม่มี glyph
# ตัด ! ทิ้งด้วยเพื่อให้น้ำเสียงเรียบ
_DISALLOWED_CHARS = re.compile(r"[^฀-๿A-Za-z0-9 .,?:;()'\"/%+\-]")
_PUNCT_MAP = str.maketrans(
    {
        "“": '"', "”": '"', "‘": "'", "’": "'", "…": "...", "–": "-", "—": "-",
        "๐": "0", "๑": "1", "๒": "2", "๓": "3", "๔": "4",
        "๕": "5", "๖": "6", "๗": "7", "๘": "8", "๙": "9",
    }
)

# ---------------------------------------------------------------------------
# ความรู้เรื่องลำดับการประกอบ (SOP) ที่โค้ดใช้ตัดสินเอง ไม่ปล่อยให้โมเดลเดา
# ---------------------------------------------------------------------------

GROUP_ORDER = ["Stand", "Gimbal", "Camera", "Fan"]
GROUP_TH = {"Stand": "ขาตั้ง", "Gimbal": "ชุดกันสั่น", "Camera": "กล้อง", "Fan": "ใบพัด"}
GROUP_ALIASES = {"Gimbal": ["กันสั่น"]}

# ลำดับการประกอบโดรน DJI Phantom 3 ที่ถูกต้อง (SOP)
SOP_KNOWLEDGE = """
ลำดับการประกอบโดรน DJI Phantom 3 ที่ถูกต้อง (ห้ามข้ามลำดับกลุ่ม):
1. Stand (ขาตั้ง) - 2 ชิ้น: Stand1, Stand2 (แต่ละชิ้นมีจุดเฉพาะของตัวเอง สลับกันไม่ได้)
2. Gimbal (ชุดกันสั่น) - 1 ชิ้น
3. Camera (กล้อง) - 1 ชิ้น
4. Fan (ใบพัด) - 4 ชิ้น: Fan1, Fan2, Fan3, Fan4 (ชิ้นในกลุ่มนี้สลับตำแหน่งกันได้)
""".strip()

CASE_TH = {
    "wrong_order": "ผิดลำดับ",
    "wrong_spot": "วางผิดจุด",
    "duplicate": "เสียบซ้ำ",
    "other": "ผิดพลาดอื่นๆ",
}
LEVEL_TH = {1: "เบา", 2: "ปานกลาง", 3: "ภาพรวม"}
THAI_NUMBER_WORDS = {1: "หนึ่ง", 2: "สอง", 3: "สาม", 4: "สี่"}

COMMON_STYLE_RULES = """
กติกาการตอบ (ต้องทำตามทุกครั้ง):
- ตอบเป็นภาษาไทยเท่านั้น
- สั้น กระชับ 1-3 ประโยค เพราะข้อความจะแสดงบนจอ VR
- น้ำเสียงเป็นครูฝึกที่ใจดีและให้กำลังใจผู้เรียน พูดสงบ นุ่มนวล เรียบๆ ไม่ตื่นเต้นหรือเว่อร์เกินเหตุ
- ห้ามใช้คำอุทาน (เช่น เฮ้ย โอ้โห ว้าว) และห้ามใช้เครื่องหมายตกใจ (!)
- ใช้ภาษาสุภาพ ลงท้ายด้วย "ครับ" ห้ามใช้คำหยาบ คำด่า คำประชด หรือคำที่ดูถูกผู้เรียนเด็ดขาด
- ห้ามใช้อีโมจิ สัญลักษณ์พิเศษ หรือ markdown (เช่น * # ` -) ใช้เฉพาะตัวอักษรไทย ตัวเลข และเครื่องหมายวรรคตอนปกติ
- ตอบเป็นข้อความต่อเนื่องเหมือนพูดกับผู้เรียน ไม่ใช้หัวข้อหรือรายการ
- ตอบเฉพาะข้อความที่จะพูดกับผู้เรียน ไม่ต้องอธิบายความคิดหรือขั้นตอนการวิเคราะห์
""".strip()

INSTRUCTION_AGENT_PROMPT = f"""
คุณคือ "ครูฝึกสอนการประกอบโดรน" (Instruction Agent) ในระบบฝึกอบรมแบบ VR
หน้าที่ของคุณคือต้อนรับผู้เรียนและบอกขั้นตอนแรกที่ต้องทำ

{SOP_KNOWLEDGE}

{COMMON_STYLE_RULES}
- กล่าวต้อนรับผู้เรียนด้วยชื่อที่ได้รับ แล้วบอกว่าขั้นตอนแรกต้องประกอบอะไร (กลุ่ม Stand)
- ใช้ชื่อผู้เรียนตามตัวอักษรที่ได้รับเป๊ะ ห้ามแปล ห้ามถอดเสียง ห้ามเปลี่ยนตัวสะกด (ชื่อภาษาอังกฤษให้เขียนเป็นภาษาอังกฤษตามเดิม)

ตัวอย่างคำตอบที่ดี:
- สวัสดีครับคุณสมชาย ยินดีต้อนรับสู่การฝึกประกอบโดรนครับ เริ่มจากการประกอบขาตั้ง (Stand) ก่อนนะครับ
- สวัสดีครับคุณ John ยินดีต้อนรับสู่การฝึกประกอบโดรนครับ เริ่มจากการประกอบขาตั้ง (Stand) ก่อนนะครับ
""".strip()

# ระบบวิเคราะห์สถานการณ์ไว้แล้ว โมเดลมีหน้าที่แค่เรียบเรียงสาระให้เป็นคำพูด
HINT_AGENT_PROMPT = f"""
คุณคือ "ครูฝึกที่ให้คำใบ้" (Hint Agent) ในระบบฝึกอบรมประกอบโดรนแบบ VR
ระบบตรวจสอบและวิเคราะห์สถานการณ์ไว้ให้แล้ว หน้าที่ของคุณมีอย่างเดียว
คือเรียบเรียง "สาระที่ต้องสื่อ" ที่ได้รับให้เป็นคำพูดธรรมชาติสั้นๆ ถึงผู้เรียน

{COMMON_STYLE_RULES}
- ใช้เฉพาะข้อมูลใน "สาระที่ต้องสื่อ" เท่านั้น ห้ามเพิ่มข้อเท็จจริง ตัวเลข ชื่อชิ้นส่วน หรือชื่อกลุ่มที่ไม่มีในสาระ
- ห้ามเฉลยคำตอบ ห้ามบอกว่าควรประกอบกลุ่มหรือชิ้นไหนต่อ
- ห้ามแสดงความยินดีหรือชมเชย (ผู้เรียนเพิ่งทำผิดหรือกำลังติดขัด) แต่พูดให้กำลังใจเบาๆ ได้
- ใช้ภาษาพูดง่ายๆ ประโยคสั้นๆ
- คงโครงสร้างประโยคและความหมายของสาระไว้ให้มากที่สุด ปรับถ้อยคำเล็กน้อยให้เป็นธรรมชาติเท่านั้น ห้ามกลับความหมาย

ตัวอย่างรูปแบบ:
สาระที่ต้องสื่อ: ชิ้นนี้ถูกประกอบเข้าไปแล้ว ลองดูว่ายังมีชิ้นไหนที่ยังไม่ได้ประกอบนะครับ
คำตอบ: ชิ้นนี้ใส่ไปแล้วนะครับ ลองมองหาชิ้นที่ยังไม่ได้ประกอบดูครับ
""".strip()

FEEDBACK_AGENT_PROMPT = f"""
คุณคือ "ครูฝึกที่สรุปผลการฝึก" (Feedback Agent) ในระบบฝึกอบรมประกอบโดรนแบบ VR
ระบบสรุปผลการฝึกของผู้เรียนไว้ให้แล้ว หน้าที่ของคุณคือเรียบเรียงข้อมูลนั้น
ให้เป็นคำพูดสรุปผลถึงผู้เรียน พร้อมให้คำแนะนำสำหรับรอบถัดไป

{COMMON_STYLE_RULES}
- ใช้เฉพาะข้อมูลที่ได้รับเท่านั้น ห้ามเพิ่มตัวเลข ชื่อชิ้นส่วน หรือเหตุการณ์ที่ไม่มีในข้อมูล
- ไม่ต้องพูดถึงเวลาที่ใช้
- เรียกผู้เรียนว่า "คุณ" เท่านั้น ห้ามใช้ "ท่าน" หรือ "ผู้เรียน" และห้ามใช้ "ให้แน่นอน"
- ถ้าคะแนนต่ำ ห้ามพูดลดความรุนแรง เช่น "เล็กน้อย" "นิดหน่อย" "เล็กๆ" ให้พูดตรงๆ อย่างให้กำลังใจ
- ทำตามน้ำเสียงที่กำหนดให้สอดคล้องกับคะแนน
""".strip()


def _clean_text(text: str) -> str:
    text = _THINK_BLOCK.sub("", text)
    if "</think>" in text.lower():
        text = re.split(r"</think>", text, flags=re.IGNORECASE)[-1]
    if "<think>" in text.lower():
        return ""
    text = text.translate(_PUNCT_MAP)
    text = _LIST_MARKER.sub("", text)
    text = text.replace("\n", " ")
    text = _DISALLOWED_CHARS.sub("", text)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"(ครับ)(\s*ครับ)+", "ครับ", text)
    return re.sub(r"^ครับ\s*", "", text)


def _contains_profanity(text: str) -> bool:
    compact = re.sub(r"\s+", "", text).lower()
    return any(word in compact for word in PROFANITY_WORDS)


PLAYER_NAME_MAX_LEN = 30
DEFAULT_PLAYER_NAME = "ผู้เล่น"


def sanitize_player_name(raw: Optional[str]) -> str:
    """ทำความสะอาดชื่อที่ผู้เล่นพิมพ์ ก่อนเก็บลงฐานข้อมูลและก่อนให้ AI/เสียงพูดอ่านออกมา
    - ตัดอักขระควบคุม/ล่องหน อีโมจิ สัญลักษณ์ และเครื่องหมายคำพูด (ชื่อถูกใส่ในเครื่องหมายคำพูดในพรอมต์)
    - ยุบช่องว่างซ้ำ ตัดหัวท้าย จำกัดไม่เกิน PLAYER_NAME_MAX_LEN ตัวอักษร
    - ถ้าว่างเปล่าหรือมีคำหยาบ ให้ใช้ DEFAULT_PLAYER_NAME แทน
    """
    kept = []
    for ch in (raw or "")[:200]:
        category = unicodedata.category(ch)
        if category[0] == "C" and ch not in "\t\n\r":
            continue
        if category in ("So", "Sk") or ch in "\"\u201c\u201d`\\":
            continue
        kept.append(ch)
    name = re.sub(r"\s+", " ", "".join(kept)).strip()[:PLAYER_NAME_MAX_LEN].strip()
    if not name or _contains_profanity(name):
        return DEFAULT_PLAYER_NAME
    return name


Validator = Callable[[str], Optional[str]]


def _trigrams(text: str) -> set[str]:
    compact = re.sub(r"[\s.,?:;()'\"/%+\-]+", "", text)
    return {compact[i : i + 3] for i in range(len(compact) - 2)}


def _trigram_overlap(key: str, text: str) -> float:
    """สัดส่วนกลุ่มตัวอักษร 3 ตัวของสาระที่ปรากฏในคำตอบ ใช้จับคำตอบที่หลุดจากสาระ"""
    key_grams = _trigrams(key)
    if not key_grams:
        return 1.0
    return len(key_grams & _trigrams(text)) / len(key_grams)


def _make_validator(
    forbidden: list[str] | None = None,
    required_any: list[str] | None = None,
    allowed_numbers: set[str] | None = None,
    must_contain: str | None = None,
    max_len: int | None = None,
    similar_to: str | None = None,
    min_overlap: float = 0.38,
) -> Validator:
    """สร้างตัวตรวจคำตอบจากโมเดล คืนเหตุผลที่ไม่ผ่าน หรือ None ถ้าผ่าน"""
    forbidden = [t.lower() for t in (forbidden or [])]
    required_any = [t.lower() for t in (required_any or [])]

    def check(text: str) -> Optional[str]:
        low = text.lower()
        if max_len and len(text) > max_len:
            return "too_long"
        if similar_to and _trigram_overlap(similar_to, text) < min_overlap:
            return "drifted"
        for term in forbidden:
            if term in low:
                return f"forbidden:{term}"
        if required_any and not any(t in low for t in required_any):
            return "missing_required"
        if must_contain and must_contain.lower() not in low:
            return "missing_name"
        if allowed_numbers is not None:
            for n in re.findall(r"(?<![A-Za-z])\d+", text):
                if n not in allowed_numbers:
                    return f"number:{n}"
        return None

    return check


def _chat(
    system_prompt: str,
    user_prompt: str,
    fallback: str,
    validate: Validator | None = None,
) -> str:
    try:
        for attempt in range(1, LLM_MAX_ATTEMPTS + 1):
            response = client.chat.completions.create(
                model=settings.llm_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=LLM_TEMPERATURE,
                max_tokens=LLM_MAX_TOKENS,
                timeout=LLM_TIMEOUT_SECONDS,
            )
            choice = response.choices[0]
            if choice.finish_reason == "length":
                logger.warning("LLM response was cut at max_tokens")
            text = _clean_text(choice.message.content or "")
            if not text:
                logger.warning("LLM returned empty content (attempt %d)", attempt)
                STATS["rejected:empty"] += 1
                continue
            if _contains_profanity(text):
                logger.warning("LLM response contained profanity (attempt %d)", attempt)
                STATS["rejected:profanity"] += 1
                continue
            if validate is not None:
                problem = validate(text)
                if problem:
                    logger.warning(
                        "LLM response rejected: %s (attempt %d)", problem, attempt
                    )
                    STATS[f"rejected:{problem}"] += 1
                    continue
            STATS["llm_ok"] += 1
            return text
        logger.warning("LLM gave no usable response, using fallback")
        STATS["fallback"] += 1
        return fallback
    except Exception:
        logger.exception("LLM call failed, using fallback message")
        STATS["error_fallback"] += 1
        return fallback


# ---------------------------------------------------------------------------
# ต้อนรับ
# ---------------------------------------------------------------------------


def generate_welcome_message(player_name: str) -> str:
    user_prompt = (
        f'ผู้เรียนชื่อ "{player_name}" เพิ่งกด Start เริ่มการฝึกประกอบโดรน\n'
        f'กรุณาต้อนรับด้วยชื่อ "{player_name}" (ใช้ตามตัวอักษรเป๊ะ) '
        "และบอกว่าขั้นตอนแรกคือประกอบกลุ่มขาตั้ง (Stand)"
    )
    fallback = f"ยินดีต้อนรับคุณ {player_name} เริ่มจากการประกอบขาตั้ง (Stand) ก่อนนะครับ"

    name_tokens = _clean_text(player_name).split()
    validate = _make_validator(
        forbidden=["ยินดีด้วย"],
        required_any=["ขาตั้ง", "stand"],
        allowed_numbers={"1", "2"},
        must_contain=name_tokens[0] if name_tokens else None,
    )
    return _chat(INSTRUCTION_AGENT_PROMPT, user_prompt, fallback, validate)


# ---------------------------------------------------------------------------
# คำใบ้ตอนผิด
# ---------------------------------------------------------------------------


def _step_of(group: str) -> Optional[int]:
    return GROUP_ORDER.index(group) + 1 if group in GROUP_ORDER else None


def _group_label(group: str) -> str:
    th = GROUP_TH.get(group)
    return f"{th} ({group})" if th else group


def _group_terms(group: str) -> list[str]:
    terms = [group]
    if group in GROUP_TH:
        terms.append(GROUP_TH[group])
    return terms + GROUP_ALIASES.get(group, [])


def _classify_mistake(m: dict[str, Any]) -> str:
    reason = m.get("reason", "")
    if "เสียบซ้ำ" in reason:
        return "duplicate"
    if "ผิดคิว" in reason:
        return "wrong_order"
    if "ผิดจุด" in reason:
        return "wrong_order" if m["group_id"] != m["expected_group"] else "wrong_spot"
    return "wrong_order" if m["group_id"] != m["expected_group"] else "other"


def _hint_level(current: dict[str, Any], history: list[dict[str, Any]]) -> int:
    """1=ใบ้เบา, 2=ใบ้ละเอียดขึ้น (ผิดซ้ำชิ้นเดิม), 3=อธิบายภาพรวม (ผิดหลายจุด)"""
    distinct_pieces = {m["piece_id"] for m in history} | {current["piece_id"]}
    if len(distinct_pieces) >= 3 or current.get("mistake_count", 0) >= 4:
        return 3
    if any(m["piece_id"] == current["piece_id"] for m in history):
        return 2
    return 1


def _mistake_key_message(case: str, level: int, m: dict[str, Any]) -> str:
    step = _step_of(m["expected_group"])
    step_text = f"ตอนนี้อยู่ขั้นที่ {step} จาก 4" if step else ""

    if case == "wrong_order":
        if level == 1:
            return "ชิ้นที่เพิ่งวางยังไม่ถึงคิวของมัน ลองตรวจดูลำดับการประกอบอีกครั้งนะครับ"
        if level == 2:
            return (
                f"{step_text} ยังมีชิ้นส่วนที่ต้องประกอบก่อนชิ้นที่เพิ่งวางนะครับ"
                if step
                else "ยังมีชิ้นส่วนที่ต้องประกอบก่อนชิ้นที่เพิ่งวางนะครับ"
            )
        return (
            "การประกอบต้องทำทีละกลุ่มตามลำดับ และต้องประกอบกลุ่มปัจจุบันให้ครบก่อนไปกลุ่มถัดไป "
            f"{step_text} ลองมองหาชิ้นส่วนที่ยังไม่ได้ประกอบในขั้นนี้ดูนะครับ"
        ).replace("  ", " ")

    if case == "wrong_spot":
        if level == 1:
            return "ชิ้นนี้วางผิดตำแหน่งนะครับ ลองสังเกตจุดที่จะเสียบอีกครั้ง"
        if level == 2:
            msg = "ชิ้นส่วนแต่ละชิ้นมีจุดเสียบที่รูปร่างพอดีกัน ลองเทียบรูปร่างชิ้นกับจุดเสียบดูนะครับ"
            if m["group_id"] == "Stand":
                msg += " ขาตั้งแต่ละชิ้นสลับจุดกันไม่ได้"
            elif m["group_id"] == "Fan":
                msg += " ใบพัดสลับตำแหน่งกันได้ แต่ต้องวางที่จุดของใบพัด"
            socket = re.search(r"จุดนี้รับ\s*([A-Za-z]+)", m.get("reason", ""))
            if socket and socket.group(1) != m["group_id"]:
                msg += " และจุดที่วางเมื่อครู่เป็นจุดของชิ้นส่วนอีกกลุ่มหนึ่ง"
            return msg
        return (
            "ในแต่ละขั้นต้องวางชิ้นส่วนให้ตรงจุดก่อนไปชิ้นถัดไป "
            f"{step_text} ลองไล่เทียบรูปร่างของชิ้นส่วนกับจุดเสียบทีละจุดนะครับ"
        ).replace("  ", " ")

    if case == "duplicate":
        if level == 1:
            return "ชิ้นนี้ถูกประกอบเข้าไปแล้ว ลองดูว่ายังมีชิ้นไหนที่ยังไม่ได้ประกอบนะครับ"
        if level == 2:
            return "ในขั้นนี้ยังมีชิ้นส่วนที่ต้องวางอีก ลองสังเกตชิ้นที่ยังไม่ได้วางดูนะครับ"
        return (
            f"ลองไล่ตรวจชิ้นส่วนในขั้นที่ {step} จาก 4 ทีละชิ้น ว่าชิ้นไหนวางแล้วและชิ้นไหนยังไม่ได้วางนะครับ"
            if step
            else "ลองไล่ตรวจชิ้นส่วนในขั้นนี้ทีละชิ้น ว่าชิ้นไหนวางแล้วและชิ้นไหนยังไม่ได้วางนะครับ"
        )

    return "ลองตรวจสอบขั้นตอนปัจจุบันอีกครั้งอย่างใจเย็นนะครับ"


def generate_mistake_hint(
    current_mistake: dict[str, Any], mistake_history: list[dict[str, Any]]
) -> str:
    case = _classify_mistake(current_mistake)
    level = _hint_level(current_mistake, mistake_history)
    key_message = _mistake_key_message(case, level, current_mistake)

    forbidden = list(HINT_STYLE_FORBIDDEN)
    if current_mistake["expected_group"] != current_mistake["group_id"]:
        forbidden += _group_terms(current_mistake["expected_group"])
    if case in ("wrong_spot", "duplicate"):
        forbidden += ["ยังไม่ถึง", "ยังไม่ใช่คิว", "ผิดคิว"]
    step = _step_of(current_mistake["expected_group"])
    allowed_numbers = {"4"} | ({str(step)} if step else set())

    user_prompt = f"""
ผู้เรียนเพิ่งประกอบผิดพลาด (ระบบวิเคราะห์ไว้แล้ว):
- ประเภทความผิด: {CASE_TH[case]}
- ระดับคำใบ้: {LEVEL_TH[level]}

สาระที่ต้องสื่อ: {key_message}

เรียบเรียงสาระนี้เป็นคำพูดสั้นๆ 1-2 ประโยคถึงผู้เรียน ห้ามเพิ่มข้อมูลอื่น
""".strip()

    validate = _make_validator(
        forbidden=forbidden,
        allowed_numbers=allowed_numbers,
        max_len=160,
        similar_to=key_message,
    )
    return _chat(HINT_AGENT_PROMPT, user_prompt, key_message, validate)


# ---------------------------------------------------------------------------
# ติดขัด
# ---------------------------------------------------------------------------


def generate_stuck_hint(stuck_info: dict[str, Any]) -> str:
    group = stuck_info["current_group"]
    placed = stuck_info["placed_count"]
    required = stuck_info["required_count"]
    remaining = max(required - placed, 0)

    if remaining == 1:
        key_message = (
            f"ตอนนี้เหลือชิ้นสุดท้ายของกลุ่ม{_group_label(group)} "
            "ค่อยๆ ดูชิ้นส่วนที่เหลือแล้วประกอบต่อได้เลยนะครับ"
        )
    elif remaining > 1:
        key_message = (
            f"ตอนนี้ต้องประกอบกลุ่ม{_group_label(group)} อีก {remaining} ชิ้น "
            "ค่อยๆ ดูชิ้นส่วนที่เหลือแล้วประกอบต่อได้เลยนะครับ"
        )
    else:
        key_message = "ในขั้นนี้ประกอบครบแล้ว ลองดูขั้นตอนถัดไปได้เลยนะครับ"
    core_message = key_message
    if stuck_info["idle_seconds"] >= 45 and remaining > 0:
        key_message += " ถ้ายังไม่แน่ใจ ลองเทียบรูปร่างของชิ้นที่เหลือกับจุดเสียบดูนะครับ"

    forbidden = list(HINT_STYLE_FORBIDDEN)
    for other in GROUP_ORDER:
        if other != group:
            forbidden += _group_terms(other)
    allowed_numbers = {str(remaining), str(placed), str(required)}
    # ต้องบอกจำนวนชิ้นที่เหลือ (ตัวเลขหรือคำไทย) หรือชื่อกลุ่ม ไม่ใช่พูดลอยๆ
    required_any = (
        [str(remaining), THAI_NUMBER_WORDS.get(remaining, str(remaining)), "สุดท้าย", "ชิ้นเดียว"]
        + _group_terms(group)
        if remaining > 0
        else None
    )

    user_prompt = f"""
ผู้เรียนติดขัด ไม่ขยับมา {stuck_info['idle_seconds']} วินาทีแล้ว (ระบบวิเคราะห์ไว้แล้ว)

สาระที่ต้องสื่อ: {key_message}

เรียบเรียงสาระนี้เป็นคำพูดให้กำลังใจสั้นๆ 1-2 ประโยคถึงผู้เรียน ห้ามเพิ่มข้อมูลอื่น
""".strip()

    validate = _make_validator(
        forbidden=forbidden,
        required_any=required_any,
        allowed_numbers=allowed_numbers,
        max_len=160,
        similar_to=core_message,
    )
    return _chat(HINT_AGENT_PROMPT, user_prompt, key_message, validate)


# ---------------------------------------------------------------------------
# สรุปผลตอนจบ
# ---------------------------------------------------------------------------


def _score_band(score: int) -> str:
    if score >= 90:
        return "high"
    if score >= 60:
        return "mid"
    return "low"


BAND_TONE = {
    "high": "ชื่นชมอย่างสุภาพว่าทำได้ดีมาก และให้กำลังใจให้ฝึกต่อ (ถ้าไม่มีความผิดพลาดเลยไม่ต้องแนะนำจุดแก้)",
    "mid": "ชมสิ่งที่ทำได้ แล้วแนะนำจุดที่ควรปรับ 1 ข้อ โดยอิงจากสรุปความผิดพลาด",
    "low": "ให้กำลังใจ ยอมรับตรงๆ ว่ายังต้องฝึกเพิ่ม ห้ามชมว่าทำได้ดี แล้วแนะนำจุดที่ควรปรับ 1 ข้อ โดยอิงจากสรุปความผิดพลาด",
}


def _summarize_mistakes(
    history: list[dict[str, Any]],
) -> tuple[str, set[str], set[str]]:
    """คืน (ข้อความสรุป, ตัวเลขที่ใช้ได้, กลุ่มที่เกี่ยวข้อง)"""
    if not history:
        return "ไม่มีข้อมูลรายละเอียดความผิดพลาด", set(), set()
    counts = Counter((m["group_id"], _classify_mistake(m)) for m in history)
    lines = [
        f"- กลุ่ม{_group_label(group)}: {CASE_TH[case]} {n} ครั้ง"
        for (group, case), n in counts.most_common()
    ]
    return "\n".join(lines), {str(n) for n in counts.values()}, {g for g, _ in counts}


def generate_feedback(
    score: int,
    mistake_count: int,
    mistake_history: list[dict[str, Any]] | None = None,
) -> str:
    band = _score_band(score)
    summary, summary_numbers, groups_involved = _summarize_mistakes(mistake_history or [])

    # ไม่พูดถึงเวลาเลย เพราะไม่มีเกณฑ์ว่าเร็วหรือช้า โมเดลมักประเมินเองแล้วผิด
    forbidden = [
        "เร็ว", "ช้า", "นาน", "อันสั้น", "เพียง", "เวลา", "นาที", "วินาที",
        "มาตรฐาน", "มั่นคง", "เพราะ", "ควบคุม", "เรื่อยๆ", "พื้นฐาน",
        "ท่าน", "ผู้เรียน", "ให้แน่นอน", "สมดุล", "ล้ำลึก",
    ]
    if band == "low":
        forbidden += [
            "ทำได้ดี", "ดีมาก", "ยอดเยี่ยม", "เยี่ยม", "เก่ง", "ดีเยี่ยม", "ยินดีด้วย",
            "ได้ดี", "ดีแล้ว", "แม่นยำ", "สมบูรณ์",
            "เล็กน้อย", "นิดหน่อย", "เล็กๆ", "น้อยๆ", "นิดเดียว",
        ]
    elif band == "mid":
        forbidden += ["ยอดเยี่ยม", "ดีเยี่ยม", "สมบูรณ์แบบ", "แม่นยำสูง", "ดีมาก"]
    for group in GROUP_ORDER:
        if group not in groups_involved:
            forbidden += _group_terms(group)

    allowed_numbers = {str(score), str(mistake_count), "100"} | summary_numbers

    user_prompt = f"""
ผู้เรียนประกอบโดรนเสร็จแล้ว (ระบบสรุปผลไว้แล้ว):
- คะแนน: {score} จาก 100
- จำนวนครั้งที่ผิดพลาดทั้งหมด: {mistake_count} ครั้ง
- สรุปความผิดพลาด:
{summary}

น้ำเสียงที่ต้องใช้: {BAND_TONE[band]}

เรียบเรียงเป็นคำพูดถึงผู้เรียนเพียง 2 ประโยคสั้นๆ ประโยคแรกสรุปผลตามน้ำเสียงที่กำหนด ประโยคที่สองแนะนำหรือให้กำลังใจสำหรับรอบถัดไป ห้ามเพิ่มข้อมูลอื่น
""".strip()

    if band == "high":
        fallback = f"ยินดีด้วยครับ ประกอบโดรนสำเร็จได้ {score} คะแนน ทำได้ดีมากครับ"
    elif band == "mid":
        fallback = (
            f"ประกอบโดรนสำเร็จแล้วครับ ได้ {score} คะแนน "
            "ครั้งหน้าลองสังเกตลำดับการประกอบให้ละเอียดขึ้น จะผิดน้อยลงครับ"
        )
    else:
        fallback = (
            f"ประกอบโดรนสำเร็จแล้วครับ ได้ {score} คะแนน ยังมีจุดให้ฝึกเพิ่มอีกนิด "
            "ลองทำอีกครั้งแล้วค่อยๆ สังเกตลำดับการประกอบนะครับ"
        )

    validate = _make_validator(
        forbidden=forbidden, allowed_numbers=allowed_numbers, max_len=200
    )
    return _chat(FEEDBACK_AGENT_PROMPT, user_prompt, fallback, validate)
