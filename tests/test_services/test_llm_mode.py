"""Chế độ Trợ lý: key thật -> LLM, rỗng hoặc chuỗi mẫu -> offline; /health báo chế độ, không bao giờ lộ key."""

import pytest

from src.agents import graph
from src.agents.offline import offline_reason
from src.config import get_settings
from src.services import llm


@pytest.fixture
def key(monkeypatch):
    def set_key(value: str):
        monkeypatch.setattr(get_settings(), "openai_api_key", value)

    return set_key


@pytest.mark.parametrize("value", ["", "   ", "sk-your-key-here", "<openai-key>", "changeme"])
def test_empty_or_placeholder_key_means_offline(key, value):
    key(value)
    assert llm.llm_enabled() is False
    assert llm.mode_info() == {"agent_mode": "offline", "llm_provider": None}
    assert graph.default_fns()[0] is offline_reason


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
