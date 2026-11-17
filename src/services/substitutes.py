"""Bố trí người dạy thay (SubstituteProposal) — Quy trình v2.

HIỆN TẠI: người điều phối (tổ trưởng cùng tổ, hiệu trưởng, BGH được ủy quyền) bố trí tay qua
POST /cases/{id}/assignment; mỗi lần tạo một bản ghi `assigned`. Người thay KHÔNG từ chối tùy ý: họ báo hoàn thành
(`done`) hoặc xin miễn kèm lý do (`exemption_requested`); người điều phối xử lý xin miễn bằng giữ phân công
(`assigned`), đổi người hoặc dạy bù (bản ghi cũ thành `released`). Không có thuật toán xếp hạng.

CHỖ NỐI THUẬT TOÁN XẾP HẠNG (S-02..S-04, do thành viên khác làm): module xếp hạng gọi
`create_proposal(session, case, teacher_id=..., reason=..., violations=[...], rank=...)` để ghi gợi ý, rồi
`GET /cases/{id}/substitutes` trả ra. Hiện mỗi ca chỉ có MỘT bản ghi đang hiệu lực (`assigned` hoặc
`exemption_requested`); nếu xếp hạng cần nhiều gợi ý chờ cùng lúc thì phải thêm trạng thái gợi ý riêng và đổi
`active_proposal` cùng CaseFacts.substitute_id, không chỉ thêm dòng ở đây.
"""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.db.models import Case, SubstituteProposal

ASSIGNED, EXEMPTION_REQUESTED, DONE, RELEASED = "assigned", "exemption_requested", "done", "released"
ACTIVE_STATUSES = (ASSIGNED, EXEMPTION_REQUESTED)


def list_proposals(session: Session, case: Case) -> list[SubstituteProposal]:
    return list(
        session.scalars(
            select(SubstituteProposal)
            .where(SubstituteProposal.case_id == case.id, SubstituteProposal.tenant_id == case.tenant_id)
            .order_by(SubstituteProposal.rank, SubstituteProposal.created_at)
        )
    )


def active_proposal(session: Session, case: Case) -> SubstituteProposal | None:
    """Bản ghi đang hiệu lực của ca (người đang được bố trí), mới nhất."""
    return session.scalars(
        select(SubstituteProposal)
        .where(
            SubstituteProposal.case_id == case.id,
            SubstituteProposal.tenant_id == case.tenant_id,
            SubstituteProposal.status.in_(ACTIVE_STATUSES),
        )
        .order_by(SubstituteProposal.rank.desc())
    ).first()


def create_proposal(
    session: Session,
    case: Case,
    *,
    teacher_id: str,
    reason: str | None = None,
    violations: list | None = None,
    rank: int | None = None,
) -> tuple[SubstituteProposal, list[str]]:
    """Bố trí một người: tạo bản ghi `assigned`; bản ghi đang hiệu lực cũ của ca thành `released`.

    Trả (bản ghi mới, id các bản ghi bị thay thế).
    """
    superseded = []
    for old in list_proposals(session, case):
        if old.status in ACTIVE_STATUSES:
            old.status = RELEASED
            superseded.append(old.id)
    if rank is None:
        rank = (
            session.scalar(select(func.max(SubstituteProposal.rank)).where(SubstituteProposal.case_id == case.id)) or 0
        ) + 1
    proposal = SubstituteProposal(
        id=uuid.uuid4().hex,
        tenant_id=case.tenant_id,
        case_id=case.id,
        teacher_id=teacher_id,
        rank=rank,
        reason=reason,
        violations=violations or [],
        status=ASSIGNED,
    )
    session.add(proposal)
    session.flush()
    return proposal, superseded
