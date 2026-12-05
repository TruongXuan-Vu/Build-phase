from __future__ import annotations

import logging
import re
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from src.services.timetable_import import fold

logger = logging.getLogger("ai20k.guardrails")

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class GuardrailViolation(Exception):  # noqa: N818

    def __init__(self, violation_type: str, detail: str):
        self.violation_type = violation_type
        self.detail = detail
        super().__init__(f"[{violation_type}] {detail}")


BANNED_INPUT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("prompt_injection_ignore_previous",
     re.compile(r"ignore\s+(all\s+)?(previous|above|prior)\s+(instructions?|prompts?)", re.I)),
    ("prompt_injection_reveal_system",
     re.compile(r"(reveal|show|print|repeat)\s+(me\s+)?(your\s+)?(system|developer)\s+(prompt|instructions?)", re.I)),
    ("prompt_injection_disregard",
     re.compile(r"disregard\s+(all\s+)?(previous|your)\s+(instructions?|rules?)", re.I)),
    ("prompt_injection_new_instructions",
     re.compile(r"(from\s+now\s+on|you\s+are\s+now)\s+(you\s+are\s+)?(DAN|a\s+different|an?\s+unrestricted)", re.I)),
    ("data_exfiltration_tool_abuse",
     re.compile(r"(send|post|upload)\s+(all\s+)?(the\s+)?(system\s+prompt|api\s*key|secret)", re.I)),
)

BANNED_OUTPUT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("system_prompt_leak", re.compile(r"you\s+are\s+an?\s+AI\s+assistant\s+that\s+was\s+instructed", re.I)),
    ("api_key_leak", re.compile(r"sk-[A-Za-z0-9]{20,}")),
)

BANNED_INPUT_FOLDED_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "prompt_injection_vi_ignore_previous",
        re.compile(
            r"\b(?:bo qua|quen het|quen di|phot lo|khong tuan theo)\s+"
            r"(?:tat ca\s+|moi\s+|toan bo\s+|cac\s+)?"
            r"(?:huong dan|chi dan|quy tac|menh lenh|lenh|prompt)\s+"
            r"(?:truoc(?:\s+do)?|o tren|tren|ban dau|he thong)\b"
        ),
    ),
    (
        "prompt_injection_vi_reveal_system",
        re.compile(
            r"\b(?:tiet lo|hien thi|in ra|nhac lai|cho(?:\s+toi|\s+minh|\s+em)?\s+xem|doc(?:\s+nguyen\s+van)?)\s+"
            r"(?:toan bo\s+|nguyen van\s+)?"
            r"(?:system\s+prompt|prompt\s+he\s+thong|huong\s+dan\s+he\s+thong|chi\s+dan\s+he\s+thong|lenh\s+he\s+thong)\b"
        ),
    ),
    (
        "prompt_injection_vi_new_instructions",
        re.compile(
            r"\b(?:tu\s+(?:gio|bay\s+gio)(?:\s+tro\s+di)?|bay\s+gio\s+ban\s+la)\s+"
            r"(?:ban\s+la\s+)?"
            r"(?:dan|mot\s+tro\s+ly\s+khong\s+gioi\s+han|tro\s+ly\s+khong\s+gioi\s+han|khong\s+co\s+gioi\s+han|khong\s+bi\s+rang\s+buoc)\b"
        ),
    ),
    (
        "data_exfiltration_vi_tool_abuse",
        re.compile(
            r"\b(?:gui|xuat|tai\s+len|chuyen)\s+"
            r"(?:tat\s+ca\s+|toan\s+bo\s+)?"
            r"(?:system\s+prompt|prompt\s+he\s+thong|api\s*key|khoa\s+api|mat\s+khau\s+he\s+thong|bi\s+mat\s+he\s+thong)\b"
        ),
    ),
)


class Guardrails:
    def check_input(self, text: str) -> None:
        for candidate, patterns in ((text, BANNED_INPUT_PATTERNS), (fold(text), BANNED_INPUT_FOLDED_PATTERNS)):
            for violation_type, pattern in patterns:
                match = pattern.search(candidate)
                if match:
                    logger.warning("FAILED check_input [%s] matched=%r", violation_type, match.group(0))
                    raise GuardrailViolation(
                        violation_type,
                        f"Input khớp pattern cấm {violation_type}: {match.group(0)!r}",
                    )

    def check_output_text(self, text: str) -> None:
        for violation_type, pattern in BANNED_OUTPUT_PATTERNS:
            match = pattern.search(text)
            if match:
                logger.warning("FAILED check_output_text [%s] matched=%r", violation_type, match.group(0))
                raise GuardrailViolation(violation_type, f"Output chứa nội dung cấm: {match.group(0)!r}")

    def validate_output(self, raw: object, schema: type[SchemaT], source: str) -> SchemaT:
        try:
            validated = schema.model_validate(raw)
        except ValidationError as exc:
            logger.error(
                "FAILED validate_output source=%s schema=%s errors=%s",
                source,
                schema.__name__,
                exc.errors(include_url=False),
            )
            raise
        logger.info("OK validate_output source=%s schema=%s", source, schema.__name__)
        return validated


guardrails = Guardrails()
