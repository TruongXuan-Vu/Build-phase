"""API routes v2 — truyền thread_id cho checkpointer để HITL resume hoạt động.

Vì sao đổi: graph v2 compile với MemorySaver — invoke bắt buộc có
`config={"configurable": {"thread_id": ...}}`. Client giữ session_id,
gửi lại kèm Command(resume=...) khi user duyệt/từ chối hành động rủi ro.

/chat và /chat/resume cần Bearer token. `session_id` do SERVER sinh khi /chat không nhận session_id, và được gắn với
(tenant_id, user_id) của người gọi (src/services/chat_threads.py). Client chỉ dùng lại được thread của chính mình; thread
của người khác hoặc không tồn tại đều trả 404 như nhau, client cũng không tự đặt được session_id mới.

Mỗi người dùng MỘT cuộc trò chuyện liên tục (docs/ui-v2.md): bỏ trống `session_id` là vào cuộc trò chuyện đó (không mở
phiên mới). Tin nhắn được lưu (GET /api/v1/assistant/conversation), trao đổi cũ được tóm tắt vào trí nhớ, và trí nhớ được
đưa vào ngữ cảnh mỗi lượt (src/services/assistant_memory.py).
"""

import asyncio
import logging
import weakref
from collections.abc import AsyncIterator
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from langgraph.types import Command
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from src.agents.graph import agent
from src.agents.tools.context import ToolContext
from src.agents.tools.overview import describe_asker
from src.core.approval_config import ApprovalConfig, get_approval_config
from src.core.auth import CurrentUser, get_current_user
from src.core.errors import ApiError, NotFound
from src.db.base import get_session
from src.models.schemas import ChatRequest, ChatResponse, PendingConfirmation
from src.packs import get_pack
from src.services import assistant_memory as memo
from src.services import cards as card_svc
from src.services import chat_stream
from src.services.chat_threads import chat_threads

logger = logging.getLogger("ai20k.api")

router = APIRouter()


def _config(session_id: str, ctx: ToolContext | None = None) -> dict:
    """`tool_ctx`: ai đang hỏi + phiên DB chỉ đọc cho tool của agent (KHÔNG lấy danh tính từ tham số LLM sinh)."""
    configurable: dict = {"thread_id": session_id}
    if ctx is not None:
        configurable["tool_ctx"] = ctx
    return {"configurable": configurable}


def _tool_ctx(user: CurrentUser, session: Session, config: ApprovalConfig) -> ToolContext:
    bind = session.get_bind()  # cùng engine với phiên của request (test override get_session vẫn đúng)
    return ToolContext(user=user, cfg=config, pack=get_pack(), session_factory=lambda: Session(bind=bind))


def _viewing(thread_id: str | None, session: Session, user: CurrentUser, config: ApprovalConfig) -> dict | None:
    """Luồng người dùng đang mở khi nhắn, CHỈ khi họ xem được luồng đó (dựng từ DB như thẻ); không thì None.

    Client chỉ gửi id luồng: tên, trạng thái và mã ca lấy từ server, nên không ai gắn được ca ngoài quyền vào câu hỏi."""
    if not thread_id:
        return None
    try:
        thread = card_svc.get_thread(session, user, thread_id, config).thread
    except NotFound:
        return None
    return {"thread_id": thread.id, "case_id": thread.case_id, "summary": f"{thread.title} ({thread.subtitle})"}


def _payload(message: str, ctx: ToolContext, viewing: dict | None = None, memory: list[str] | None = None) -> dict:
    """Đầu vào một lượt: câu hỏi, mô tả VAI TRÒ người hỏi (duyệt đơn? điều phối?) để LLM chọn đúng tool theo vai trò,
    luồng đang mở (`viewing`) và điều trợ lý nhớ về người hỏi (`memory`). Luôn ghi `viewing` và `memory` (kể cả rỗng) để
    lượt sau của cùng phiên không dùng lại giá trị cũ."""
    return {"query": message, "asker": describe_asker(ctx), "viewing": viewing, "memory": list(memory or [])}


def _require_own_thread(session_id: str, user: CurrentUser) -> None:
    # Sai chủ và không tồn tại cho cùng một lỗi, để không lộ thread của người khác có tồn tại hay không
    if not chat_threads.owns(session_id, user.tenant_id, user.id):
        raise NotFound("Không tìm thấy phiên chat")


def _session_for(request: ChatRequest, user: CurrentUser) -> str:
    """Bỏ trống `session_id` thì vào cuộc trò chuyện duy nhất của người gọi; có thì phải là thread của chính người gọi
    (nếu không 404). Thread cũ do client cũ giữ vẫn dùng tiếp được."""
    if request.session_id is None:
        return chat_threads.for_user(user.tenant_id, user.id)
    _require_own_thread(request.session_id, user)
    return request.session_id


class NothingPendingError(ApiError):
    status_code = 409
    code = "nothing_pending"


# Một lượt chạy tại một thời điểm trên mỗi thread (hai tab, bấm "Đồng ý" hai lần): kiểm tra "còn chờ xác nhận", chạy
# graph VÀ ghi câu hỏi/câu trả lời vào cuộc trò chuyện nằm trong cùng một khóa, nên lần bấm thứ hai thấy đã hết chờ và
# thứ tự lưu luôn là hỏi-đáp của từng lượt. Khóa chỉ trong MỘT tiến trình: Trợ lý phải chạy với một worker (uvicorn
# --workers 1, docs/api-contract.md). Mỗi thread một khóa, tự bỏ khỏi bản đồ khi không còn ai giữ hay chờ (weakref).
_thread_locks: weakref.WeakValueDictionary[str, asyncio.Lock] = weakref.WeakValueDictionary()


def _thread_lock(session_id: str) -> asyncio.Lock:
    return _thread_locks.setdefault(session_id, asyncio.Lock())


async def pending_confirmation(session_id: str) -> PendingConfirmation | None:
    """Câu hỏi xác nhận còn chờ trên thread (GET /assistant/conversation dùng để hiện lại nút Đồng ý / Không)."""
    pending = await chat_stream.pending_confirmation(agent, session_id)
    return PendingConfirmation(**pending) if pending else None


def _to_chat_response(result: dict, session_id: str) -> ChatResponse:
    # Cả /chat lẫn /chat/resume đều có thể dừng ở interrupt. Chỉ trả câu hỏi và nhãn, KHÔNG lộ tên công cụ hay tham số.
    if "__interrupt__" in result:
        pending = PendingConfirmation(**chat_stream.confirmation(result["__interrupt__"]))
        return ChatResponse(
            response=pending.question, analysis="Chờ bạn xác nhận", session_id=session_id, confirmation=pending
        )
    analysis = "; ".join(chat_stream.step_text(t) for t in result.get("tool_trace", []))
    return ChatResponse(response=result.get("response", ""), analysis=analysis, session_id=session_id)


@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> ChatResponse:
    """Chat với AI agent. Nếu agent đang chờ human review, response chứa hướng dẫn resume.

    Bỏ trống `session_id` → server mở thread mới. Có `session_id` → phải là thread của chính người gọi, nếu không 404."""
    session_id = _session_for(request, user)
    bind = session.get_bind()
    try:
        viewing = _viewing(request.viewing_thread_id, session, user, config)
        async with _thread_lock(session_id):
            memory = await run_in_threadpool(memo.start_turn, bind, user, request.message)
            result = await agent.ainvoke(
                _payload(request.message, ctx := _tool_ctx(user, session, config), viewing, memory),
                config=_config(session_id, ctx),
            )
            response = _to_chat_response(result, session_id)
            await run_in_threadpool(memo.record, bind, user, memo.ASSISTANT, response.response)
        return response
    except Exception as exc:
        logger.error("FAILED /chat — %s", exc)
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/chat/stream")
async def chat_stream_endpoint(
    request: ChatRequest,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> StreamingResponse:
    """Như /chat nhưng trả `text/event-stream` (docs/card-schema.md mục 7): meta, status, card, rồi done | interrupt | error.

    Lỗi trước khi stream bắt đầu (chưa đăng nhập, session_id không phải của mình, body sai) vẫn là HTTP 401/404/400 như /chat.
    Lỗi giữa chừng là sự kiện `error` chung, không lộ chi tiết. Thẻ trong sự kiện `card` dựng từ DB cho đúng người gọi."""
    session_id = _session_for(request, user)
    viewing = _viewing(request.viewing_thread_id, session, user, config)
    bind = session.get_bind()

    def build_cards(refs: list[str], draft: dict | None = None) -> list:
        cards = []
        for ref in refs:  # id do agent nêu có thể sai hoặc ngoài quyền: bỏ qua, không lộ
            if viewing is not None and ref == viewing["thread_id"]:
                continue  # thẻ của luồng đang mở đã nằm ngay trên màn hình: không phát lại bản thứ hai
            try:
                cards.extend(card_svc.get_thread(session, user, ref, config).cards)
            except NotFound:
                continue
        if draft is not None:
            cards.append(card_svc.leave_draft_card(user, config, draft, session_id))
        return cards

    async def turn() -> AsyncIterator:
        # Ghi câu của người dùng trong khóa của thread: lượt khác đang chạy (vd đang gửi đơn sau "Đồng ý") lưu xong
        # cặp hỏi-đáp của nó trước
        async with _thread_lock(session_id):
            try:
                memory = await run_in_threadpool(memo.start_turn, bind, user, request.message)
            except Exception:  # noqa: BLE001  stream đã bắt đầu: báo lỗi chung như lỗi giữa chừng
                logger.exception("FAILED /chat/stream start_turn session=%s", session_id)
                yield "error", {"code": "llm_unavailable", "message": chat_stream.ERROR_MESSAGE}
                return
            events = chat_stream.stream_events(
                agent,
                _payload(request.message, ctx := _tool_ctx(user, session, config), viewing, memory),
                _config(session_id, ctx),
                session_id,
                build_cards,
            )
            save = lambda text: run_in_threadpool(memo.record, bind, user, memo.ASSISTANT, text)  # noqa: E731
            async for event in chat_stream.recorded(events, save):
                yield event

    events = turn()
    return StreamingResponse(
        chat_stream.with_keepalive(chat_stream.encoded(events)),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )


class ResumeRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=64)  # bắt buộc — lấy từ ChatResponse.session_id của /chat
    resume: Literal["approve", "reject"]


@router.post("/chat/resume", response_model=ChatResponse)
async def chat_resume(
    request: ResumeRequest,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> ChatResponse:
    """Resume sau HITL interrupt — phê duyệt hoặc từ chối hành động rủi ro. Chỉ chủ của thread; ngược lại 404.

    Thread không còn câu hỏi chờ (đã trả lời rồi, đã có tin mới thay thế, hoặc chưa từng hỏi) thì 409 `nothing_pending`,
    không chạy gì và không ghi gì vào cuộc trò chuyện: người dùng không bị báo nhầm là đã gửi."""
    _require_own_thread(request.session_id, user)
    bind = session.get_bind()
    async with _thread_lock(request.session_id):
        if await chat_stream.pending_confirmation(agent, request.session_id) is None:
            raise NothingPendingError("Không còn việc nào chờ xác nhận")
        try:
            result = await agent.ainvoke(
                Command(resume=request.resume), config=_config(request.session_id, _tool_ctx(user, session, config))
            )
        except Exception as exc:
            logger.error("FAILED /chat/resume — %s", exc)
            raise HTTPException(status_code=500, detail="Trợ lý chưa xử lý được lựa chọn này") from exc
        response = _to_chat_response(result, request.session_id)
        await run_in_threadpool(memo.record, bind, user, memo.USER, memo.RESUME_TEXT[request.resume])
        await run_in_threadpool(memo.record, bind, user, memo.ASSISTANT, response.response)
    return response


@router.get("/status")
async def agent_status():
    """Kiểm tra trạng thái agent."""
    return {"status": "ready", "agent": "LangGraph Agent v2.0"}
