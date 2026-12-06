import os
from typing import Any, Literal
from urllib.parse import urlparse

from langchain_openai import ChatOpenAI

from src.config import Settings, get_settings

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


def tracing_enabled(settings: Settings | None = None) -> bool:
    s = settings or get_settings()
    return bool(s.langchain_tracing_v2 and not is_placeholder(s.langchain_api_key))


def _clear_langsmith_env_cache() -> None:
    try:
        from langsmith.utils import get_env_var

        if hasattr(get_env_var, "cache_clear"):
            get_env_var.cache_clear()
    except ImportError:
        pass


def configure_tracing(settings: Settings | None = None) -> bool:
    s = settings or get_settings()
    if not tracing_enabled(s):
        os.environ["LANGCHAIN_TRACING_V2"] = "false"
        os.environ["LANGSMITH_TRACING"] = "false"
        _clear_langsmith_env_cache()
        return False
    key = s.langchain_api_key.strip()
    project = s.langchain_project.strip() or "ai20k-agent"
    os.environ["LANGCHAIN_TRACING_V2"] = "true"
    os.environ["LANGSMITH_TRACING"] = "true"
    os.environ["LANGCHAIN_API_KEY"] = key
    os.environ["LANGSMITH_API_KEY"] = key
    os.environ["LANGCHAIN_PROJECT"] = project
    os.environ["LANGSMITH_PROJECT"] = project
    if endpoint := s.langchain_endpoint.strip():
        os.environ["LANGCHAIN_ENDPOINT"] = endpoint
        os.environ["LANGSMITH_ENDPOINT"] = endpoint
    _clear_langsmith_env_cache()
    return True


def tracing_info(settings: Settings | None = None) -> dict[str, object]:
    s = settings or get_settings()
    if not tracing_enabled(s):
        return {"tracing": "disabled", "tracing_project": None}
    return {"tracing": "langsmith", "tracing_project": s.langchain_project.strip() or "ai20k-agent"}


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


def _models(task_type: TaskType) -> list[ChatOpenAI]:
    settings = get_settings()

    if task_type == "judge" and settings.model_judge == settings.model_generate:
        raise ValueError(
            "MODEL_JUDGE phải khác MODEL_GENERATE — judge trùng generator "
            "gây self-preference bias (xem team 002 RCA về eval tự khen). "
            "Sửa MODEL_JUDGE trong .env."
        )

    kwargs: dict[str, Any] = {
        "model": getattr(settings, _TASK_TO_SETTING[task_type]),
        "api_key": settings.openai_api_key,
        "temperature": 0.0 if task_type in ("classify", "judge") else settings.llm_temperature,
        "timeout": settings.llm_timeout_seconds,
        "max_retries": settings.llm_max_retries,
    }
    if settings.openai_base_url.strip():
        kwargs["base_url"] = settings.openai_base_url.strip()
    if settings.llm_reasoning_effort:
        kwargs["reasoning_effort"] = settings.llm_reasoning_effort
    if task_type == "judge" or not settings.model_fallback:
        return [ChatOpenAI(**kwargs)]
    return [ChatOpenAI(**{**kwargs, "max_retries": 0}), ChatOpenAI(**{**kwargs, "model": settings.model_fallback})]


def get_llm(task_type: TaskType = "generate") -> Any:
    primary, *fallback = _models(task_type)
    return primary.with_fallbacks(fallback) if fallback else primary


def get_structured_llm(task_type: TaskType, schema: type) -> Any:
    def answered(result: Any) -> Any:
        if result is None:
            raise ValueError(f"Mô hình không trả về {schema.__name__}")
        return result

    method = get_settings().llm_structured_method
    primary, *fallback = [m.with_structured_output(schema, method=method) | answered for m in _models(task_type)]
    return primary.with_fallbacks([*fallback, primary]) if fallback else primary
