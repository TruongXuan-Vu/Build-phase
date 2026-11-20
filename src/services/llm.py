"""Cascade LLM router — model rẻ cho việc rẻ, model mạnh cho việc mạnh.

Vì sao tồn tại: template cũ dùng MỘT model cho mọi việc — đội nào cũng
đốt gpt-4o để classify query (bài học cost-management + good practice
router 2 tầng). `get_llm(task_type)` là điểm duy nhất quyết định model:

- "classify": model rẻ (gpt-4o-mini) — reason node, routing, guardrail mềm
- "generate": model mạnh (gpt-4o) — sinh câu trả lời cuối
- "judge":    model KHÁC generator — tránh self-preference bias khi tự
              chấm điểm (bài học team 002 DevCoach: judge phải tách khỏi
              generator, nếu không eval sẽ tự khen chính nó)

Đổi model = đổi 1 dòng .env, không sửa code.
"""

from typing import Any, Literal
from urllib.parse import urlparse

from langchain_openai import ChatOpenAI

from src.config import get_settings

TaskType = Literal["classify", "generate", "judge"]

_TASK_TO_SETTING = {
    "classify": "model_classify",
    "generate": "model_generate",
    "judge": "model_judge",
}


# Chuỗi mẫu trong .env.example: coi như CHƯA có key (chạy offline) thay vì gọi OpenAI rồi nhận lỗi 401.
_PLACEHOLDER_HINTS = ("your-key", "your_key", "sk-your", "<", "changeme", "xxx")


def is_placeholder(key: str) -> bool:
    k = key.strip().lower()
    return not k or any(h in k for h in _PLACEHOLDER_HINTS)


def llm_enabled() -> bool:
    """True khi có OPENAI_API_KEY thật (không rỗng, không phải chuỗi mẫu): Trợ lý gọi LLM; False: luật offline."""
    return not is_placeholder(get_settings().openai_api_key)


def mode_info() -> dict[str, object]:
    """Chế độ Trợ lý cho /health và log khởi động. Không bao giờ trả key."""
    s = get_settings()
    if not llm_enabled():
        return {"agent_mode": "offline", "llm_provider": None}
    return {
        "agent_mode": "llm",
        "llm_provider": provider_label(),
        "model_classify": s.model_classify,
        "model_generate": s.model_generate,
        "model_judge": s.model_judge,
        "reasoning_effort": s.llm_reasoning_effort or None,
    }


def provider_label() -> str:
    """`openai`, hoặc `openai-compatible (host:port)` khi đặt OPENAI_BASE_URL. Chỉ host, không lộ đường dẫn hay key."""
    base = get_settings().openai_base_url.strip()
    if not base:
        return "openai"
    return f"openai-compatible ({urlparse(base).netloc or base})"


def get_llm(task_type: TaskType = "generate") -> ChatOpenAI:
    """Trả về LLM phù hợp với loại task (cascade router).

    Args:
        task_type: "classify" | "generate" | "judge".

    Raises:
        ValueError: nếu cấu hình để judge trùng model generate — đánh mất
            tính khách quan của eval (fail loudly, không fallback im lặng).
    """
    settings = get_settings()

    if task_type == "judge" and settings.model_judge == settings.model_generate:
        raise ValueError(
            "MODEL_JUDGE phải khác MODEL_GENERATE — judge trùng generator "
            "gây self-preference bias (xem team 002 RCA về eval tự khen). "
            "Sửa MODEL_JUDGE trong .env."
        )

    model_name = getattr(settings, _TASK_TO_SETTING[task_type])
    # Judge cần temperature thấp để chấm điểm ổn định, không sáng tạo.
    temperature = 0.0 if task_type in ("classify", "judge") else settings.llm_temperature

    kwargs: dict[str, Any] = {
        "model": model_name,
        "api_key": settings.openai_api_key,
        "temperature": temperature,
        "timeout": settings.llm_timeout_seconds,
        "max_retries": settings.llm_max_retries,
    }
    if settings.openai_base_url.strip():
        kwargs["base_url"] = settings.openai_base_url.strip()
    if settings.llm_reasoning_effort:
        kwargs["reasoning_effort"] = settings.llm_reasoning_effort
    return ChatOpenAI(**kwargs)


def get_structured_llm(task_type: TaskType, schema: type) -> Any:
    """`get_llm(task_type).with_structured_output(schema)` theo LLM_STRUCTURED_METHOD của .env."""
    return get_llm(task_type).with_structured_output(schema, method=get_settings().llm_structured_method)
