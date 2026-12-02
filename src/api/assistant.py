"""API của Trợ lý cho giao diện v2 (docs/ui-v2.md, "Bổ sung so với bản cũ").

- GET  /assistant/conversation       cuộc trò chuyện DUY NHẤT của người gọi: `session_id` (gửi kèm /chat, /chat/stream,
                                     /chat/resume), các tin gần nhất (kể cả tin "Đã tóm tắt..."), số điều đang nhớ.
- GET  /assistant/memory             các điều trợ lý nhớ về người gọi (nút "Nhớ · N").
- DELETE /assistant/memory/{id}      quên một điều (của người khác hay không có: 404 như nhau).
- DELETE /assistant/memory           quên hết.
- POST /cases/{id}/handover/draft-file?filename=giao-an.docx
                                     thân request là NỘI DUNG file (.docx, .pdf, .txt; tối đa 5 MB). Trợ lý tách bản nháp ghi
                                     chú theo tiết như POST /cases/{id}/handover/draft (thẻ `handover_draft`), KHÔNG ghi gì;
                                     người nghỉ xem lại rồi lưu bằng POST /cases/{id}/handover. Gửi thô (không multipart)
                                     để không thêm thư viện; frontend: `fetch(url, {method: "POST", body: file})`.
"""

from __future__ import annotations

import dataclasses
import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from src.api import routes  # agent và checkpoint của Trợ lý (câu hỏi xác nhận còn chờ)
from src.api.cases import REQUESTER
from src.core.approval_config import ApprovalConfig, get_approval_config
from src.core.auth import CurrentUser, get_current_user
from src.core.errors import ValidationFailed
from src.db import assistant_models  # noqa: F401  (đăng ký bảng vào metadata)
from src.db.base import get_session
from src.models.cards import Card
from src.models.schemas import PendingConfirmation
from src.services import assistant_memory as memo
from src.services import cards as card_svc
from src.services import document_text
from src.services import handover as handover_svc
from src.services.chat_threads import chat_threads

logger = logging.getLogger("ai20k.assistant")
router = APIRouter(tags=["assistant"])


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


class MessageOut(BaseModel):
    id: str
    role: str  # user | assistant | summary
    text: str
    created_at: datetime


class MemoryOut(BaseModel):
    id: str
    text: str
    created_at: datetime


class ConversationOut(BaseModel):
    session_id: str
    messages: list[MessageOut]
    memory_count: int
    # Câu hỏi xác nhận còn chờ (vd gửi đơn): mở lại khung trợ lý vẫn hiện được nút Đồng ý / Không. Hết khi người dùng trả
    # lời qua resume_path hoặc nhắn tin mới.
    pending: PendingConfirmation | None = None


class ForgetAllOut(BaseModel):
    deleted: int


@router.get("/assistant/conversation", response_model=ConversationOut)
async def conversation(
    limit: int = Query(default=100, ge=1, le=500),
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> ConversationOut:
    """Mở lại khung trợ lý: cùng một cuộc trò chuyện, không có "phiên mới"."""
    session_id = chat_threads.for_user(user.tenant_id, user.id)

    def load() -> tuple[list[MessageOut], int]:
        rows = memo.history(session, user, limit)
        msgs = [MessageOut(id=m.id, role=m.role, text=m.text, created_at=_utc(m.created_at)) for m in rows]
        return msgs, memo.memory_count(session, user)

    messages, count = await run_in_threadpool(load)
    try:
        pending = await routes.pending_confirmation(session_id)
    except Exception:  # noqa: BLE001  checkpointer lỗi: lịch sử và trí nhớ vẫn tải được, chỉ không hiện nút xác nhận
        logger.exception("FAILED đọc câu hỏi xác nhận còn chờ user=%s", user.id)
        pending = None
    return ConversationOut(session_id=session_id, messages=messages, memory_count=count, pending=pending)


@router.get("/assistant/memory", response_model=list[MemoryOut])
def list_memory(
    user: CurrentUser = Depends(get_current_user), session: Session = Depends(get_session)
) -> list[MemoryOut]:
    return [MemoryOut(id=m.id, text=m.text, created_at=_utc(m.created_at)) for m in memo.memory_items(session, user)]


@router.delete("/assistant/memory/{memory_id}", status_code=204)
def forget_one(
    memory_id: str, user: CurrentUser = Depends(get_current_user), session: Session = Depends(get_session)
) -> None:
    memo.forget(session, user, memory_id)
    session.commit()


@router.delete("/assistant/memory", response_model=ForgetAllOut)
def forget_all(user: CurrentUser = Depends(get_current_user), session: Session = Depends(get_session)) -> ForgetAllOut:
    deleted = memo.forget_all(session, user)
    session.commit()
    return ForgetAllOut(deleted=deleted)


def _draft_from_file(
    session: Session, user: CurrentUser, case_id: str, filename: str, data: bytes, cfg: ApprovalConfig
) -> Card:
    handover_svc._require_author(session, user, case_id, cfg)  # kiểm lại (đơn có thể đổi trạng thái lúc đang tải file)
    text = document_text.extract_text(filename, data)
    truncated = len(text) > handover_svc.MAX_TEXT
    draft = handover_svc.draft_from_text(session, user, case_id, text[: handover_svc.MAX_TEXT], cfg)
    if truncated:
        note = f"Giáo án dài quá {handover_svc.MAX_TEXT} ký tự nên trợ lý chỉ đọc phần đầu; hãy kiểm tra các tiết sau"
        draft = dataclasses.replace(draft, warning=f"{draft.warning}. {note}" if draft.warning else note)
    return card_svc.handover_draft_card(draft, user, cfg)


@router.post("/cases/{case_id}/handover/draft-file", response_model=Card)
async def draft_handover_from_file(
    case_id: str,
    request: Request,
    filename: str = Query(min_length=1, max_length=255),
    user: CurrentUser = Depends(REQUESTER),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> Card:
    """Trợ lý soạn bản nháp ghi chú bàn giao từ FILE giáo án tải lên. Chỉ người xin nghỉ, đơn đã duyệt; không ghi gì."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > document_text.MAX_UPLOAD_BYTES:
        raise ValidationFailed("File lớn quá 5 MB", fields=["file"])
    # Quyền trước, đọc file sau: người không có quyền không bắt server nhận (tới 5 MB) rồi mới bị từ chối
    await run_in_threadpool(handover_svc._require_author, session, user, case_id, config)
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > document_text.MAX_UPLOAD_BYTES:
            raise ValidationFailed("File lớn quá 5 MB", fields=["file"])
    return await run_in_threadpool(_draft_from_file, session, user, case_id, filename, bytes(data), config)
