"""Luồng (thread) của sidebar và thẻ (card): GET /api/v1/threads, GET /api/v1/threads/{id} (docs/card-schema.md).

Chỉ đọc. Mỗi thao tác ghi đi qua nút trên thẻ gọi REST có `version` (src/api/cases.py, src/api/delegations.py); agent
KHÔNG có tool ghi. Phạm vi xem giống `GET /cases/{id}`: tenant + vai trò, ca ngoài phạm vi là 404. Người xin nghỉ không
thấy lý do xin miễn của người thay (thẻ của họ không có dòng đó).
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from src.core.approval_config import ApprovalConfig, get_approval_config
from src.core.auth import CurrentUser, get_current_user
from src.db.base import get_session
from src.models.cards import ThreadDetail, ThreadSummary
from src.services import cards as card_svc

router = APIRouter(prefix="/threads", tags=["threads"])


@router.get("", response_model=list[ThreadSummary])
def list_threads(
    group: Literal["need_action", "waiting_others", "done"] | None = None,
    limit: int = Query(default=card_svc.MAX_THREADS, ge=1, le=card_svc.MAX_THREADS),
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> list[ThreadSummary]:
    """Luồng ở sidebar của người gọi, xếp theo nhóm (cần làm, chờ người khác, đã xong) rồi theo lần thay đổi gần nhất."""
    return card_svc.list_threads(session, user, config, group=group, limit=limit)


@router.get("/{thread_id}", response_model=ThreadDetail)
def get_thread(
    thread_id: str,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> ThreadDetail:
    """Một luồng cùng các thẻ của nó (`case:<id>` hoặc `delegation:<id>`); không xem được thì 404."""
    return card_svc.get_thread(session, user, thread_id, config)
