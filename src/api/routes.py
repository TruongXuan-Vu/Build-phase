import logging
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
from src.services import chat_stream, chat_threads

logger = logging.getLogger("ai20k.api")

router = APIRouter()


def _config(session_id: str, ctx: ToolContext | None = None, *, endpoint: str = "chat") -> dict:
    configurable: dict = {"thread_id": session_id}
    config: dict = {"configurable": configurable, "run_name": f"p069.{endpoint}"}
    if ctx is not None:
        configurable["tool_ctx"] = ctx
        config["tags"] = [f"role:{ctx.user.role}", f"endpoint:{endpoint}"]
        config["metadata"] = {
            "tenant_id": ctx.user.tenant_id,
            "role": ctx.user.role,
            "pack": ctx.pack.pack_id,
            "endpoint": endpoint,
        }
    return config


def _tool_ctx(user: CurrentUser, session: Session, config: ApprovalConfig) -> ToolContext:
    bind = session.get_bind()
    return ToolContext(user=user, cfg=config, pack=get_pack(), session_factory=lambda: Session(bind=bind))


def _viewing(thread_id: str | None, session: Session, user: CurrentUser, config: ApprovalConfig) -> dict | None:
    if not thread_id:
        return None
    try:
        thread = card_svc.get_thread(session, user, thread_id, config).thread
    except NotFound:
        return None
    return {"thread_id": thread.id, "case_id": thread.case_id, "summary": f"{thread.title} ({thread.subtitle})"}


def _payload(message: str, ctx: ToolContext, viewing: dict | None, memory: list[str], recent: list[str]) -> dict:
    """Luôn ghi `viewing`, `memory`, `recent` (kể cả rỗng) để lượt sau của cùng phiên không dùng lại giá trị cũ."""
    return {"query": message, "asker": describe_asker(ctx), "viewing": viewing, "memory": memory, "recent": recent}


def _require_own_thread(session_id: str, user: CurrentUser) -> None:
    if session_id != chat_threads.session_id_for(user.tenant_id, user.id):
        raise NotFound("Không tìm thấy phiên chat")


def _session_for(request: ChatRequest, user: CurrentUser) -> str:
    if request.session_id is None:
        return chat_threads.session_id_for(user.tenant_id, user.id)
    _require_own_thread(request.session_id, user)
    return request.session_id


class NothingPendingError(ApiError):
    status_code = 409
    code = "nothing_pending"


async def pending_confirmation(session_id: str) -> PendingConfirmation | None:
    pending = await chat_stream.pending_confirmation(agent, session_id)
    return PendingConfirmation(**pending) if pending else None


def _to_chat_response(result: dict, session_id: str) -> ChatResponse:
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

    Bỏ trống `session_id` → vào cuộc trò chuyện duy nhất của người gọi. Có `session_id` → phải là thread của chính người gọi, nếu không 404."""
    session_id = _session_for(request, user)
    bind = session.get_bind()
    try:
        viewing = _viewing(request.viewing_thread_id, session, user, config)
        async with chat_threads.turn(agent, session_id):
            memory, recent = await run_in_threadpool(memo.start_turn, bind, user, request.message)
            result = await agent.ainvoke(
                _payload(request.message, ctx := _tool_ctx(user, session, config), viewing, memory, recent),
                config=_config(session_id, ctx, endpoint="chat"),
            )
            response = _to_chat_response(result, session_id)
            await run_in_threadpool(memo.record, bind, user, memo.ASSISTANT, response.response)
        return response
    except Exception as exc:
        logger.exception("FAILED /chat session=%s", session_id)
        raise HTTPException(status_code=500, detail=chat_stream.ERROR_MESSAGE) from exc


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
        for ref in refs:
            if viewing is not None and ref == viewing["thread_id"]:
                continue
            try:
                cards.extend(card_svc.get_thread(session, user, ref, config).cards)
            except NotFound:
                continue
        if draft is not None:
            cards.append(card_svc.leave_draft_card(user, config, draft, session_id))
        return cards

    async def turn() -> AsyncIterator:
        try:
            async with chat_threads.turn(agent, session_id):
                memory, recent = await run_in_threadpool(memo.start_turn, bind, user, request.message)
                events = chat_stream.stream_events(
                    agent,
                    _payload(request.message, ctx := _tool_ctx(user, session, config), viewing, memory, recent),
                    _config(session_id, ctx, endpoint="chat_stream"),
                    session_id,
                    build_cards,
                )
                save = lambda text: run_in_threadpool(memo.record, bind, user, memo.ASSISTANT, text)  # noqa: E731
                async for event in chat_stream.recorded(events, save):
                    yield event
        except Exception:
            logger.exception("FAILED /chat/stream session=%s", session_id)
            yield "error", {"code": "llm_unavailable", "message": chat_stream.ERROR_MESSAGE}

    events = turn()
    return StreamingResponse(
        chat_stream.with_keepalive(chat_stream.encoded(events)),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )


class ResumeRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=64)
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
    async with chat_threads.turn(agent, request.session_id):
        if await chat_stream.pending_confirmation(agent, request.session_id) is None:
            raise NothingPendingError("Không còn việc nào chờ xác nhận")
        try:
            result = await agent.ainvoke(
                Command(resume=request.resume),
                config=_config(request.session_id, _tool_ctx(user, session, config), endpoint="chat_resume"),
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
