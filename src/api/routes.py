"""API routes v2 — truyền thread_id cho checkpointer để HITL resume hoạt động.

Vì sao đổi: graph v2 compile với MemorySaver — invoke bắt buộc có
`config={"configurable": {"thread_id": ...}}`. Client giữ session_id,
gửi lại kèm Command(resume=...) khi user duyệt/từ chối hành động rủi ro.

/chat và /chat/resume cần Bearer token. `session_id` do SERVER sinh khi /chat không nhận session_id, và được gắn với
(tenant_id, user_id) của người gọi (src/services/chat_threads.py). Client chỉ dùng lại được thread của chính mình; thread
của người khác hoặc không tồn tại đều trả 404 như nhau, client cũng không tự đặt được session_id mới.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException
from langgraph.types import Command
from pydantic import BaseModel, Field

from src.agents.graph import agent
from src.core.auth import CurrentUser, get_current_user
from src.core.errors import NotFound
from src.models.schemas import ChatRequest, ChatResponse
from src.services.chat_threads import chat_threads

logger = logging.getLogger("ai20k.api")

router = APIRouter()


def _config(session_id: str) -> dict:
    return {"configurable": {"thread_id": session_id}}


def _require_own_thread(session_id: str, user: CurrentUser) -> None:
    # Sai chủ và không tồn tại cho cùng một lỗi, để không lộ thread của người khác có tồn tại hay không
    if not chat_threads.owns(session_id, user.tenant_id, user.id):
        raise NotFound("Không tìm thấy phiên chat")


def _to_chat_response(result: dict, session_id: str) -> ChatResponse:
    # Cả /chat lẫn /chat/resume đều có thể dừng ở interrupt (vd agent muốn gửi email thứ 2)
    if "__interrupt__" in result:
        interrupts = result["__interrupt__"]
        payload = getattr(interrupts[0], "value", interrupts[0])
        return ChatResponse(
            response=f"[CẦN PHÊ DUYỆT] {payload}. POST /chat/resume với resume='approve' hoặc 'reject'.",
            analysis="HITL interrupt",
            session_id=session_id,
        )
    trace = result.get("tool_trace", [])
    analysis = "; ".join(f"{t['tool']}({t['args']}) -> {str(t['output'])[:60]}" for t in trace)
    return ChatResponse(response=result.get("response", ""), analysis=analysis, session_id=session_id)


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, user: CurrentUser = Depends(get_current_user)) -> ChatResponse:
    """Chat với AI agent. Nếu agent đang chờ human review, response chứa hướng dẫn resume.

    Bỏ trống `session_id` → server mở thread mới. Có `session_id` → phải là thread của chính người gọi, nếu không 404."""
    if request.session_id is None:
        session_id = chat_threads.create(user.tenant_id, user.id)
    else:
        _require_own_thread(request.session_id, user)
        session_id = request.session_id
    try:
        result = await agent.ainvoke({"query": request.message}, config=_config(session_id))
        return _to_chat_response(result, session_id)
    except Exception as exc:
        logger.error("FAILED /chat — %s", exc)
        raise HTTPException(status_code=500, detail=str(exc)) from exc


class ResumeRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=64)  # bắt buộc — lấy từ ChatResponse.session_id của /chat
    resume: str  # "approve" | "reject"


@router.post("/chat/resume", response_model=ChatResponse)
async def chat_resume(request: ResumeRequest, user: CurrentUser = Depends(get_current_user)) -> ChatResponse:
    """Resume sau HITL interrupt — phê duyệt hoặc từ chối hành động rủi ro. Chỉ chủ của thread; ngược lại 404."""
    _require_own_thread(request.session_id, user)
    try:
        result = await agent.ainvoke(Command(resume=request.resume), config=_config(request.session_id))
        return _to_chat_response(result, request.session_id)
    except Exception as exc:
        logger.error("FAILED /chat/resume — %s", exc)
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/status")
async def agent_status():
    """Kiểm tra trạng thái agent."""
    return {"status": "ready", "agent": "LangGraph Agent v2.0"}
