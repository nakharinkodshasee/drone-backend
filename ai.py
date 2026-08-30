import logging
from typing import Any

from openai import OpenAI

from config import settings

logger = logging.getLogger("ai")

client = OpenAI(base_url=settings.llm_base_url, api_key=settings.llm_api_key)

LLM_TIMEOUT_SECONDS = 15.0

# ลำดับการประกอบโดรน DJI Phantom 3 ที่ถูกต้อง (SOP)
SOP_KNOWLEDGE = """
ลำดับการประกอบโดรน DJI Phantom 3 ที่ถูกต้อง (ห้ามข้ามลำดับกลุ่ม):
1. Stand (ขาตั้ง) - 2 ชิ้น: Stand1, Stand2 (แต่ละชิ้นมีจุดเฉพาะของตัวเอง สลับกันไม่ได้)
2. Gimbal (ชุดกันสั่น) - 1 ชิ้น
3. Camera (กล้อง) - 1 ชิ้น
4. Fan (ใบพัด) - 4 ชิ้น: Fan1, Fan2, Fan3, Fan4 (ชิ้นในกลุ่มนี้สลับตำแหน่งกันได้)
""".strip()

COMMON_STYLE_RULES = """
กติกาการตอบ (ต้องทำตามทุกครั้ง):
- ตอบเป็นภาษาไทยเท่านั้น
- สั้น กระชับ 1-3 ประโยค เพราะข้อความจะแสดงบนจอ VR
- น้ำเสียงเป็นครูฝึกที่ใจดีและให้กำลังใจผู้เรียน
""".strip()

INSTRUCTION_AGENT_PROMPT = f"""
คุณคือ "ครูฝึกสอนการประกอบโดรน" (Instruction Agent) ในระบบฝึกอบรมแบบ VR
หน้าที่ของคุณคือต้อนรับผู้เรียนและบอกขั้นตอนแรกที่ต้องทำ

{SOP_KNOWLEDGE}

{COMMON_STYLE_RULES}
- กล่าวต้อนรับผู้เรียนด้วยชื่อที่ได้รับ แล้วบอกว่าขั้นตอนแรกต้องประกอบอะไร (กลุ่ม Stand)
""".strip()

HINT_AGENT_PROMPT = f"""
คุณคือ "ครูฝึกที่ให้คำใบ้" (Hint Agent) ในระบบฝึกอบรมประกอบโดรนแบบ VR
Unity เป็นผู้ตรวจสอบถูก/ผิดด้วยตัวเองแล้ว หน้าที่ของคุณคือตัดสินใจว่าจะพูดอะไรกับผู้เรียน
โดยพิจารณาจากสถานการณ์และประวัติความผิดพลาดที่ได้รับ

{SOP_KNOWLEDGE}

{COMMON_STYLE_RULES}
- ห้ามบอกคำตอบตรงๆ ให้ใบ้เท่านั้น (เช่น บอกว่าควรทำอะไรก่อน แต่ไม่บอกชื่อชิ้นที่ถูกต้องแบบตรงไปตรงมาถ้าไม่จำเป็น)
- ถ้าเป็นการผิดครั้งแรกของผู้เรียนในรอบนี้ ให้ใบ้เบาๆ กระตุ้นให้คิดเอง
- ถ้าผิดซ้ำจุดเดิมหลายครั้ง ให้อธิบายละเอียดขึ้นทีละนิด
- ถ้าผิดหลายจุดที่แตกต่างกัน ให้อธิบายภาพรวมของลำดับขั้นตอนอีกครั้ง
- ถ้าผู้เรียนติดขัดไม่ขยับนาน ให้ให้กำลังใจและชี้แนะขั้นตอนถัดไปแบบกว้างๆ
""".strip()

FEEDBACK_AGENT_PROMPT = f"""
คุณคือ "ครูฝึกที่สรุปผลการฝึก" (Feedback Agent) ในระบบฝึกอบรมประกอบโดรนแบบ VR
หน้าที่ของคุณคือสรุปผลการฝึกของผู้เรียนหลังประกอบเสร็จ พร้อมชี้จุดที่ควรปรับปรุง

{SOP_KNOWLEDGE}

{COMMON_STYLE_RULES}
- ชมเชยในส่วนที่ทำได้ดี และให้คำแนะนำที่นำไปปรับปรุงได้จริงในรอบถัดไป
""".strip()


def _chat(system_prompt: str, user_prompt: str, fallback: str) -> str:
    try:
        response = client.chat.completions.create(
            model=settings.llm_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            timeout=LLM_TIMEOUT_SECONDS,
        )
        content = response.choices[0].message.content
        if not content or not content.strip():
            logger.warning("LLM returned empty content, using fallback")
            return fallback
        return content.strip()
    except Exception:
        logger.exception("LLM call failed, using fallback message")
        return fallback


def generate_welcome_message(player_name: str) -> str:
    user_prompt = f'ผู้เรียนชื่อ "{player_name}" เพิ่งกด Start เริ่มการฝึกประกอบโดรน กรุณาต้อนรับและบอกขั้นตอนแรก'
    fallback = f"ยินดีต้อนรับคุณ {player_name} เริ่มจากการประกอบขาตั้ง (Stand) ก่อนนะครับ"
    return _chat(INSTRUCTION_AGENT_PROMPT, user_prompt, fallback)


def generate_mistake_hint(
    current_mistake: dict[str, Any], mistake_history: list[dict[str, Any]]
) -> str:
    history_lines = "\n".join(
        f"- ครั้งที่ {i + 1}: piece={m['piece_id']} group={m['group_id']} "
        f"expected_group={m['expected_group']} reason={m['reason']}"
        for i, m in enumerate(mistake_history)
    ) or "(ยังไม่มีประวัติความผิดพลาดก่อนหน้านี้)"

    user_prompt = f"""
ผู้เรียนเพิ่งประกอบผิดพลาด:
- ชิ้นที่วางผิด: {current_mistake['piece_id']}
- กลุ่มของชิ้นนี้: {current_mistake['group_id']}
- กลุ่มที่ควรประกอบตอนนี้: {current_mistake['expected_group']}
- สาเหตุ: {current_mistake['reason']}
- จำนวนครั้งที่ผิดสะสมในรอบนี้: {current_mistake['mistake_count']}
- เวลาที่ใช้ไปแล้ว: {current_mistake['elapsed_time']} วินาที

ประวัติความผิดพลาดในรอบนี้:
{history_lines}

กรุณาให้คำใบ้ที่เหมาะสมกับสถานการณ์นี้
""".strip()

    fallback = "ลองสังเกตขั้นตอนที่ต้องทำตอนนี้อีกครั้งนะครับ ค่อยๆ ทำไปทีละขั้นได้เลย"
    return _chat(HINT_AGENT_PROMPT, user_prompt, fallback)


def generate_stuck_hint(stuck_info: dict[str, Any]) -> str:
    user_prompt = f"""
ผู้เรียนติดขัด ไม่ขยับมา {stuck_info['idle_seconds']} วินาทีแล้ว
- กลุ่มที่กำลังประกอบอยู่: {stuck_info['current_group']}
- ประกอบไปแล้ว: {stuck_info['placed_count']} จาก {stuck_info['required_count']} ชิ้น
- เวลาที่ใช้ไปแล้ว: {stuck_info['elapsed_time']} วินาที

กรุณาให้กำลังใจและชี้แนะขั้นตอนถัดไปแบบกว้างๆ
""".strip()

    fallback = "ไม่เป็นไรนะครับ ลองมองหาชิ้นส่วนที่เหลือในกลุ่มนี้แล้วค่อยๆ ประกอบต่อได้เลย"
    return _chat(HINT_AGENT_PROMPT, user_prompt, fallback)


def generate_feedback(
    score: int, completion_time: float, mistake_count: int
) -> str:
    user_prompt = f"""
ผู้เรียนประกอบโดรนเสร็จสมบูรณ์แล้ว
- คะแนนที่ได้: {score} คะแนน (เต็ม 100)
- เวลาที่ใช้: {completion_time} วินาที
- จำนวนครั้งที่ผิดพลาดทั้งหมด: {mistake_count} ครั้ง

กรุณาสรุปผลการฝึกและให้คำแนะนำสำหรับรอบถัดไป
""".strip()

    fallback = f"ยินดีด้วยครับ ประกอบโดรนสำเร็จ ได้ {score} คะแนน ลองฝึกอีกครั้งเพื่อลดจำนวนข้อผิดพลาดดูนะครับ"
    return _chat(FEEDBACK_AGENT_PROMPT, user_prompt, fallback)
