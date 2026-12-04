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
