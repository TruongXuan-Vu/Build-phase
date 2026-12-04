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


_PLACEHOLDER_HINTS = ("your-key", "your_key", "sk-your", "<", "changeme", "xxx")


def is_placeholder(key: str) -> bool:
    k = key.strip().lower()
    return not k or any(h in k for h in _PLACEHOLDER_HINTS)


def llm_enabled() -> bool:
    return not is_placeholder(get_settings().openai_api_key)


def mode_info() -> dict[str, object]:
    s = get_settings()
    if not llm_enabled():
        return {"agent_mode": "disabled", "llm_provider": None}
    return {
        "agent_mode": "llm",
        "llm_provider": provider_label(),
        "model_classify": s.model_classify,
        "model_generate": s.model_generate,
        "model_judge": s.model_judge,
        "model_fallback": s.model_fallback or None,
        "reasoning_effort": s.llm_reasoning_effort or None,
    }


def provider_label() -> str:
    base = get_settings().openai_base_url.strip()
    if not base:
        return "openai"
    netloc = urlparse(base if "://" in base else f"//{base}").netloc
    return f"openai-compatible ({netloc.rpartition('@')[2]})"


def get_llm(task_type: TaskType = "generate") -> Any:
    settings = get_settings()

    if task_type == "judge" and settings.model_judge == settings.model_generate:
        raise ValueError(
            "MODEL_JUDGE phải khác MODEL_GENERATE — judge trùng generator "
            "gây self-preference bias (xem team 002 RCA về eval tự khen). "
            "Sửa MODEL_JUDGE trong .env."
        )

    model_name = getattr(settings, _TASK_TO_SETTING[task_type])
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
    if task_type == "judge" or not settings.model_fallback:
        return ChatOpenAI(**kwargs)
    primary = ChatOpenAI(**{**kwargs, "max_retries": 0})
    return primary.with_fallbacks([ChatOpenAI(**{**kwargs, "model": settings.model_fallback})])


def get_structured_llm(task_type: TaskType, schema: type) -> Any:
    return get_llm(task_type).with_structured_output(schema, method=get_settings().llm_structured_method)
