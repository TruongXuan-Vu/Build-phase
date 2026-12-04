"""Mô hình chính từ chối (429) hoặc trả chữ thường thay vì gọi công cụ thì câu hỏi được trả lời bằng MODEL_FALLBACK, với cả gọi có cấu trúc lẫn gọi từng đoạn."""

import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import openai
import pytest
from pydantic import BaseModel

from src.config import get_settings
from src.services.llm import get_llm, get_structured_llm


class Day(BaseModel):
    """Ngày nghỉ."""

    day: str


class BusyPrimary(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def _send(self, status: int, kind: str, body: str):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body.encode())))
        if status == 429:
            self.send_header("Retry-After", "30")
        self.end_headers()
        self.wfile.write(body.encode())

    def do_POST(self):
        asked = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.asked.append(asked["model"])
        if asked["model"] == "ban" or self.server.asked == ["ban-mot-lan"]:
            return self._send(429, "application/json", '{"error": {"message": "rate limited", "code": 429}}')
        head = {"id": "1", "created": 0, "model": asked["model"]}
        if asked["model"] == "noi-suong":
            choice = {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "Nghỉ ngày 10/12."}}
            return self._send(200, "application/json", json.dumps({**head, "object": "chat.completion", "choices": [choice]}))
        if asked.get("stream"):
            chunk = {**head, "object": "chat.completion.chunk", "choices": [{"index": 0, "delta": {"content": "xin chào"}}]}
            return self._send(200, "text/event-stream", f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n")
        call = {"id": "c", "type": "function", "function": {"name": "Day", "arguments": '{"day": "2026-12-10"}'}}
        message = {"role": "assistant", "content": None, "tool_calls": [call]}
        choice = {"index": 0, "finish_reason": "tool_calls", "message": message}
        self._send(200, "application/json", json.dumps({**head, "object": "chat.completion", "choices": [choice]}))


@pytest.fixture
def busy_primary(monkeypatch):
    server = ThreadingHTTPServer(("127.0.0.1", 0), BusyPrimary)
    server.asked = []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("OPENAI_API_KEY", "khoa-thu")
    monkeypatch.setenv("OPENAI_BASE_URL", f"http://127.0.0.1:{server.server_port}/v1")
    monkeypatch.setenv("MODEL_CLASSIFY", "ban")
    monkeypatch.setenv("MODEL_GENERATE", "ban")
    monkeypatch.setenv("LLM_STRUCTURED_METHOD", "function_calling")
    monkeypatch.setenv("LLM_MAX_RETRIES", "0")
    monkeypatch.setenv("MODEL_FALLBACK", "du-phong")
    get_settings.cache_clear()
    yield monkeypatch
    server.shutdown()
    get_settings.cache_clear()


def test_structured_call_is_answered_by_the_fallback(busy_primary):
    assert get_structured_llm("classify", Day).invoke("nghỉ ngày nào").day == "2026-12-10"


def test_streamed_answer_comes_from_the_fallback(busy_primary):
    async def read():
        return "".join([str(c.content) async for c in get_llm("generate").astream("chào")])

    assert asyncio.run(read()) == "xin chào"


def test_fallback_answers_at_once_instead_of_waiting_for_the_busy_model(busy_primary):
    busy_primary.setenv("LLM_MAX_RETRIES", "3")
    get_settings.cache_clear()

    async def ask():
        return await asyncio.wait_for(get_structured_llm("classify", Day).ainvoke("nghỉ ngày nào"), timeout=10)

    assert asyncio.run(ask()).day == "2026-12-10"


def test_without_a_fallback_the_refusal_reaches_the_caller(busy_primary):
    busy_primary.setenv("MODEL_FALLBACK", "")
    get_settings.cache_clear()
    with pytest.raises(openai.RateLimitError):
        get_structured_llm("classify", Day).invoke("nghỉ ngày nào")


def test_prose_instead_of_a_tool_call_goes_to_the_fallback(busy_primary):
    busy_primary.setenv("MODEL_CLASSIFY", "noi-suong")
    get_settings.cache_clear()
    assert get_structured_llm("classify", Day).invoke("nghỉ ngày nào").day == "2026-12-10"


def test_prose_from_the_fallback_gives_the_main_model_another_try(busy_primary):
    busy_primary.setenv("MODEL_CLASSIFY", "ban-mot-lan")
    busy_primary.setenv("MODEL_FALLBACK", "noi-suong")
    get_settings.cache_clear()
    assert get_structured_llm("classify", Day).invoke("nghỉ ngày nào").day == "2026-12-10"


def test_prose_without_a_fallback_is_an_error_not_an_empty_answer(busy_primary):
    busy_primary.setenv("MODEL_CLASSIFY", "noi-suong")
    busy_primary.setenv("MODEL_FALLBACK", "")
    get_settings.cache_clear()
    with pytest.raises(ValueError, match="Day"):
        get_structured_llm("classify", Day).invoke("nghỉ ngày nào")
