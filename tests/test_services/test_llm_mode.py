"""Chế độ Trợ lý: key thật -> LLM, rỗng hoặc chuỗi mẫu -> Trợ lý tắt; /health báo chế độ, không bao giờ lộ key."""

import pytest

from src.agents import graph
from src.config import get_settings
from src.services import llm


@pytest.fixture
def key(monkeypatch):
    def set_key(value: str):
        monkeypatch.setattr(get_settings(), "openai_api_key", value)

    return set_key


@pytest.mark.parametrize("value", ["", "   ", "sk-your-key-here", "<openai-key>", "changeme"])
def test_empty_or_placeholder_key_means_disabled(key, value):
    key(value)
    assert llm.llm_enabled() is False
    assert llm.mode_info() == {"agent_mode": "disabled", "llm_provider": None}
    assert graph.default_fns()[0] is graph.disabled_reason


def test_real_looking_key_means_llm_and_lists_models(key):
    key("sk-proj-abc123def456")
    info = llm.mode_info()
    assert llm.llm_enabled() and info["agent_mode"] == "llm" and info["model_generate"] == get_settings().model_generate
    assert "sk-proj-abc123def456" not in str(info)
    assert graph.default_fns()[0] is graph.llm_reason


async def test_health_reports_mode_and_policy_search_without_secrets(client, key):
    key("sk-proj-abc123def456")
    body = (await client.get("/health")).json()
    assert body["agent_mode"] == "llm" and body["policy_search"] == "keyword"  # tests/conftest.py ép từ khóa
    assert "sk-proj" not in str(body)


def test_openai_compatible_base_url_and_effort_reach_the_client(key, monkeypatch):
    s = get_settings()
    key("local-proxy-key")
    monkeypatch.setattr(s, "openai_base_url", "http://127.0.0.1:3425/v1")
    monkeypatch.setattr(s, "llm_reasoning_effort", "high")
    client = llm.get_llm("classify")
    assert str(client.openai_api_base) == "http://127.0.0.1:3425/v1"
    assert client.reasoning_effort == "high"
    info = llm.mode_info()
    assert info["llm_provider"] == "openai-compatible (127.0.0.1:3425)" and info["reasoning_effort"] == "high"
    assert "local-proxy-key" not in str(info)


def test_default_client_has_no_base_url_or_effort(key, monkeypatch):
    key("sk-proj-abc123def456")
    monkeypatch.setattr(get_settings(), "openai_base_url", "")  # không phụ thuộc .env trên máy
    monkeypatch.setattr(get_settings(), "llm_reasoning_effort", "")
    client = llm.get_llm("generate")
    assert client.openai_api_base is None and client.reasoning_effort is None
    assert llm.mode_info()["llm_provider"] == "openai"


def test_structured_method_comes_from_settings(key, monkeypatch):
    from langchain_core.runnables import RunnableLambda
    from pydantic import BaseModel

    class Out(BaseModel):
        x: int

    key("sk-proj-abc123def456")
    seen = {}

    def fake(self, schema, **kw):
        seen.update(kw)
        return RunnableLambda(lambda _: Out(x=1))

    monkeypatch.setattr(llm.ChatOpenAI, "with_structured_output", fake)
    monkeypatch.setattr(get_settings(), "llm_structured_method", "function_calling")
    assert llm.get_structured_llm("classify", Out).invoke("?").x == 1 and seen == {"method": "function_calling"}


def test_client_has_bounded_timeout_and_retries(key, monkeypatch):
    key("sk-proj-abc123def456")
    monkeypatch.setattr(get_settings(), "llm_timeout_seconds", 45.0)
    monkeypatch.setattr(get_settings(), "llm_max_retries", 1)
    client = llm.get_llm("classify")
    assert client.request_timeout == 45.0 and client.max_retries == 1


def test_health_label_never_shows_credentials_in_the_base_url(monkeypatch):
    monkeypatch.setattr(get_settings(), "openai_base_url", "https://nguoi:matkhau@llm.example.com:8443/v1?key=bimat")
    assert llm.provider_label() == "openai-compatible (llm.example.com:8443)"
    monkeypatch.setattr(get_settings(), "openai_base_url", "nguoi:matkhau@llm.example.com")
    assert "matkhau" not in llm.provider_label()


def test_tracing_disabled_when_flag_false_or_placeholder_key(monkeypatch):
    import os

    s = get_settings()
    monkeypatch.setenv("LANGCHAIN_TRACING_V2", "true")
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setattr(s, "langchain_tracing_v2", False)
    monkeypatch.setattr(s, "langchain_api_key", "lsv2_pt_real_looking_key")
    assert llm.configure_tracing(s) is False
    assert os.environ["LANGCHAIN_TRACING_V2"] == "false"
    assert os.environ["LANGSMITH_TRACING"] == "false"
    assert llm.tracing_info(s) == {"tracing": "disabled", "tracing_project": None}

    monkeypatch.setattr(s, "langchain_tracing_v2", True)
    monkeypatch.setattr(s, "langchain_api_key", "your-key-here")
    assert llm.configure_tracing(s) is False
    assert os.environ["LANGCHAIN_TRACING_V2"] == "false"
    assert llm.tracing_info(s) == {"tracing": "disabled", "tracing_project": None}


async def test_tracing_enabled_exports_env_and_health_hides_key(client, monkeypatch):
    import os

    s = get_settings()
    monkeypatch.delenv("LANGCHAIN_TRACING_V2", raising=False)
    monkeypatch.delenv("LANGSMITH_TRACING", raising=False)
    monkeypatch.delenv("LANGCHAIN_API_KEY", raising=False)
    monkeypatch.delenv("LANGSMITH_API_KEY", raising=False)
    monkeypatch.delenv("LANGCHAIN_PROJECT", raising=False)
    monkeypatch.delenv("LANGSMITH_PROJECT", raising=False)
    monkeypatch.delenv("LANGCHAIN_ENDPOINT", raising=False)
    monkeypatch.delenv("LANGSMITH_ENDPOINT", raising=False)
    monkeypatch.setattr(s, "langchain_tracing_v2", True)
    monkeypatch.setattr(s, "langchain_api_key", "lsv2_pt_secret_key_12345")
    monkeypatch.setattr(s, "langchain_project", "p069-demo")
    monkeypatch.setattr(s, "langchain_endpoint", "https://eu.api.smith.langchain.com")

    try:
        assert llm.configure_tracing(s) is True
        assert os.environ["LANGCHAIN_TRACING_V2"] == "true"
        assert os.environ["LANGSMITH_TRACING"] == "true"
        assert os.environ["LANGCHAIN_API_KEY"] == "lsv2_pt_secret_key_12345"
        assert os.environ["LANGSMITH_PROJECT"] == "p069-demo"
        assert os.environ["LANGCHAIN_ENDPOINT"] == "https://eu.api.smith.langchain.com"
        assert os.environ["LANGSMITH_ENDPOINT"] == "https://eu.api.smith.langchain.com"

        body = (await client.get("/health")).json()
        assert body["tracing"] == "langsmith"
        assert body["tracing_project"] == "p069-demo"
        assert "lsv2_pt_secret" not in str(body)
    finally:
        monkeypatch.setattr(s, "langchain_tracing_v2", False)
        llm.configure_tracing(s)


def test_chat_config_sets_run_name_tags_and_non_pii_metadata():
    from src.agents.tools.context import ToolContext
    from src.api import routes
    from src.core.approval_config import get_approval_config
    from src.core.auth import CurrentUser
    from src.packs import get_pack

    user = CurrentUser(
        id="u-teacher",
        tenant_id="truong-thcs",
        email="an@school.local",
        name="Nguyễn Văn An",
        role="teacher",
        teacher_id="u-teacher",
    )
    ctx = ToolContext(user=user, cfg=get_approval_config(), pack=get_pack(), session_factory=lambda: None)
    cfg = routes._config("sess-1", ctx, endpoint="chat_stream")
    assert cfg["run_name"] == "p069.chat_stream"
    assert cfg["tags"] == ["role:teacher", "endpoint:chat_stream"]
    assert cfg["metadata"] == {
        "tenant_id": "truong-thcs",
        "role": "teacher",
        "pack": ctx.pack.pack_id,
        "endpoint": "chat_stream",
    }
    assert "an@school.local" not in str(cfg["metadata"])
    assert "Nguyễn Văn An" not in str(cfg["metadata"])
    assert "an@school.local" not in str(cfg["tags"])
    assert "Nguyễn Văn An" not in str(cfg["tags"])
