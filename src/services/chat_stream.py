"""Sự kiện SSE cho POST /chat/stream (docs/card-schema.md mục 7).

`stream_events` chạy agent bằng `astream` và đổi các bước của graph thành sự kiện tiếng Việt: `meta`, `status`, `card`,
rồi đúng một trong `done` | `interrupt` | `error`. KHÔNG BAO GIỜ lộ tên công cụ hay chi tiết lỗi ra ngoài. Thẻ (`card`) do
server dựng từ DB cho đúng người xem (agent chỉ nêu id luồng qua `card_refs`), không do LLM viết, nên tắt LLM thì nút vẫn dùng được.
`with_keepalive` chèn dòng chú thích mỗi KEEPALIVE_SECONDS khi lặng, để proxy không cắt kết nối.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from collections.abc import AsyncIterator, Callable
from typing import Any

from starlette.concurrency import run_in_threadpool

from src.models.cards import Card

logger = logging.getLogger("ai20k.stream")

KEEPALIVE_SECONDS = 15
MAX_CARD_REFS = 5
ERROR_MESSAGE = "Trợ lý tạm thời không trả lời được. Thẻ và nút vẫn dùng được."
RESUME_PATH = "/api/v1/chat/resume"

# Tên node của graph -> nhãn tiếng Việt cho người dùng (không bao giờ hiện tên node hay tên tool)
STATUS_LABELS: dict[str, str] = {
    "guardrail_check": "Đang kiểm tra yêu cầu",
    "reason": "Đang suy nghĩ",
    "act": "Đang tra cứu thông tin",
    "assess": "Đang kiểm tra lại kết quả",
    "finalize": "Đang soạn câu trả lời",
    "finalize_with_partial": "Đang soạn câu trả lời",
}
# Hành động rủi ro chờ người xác nhận -> nhãn tiếng Việt (tool lạ thì dùng nhãn chung, không lộ tên)
ACTION_LABELS: dict[str, str] = {}  # Trợ lý hiện không có tool rủi ro (chỉ đọc + soạn nháp)
DEFAULT_ACTION_LABEL = "Một hành động cần bạn xác nhận"
DEFAULT_QUESTION = "Bạn có đồng ý cho trợ lý thực hiện hành động này không?"

Event = tuple[str, dict[str, Any]]
# (id luồng agent nêu, bản nháp đơn nếu có) -> thẻ dựng cho đúng người gọi
BuildCards = Callable[[list[str], dict[str, Any] | None], list[Card]]


def encode(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _interrupt_event(session_id: str, interrupts: Any) -> Event:
    payload = getattr(interrupts[0], "value", interrupts[0]) if interrupts else {}
    tool = payload.get("tool") if isinstance(payload, dict) else None
    question = payload.get("question") if isinstance(payload, dict) else None
    return "interrupt", {
        "session_id": session_id,
        "question": question if isinstance(question, str) and question else DEFAULT_QUESTION,
        "action": ACTION_LABELS.get(tool, DEFAULT_ACTION_LABEL),
        "resume_path": RESUME_PATH,
    }


async def stream_events(
    agent: Any, payload: Any, config: dict, session_id: str, build_cards: BuildCards
) -> AsyncIterator[Event]:
    """Sự kiện của một lượt chat. Lỗi giữa chừng thành sự kiện `error` (không ném ra ngoài)."""
    yield "meta", {"session_id": session_id}
    last_status: str | None = None
    refs: list[str] = []
    response = ""
    interrupts: Any = None
    draft: dict[str, Any] | None = None
    citations: list[dict[str, Any]] = []
    try:
        async for chunk in agent.astream(payload, config=config, stream_mode="updates"):
            for node, update in chunk.items():
                if node == "__interrupt__":
                    interrupts = update
                    continue
                label = STATUS_LABELS.get(node)
                if label and label != last_status:
                    last_status = label
                    yield "status", {"text": label}
                if isinstance(update, dict):
                    if isinstance(update.get("response"), str) and update["response"]:
                        response = update["response"]
                    for ref in update.get("card_refs") or []:
                        if isinstance(ref, str) and ref not in refs:
                            refs.append(ref)
                    if isinstance(update.get("draft_leave"), dict):
                        draft = update["draft_leave"]
                    for c in update.get("citations") or []:
                        if isinstance(c, dict) and c.get("id") not in {x["id"] for x in citations}:
                            citations.append({k: c.get(k) for k in ("id", "source", "title", "text", "verified", "url")})
        # build_cards dùng SQLAlchemy đồng bộ: chạy trong threadpool để không chặn event loop (và keep-alive)
        cards = await run_in_threadpool(build_cards, refs[:MAX_CARD_REFS], draft) if (refs or draft) else []
        for card in cards:  # thẻ phát trước cả khi dừng ở interrupt: agent đã nêu ca liên quan tới câu hỏi xác nhận
            yield "card", {"card": card.model_dump(mode="json")}
        if interrupts:
            yield _interrupt_event(session_id, interrupts)
            return
        # citations: đoạn quy chế đã trích (đã qua verifier: câu trả lời chỉ còn mã có ở đây)
        yield "done", {"session_id": session_id, "response": response, "citations": citations}
    except Exception:  # noqa: BLE001  mọi lỗi của graph/LLM thành sự kiện error chung, chi tiết chỉ vào log
        logger.exception("FAILED /chat/stream session=%s", session_id)
        yield "error", {"code": "llm_unavailable", "message": ERROR_MESSAGE}


async def encoded(events: AsyncIterator[Event]) -> AsyncIterator[str]:
    async for event, data in events:
        yield encode(event, data)


async def with_keepalive(chunks: AsyncIterator[str], interval: float | None = None) -> AsyncIterator[str]:
    """Chuyển tiếp chunk; im lặng quá `interval` giây thì chèn `: keep-alive` (dòng chú thích SSE, client bỏ qua)."""
    wait = KEEPALIVE_SECONDS if interval is None else interval
    queue: asyncio.Queue[Any] = asyncio.Queue()
    finished = object()

    async def pump() -> None:
        try:
            async for chunk in chunks:
                await queue.put(chunk)
        finally:
            await queue.put(finished)

    task = asyncio.create_task(pump())
    try:
        while True:
            try:
                item = await asyncio.wait_for(queue.get(), timeout=wait)
            except TimeoutError:
                yield ": keep-alive\n\n"
                continue
            if item is finished:
                return
            yield item
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await task
