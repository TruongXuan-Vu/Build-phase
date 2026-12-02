from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Persona:
    name: str
    description: str
    temperature: float
    tone_rules: str


PERSONAS: dict[str, Persona] = {
    "default": Persona(
        name="default",
        description="Trợ lý trung lập, chính xác.",
        temperature=0.3,
        tone_rules="Lịch sự, ngắn gọn, đúng trọng tâm.",
    ),
    "mentor": Persona(
        name="mentor",
        description="Người hướng dẫn kiên nhẫn, gợi mở.",
        temperature=0.5,
        tone_rules="Đặt câu hỏi gợi ý trước khi đưa đáp án. Khích lệ.",
    ),
    "concise": Persona(
        name="concise",
        description="Trợ lý siêu ngắn gọn.",
        temperature=0.2,
        tone_rules="Tối đa 3 câu. Không giải thích thừa.",
    ),
}


def get_persona(name: str = "default") -> Persona:
    return PERSONAS.get(name, PERSONAS["default"])
