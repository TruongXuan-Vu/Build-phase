from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

from starlette.concurrency import run_in_threadpool

from src.models.cards import Card

logger = logging.getLogger("ai20k.stream")

KEEPALIVE_SECONDS = 15
MAX_CARD_REFS = 5
ERROR_MESSAGE = "Trợ lý tạm thời không trả lời được. Thẻ và nút vẫn dùng được."
RESUME_PATH = "/api/v1/chat/resume"

# Nhãn TẠM tiếng Việt (không bao giờ hiện tên node hay tên tool), phát TRƯỚC việc tương ứng: sự kiện `updates` chỉ đến
# khi một node chạy xong, nên nhãn của việc kế tiếp suy ra từ quyết định vừa có.
THINKING = "Đang hiểu câu hỏi"
REVIEWING = "Đang xem kết quả vừa tra"
ANSWERING = "Đang soạn câu trả lời"
STATUS_LABELS: dict[str, str] = {"finalize": ANSWERING, "finalize_with_partial": ANSWERING}
ANSWER_NODES = frozenset({"finalize", "finalize_with_partial"})
STEP_LABELS: dict[str, str] = {
    "list_my_cases": "Xem đơn nghỉ của bạn",
    "get_case_status": "Xem trạng thái đơn",
    "list_my_substitute_periods": "Xem các tiết bạn được bố trí dạy thay",
    "get_handover_note": "Xem ghi chú bàn giao bài dạy",
    "suggest_substitutes": "Xem tiết chưa có người dạy và gợi ý người thay",
    "lookup_policy": "Tra quy chế của trường",
    "check_leave_balance": "Xem số ngày phép còn lại",
    "count_working_days": "Đếm số ngày làm việc",
    "draft_leave_request": "Soạn nháp đơn nghỉ",
    "my_substitute_summary": "Đếm số tiết dạy thay của bạn",
    "explain_assignment": "Xem lý do bố trí tiết dạy thay",
    "cases_to_approve": "Xem đơn chờ bạn duyệt",
    "my_work_overview": "Xem việc trong ngày theo vai trò của bạn",
    "read_school_data": "Xem thời khóa biểu và dữ liệu trường",
    "submit_my_leave": "Gửi đơn",
    "propose_data_change": "Soạn xem trước thay đổi dữ liệu trường",
}
DEFAULT_STEP_LABEL = "Tra cứu thông tin"
MAX_STEP_DETAIL = 110
ACTION_LABELS: dict[str, str] = {"submit_my_leave": "Gửi đơn tới Ban Giám hiệu"}
DEFAULT_ACTION_LABEL = "Một hành động cần bạn xác nhận"
DEFAULT_QUESTION = "Bạn có đồng ý cho trợ lý thực hiện hành động này không?"

Event = tuple[str, dict[str, Any]]
BuildCards = Callable[[list[str], dict[str, Any] | None], list[Card]]


def step_text(trace_item: dict[str, Any], citations: int = 0) -> str:
    label = STEP_LABELS.get(str(trace_item.get("tool")), DEFAULT_STEP_LABEL)
    output = str(trace_item.get("output") or "").strip()
    if output.startswith(("TOOL_ERROR", "Tham số không hợp lệ")) or not output:
        return f"{label}: chưa tra được"
    if trace_item.get("tool") == "lookup_policy":
        return f"{label}: tìm thấy {citations} đoạn liên quan" if citations else f"{label}: chưa thấy đoạn nào khớp"
    lines = [ln.strip() for ln in output.splitlines() if ln.strip()]
    head = lines[0]
    items = sum(1 for ln in lines[1:] if ln.startswith("- "))
    if head.endswith(":"):
        head = head[:-1].rstrip()
        if items and not head.endswith(")"):
            head += f" ({items} mục)"
    if len(head) > MAX_STEP_DETAIL:
        head = head[: MAX_STEP_DETAIL - 1].rsplit(" ", 1)[0] + "…"
    return f"{label}: {head}"


def _token_text(message: Any) -> str:
    if getattr(message, "tool_call_chunks", None) or getattr(message, "tool_calls", None):
        return ""
    content = getattr(message, "content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):  # một số model trả danh sách khối; chỉ lấy khối chữ
        return "".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return ""


def encode(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def confirmation(interrupts: Any) -> dict[str, str]:
    first = interrupts[0] if isinstance(interrupts, list | tuple) and interrupts else interrupts
    payload = getattr(first, "value", first)
    tool = payload.get("tool") if isinstance(payload, dict) else None
    question = payload.get("question") if isinstance(payload, dict) else None
    action = payload.get("action") if isinstance(payload, dict) else None
    return {
        "question": question if isinstance(question, str) and question else DEFAULT_QUESTION,
        "action": action if isinstance(action, str) and action else ACTION_LABELS.get(tool, DEFAULT_ACTION_LABEL),
        "resume_path": RESUME_PATH,
    }


async def pending_confirmation(agent: Any, session_id: str) -> dict[str, str] | None:
    snapshot = await agent.aget_state({"configurable": {"thread_id": session_id}})
    for task in getattr(snapshot, "tasks", None) or ():
        if task.interrupts:
            return confirmation(task.interrupts)
    return None


def _interrupt_event(session_id: str, interrupts: Any) -> Event:
    return "interrupt", {"session_id": session_id, **confirmation(interrupts)}


async def stream_events(
    agent: Any, payload: Any, config: dict, session_id: str, build_cards: BuildCards
) -> AsyncIterator[Event]:
    yield "meta", {"session_id": session_id}
    yield "status", {"text": THINKING}
    last_status: str | None = THINKING
    decision: dict[str, Any] = {}
    refs: list[str] = []
    response = ""
    interrupts: Any = None
    draft: dict[str, Any] | None = None
    citations: list[dict[str, Any]] = []
    steps_seen = 0
    try:
        async for chunk in agent.astream(payload, config=config, stream_mode=["updates", "messages"]):
            mode, data = chunk if isinstance(chunk, tuple) else ("updates", chunk)
            if mode == "messages":
                message, meta = data if isinstance(data, tuple) else (data, {})
                if isinstance(meta, dict) and meta.get("langgraph_node") in ANSWER_NODES and (text := _token_text(message)):
                    yield "token", {"text": text}
                continue
            for node, update in data.items():
                if node == "__interrupt__":
                    interrupts = update
                    continue
                label = STATUS_LABELS.get(node)
                if node == "reason" and isinstance(update, dict):
                    decision = update.get("last_decision") or {}
                    label = ANSWERING if decision.get("action") == "final" else None
                if node == "act" and isinstance(update, dict) and update.get("tool_trace"):
                    trace = update["tool_trace"]
                    for item in trace[steps_seen:]:
                        if isinstance(item, dict):
                            n_cites = len(update.get("citations") or []) - len(citations)
                            text = step_text(item, max(n_cites, 0))
                            last_status = text
                            yield "status", {"text": text, "step": True}
                    steps_seen = len(trace)
                    failed = str(trace[-1].get("output", "")).startswith(("TOOL_ERROR", "Tham số không hợp lệ"))
                    label = ANSWERING if decision.get("enough_data") and not failed else REVIEWING
                if label and label != last_status:
                    last_status = label
                    yield "status", {"text": label}
                if isinstance(update, dict):
                    if isinstance(update.get("response"), str) and update["response"]:
                        response = update["response"]
                    for ref in update.get("card_refs") or []:
                        if isinstance(ref, str) and ref not in refs:
                            refs.append(ref)
                    if isinstance(update.get("draft_leave"), dict) and update["draft_leave"] != draft:
                        draft = update["draft_leave"]
                        for card in await run_in_threadpool(build_cards, [], draft):
                            yield "card", {"card": card.model_dump(mode="json")}
                    for c in update.get("citations") or []:
                        if isinstance(c, dict) and c.get("id") not in {x["id"] for x in citations}:
                            citations.append({k: c.get(k) for k in ("id", "source", "title", "text", "verified", "url")})
        cards = await run_in_threadpool(build_cards, refs[:MAX_CARD_REFS], None) if refs else []
        for card in cards:
            yield "card", {"card": card.model_dump(mode="json")}
        if interrupts:
            yield _interrupt_event(session_id, interrupts)
            return
        yield "done", {"session_id": session_id, "response": response, "citations": citations}
    except Exception:
        logger.exception("FAILED /chat/stream session=%s", session_id)
        yield "error", {"code": "llm_unavailable", "message": ERROR_MESSAGE}


async def recorded(events: AsyncIterator[Event], save: Callable[[str], Awaitable[None]]) -> AsyncIterator[Event]:
    async for event, data in events:
        if event == "done" and data.get("response"):
            await save(str(data["response"]))
        elif event == "interrupt" and data.get("question"):
            await save(str(data["question"]))
        yield event, data


async def encoded(events: AsyncIterator[Event]) -> AsyncIterator[str]:
    async for event, data in events:
        yield encode(event, data)


async def with_keepalive(chunks: AsyncIterator[str], interval: float | None = None) -> AsyncIterator[str]:
    """`with_keepalive` chèn dòng chú thích mỗi KEEPALIVE_SECONDS khi lặng, để proxy không cắt kết nối."""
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
