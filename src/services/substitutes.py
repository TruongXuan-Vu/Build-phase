"""Bố trí người dạy thay (SubstituteProposal) — Quy trình v2.

BỐ TRÍ THEO TỪNG TIẾT: mỗi bản ghi gắn với một tiết của ca (`case_period_id`), `rank` đếm trong từng tiết, và mỗi
tiết chỉ có MỘT bản ghi đang hiệu lực. Trạng thái và quyền của từng tiết nằm ở src/core/period_fsm.py.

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
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.core.errors import ValidationFailed, VersionConflict
from src.db.models import Case, CasePeriod, SubstituteProposal

ASSIGNED, EXEMPTION_REQUESTED, DONE, RELEASED = "assigned", "exemption_requested", "done", "released"
ACTIVE_STATUSES = (ASSIGNED, EXEMPTION_REQUESTED)
RANK_CONSTRAINT = "uq_substitute_proposals_period_rank"
MAX_RANK_ATTEMPTS = 3  # số lần thử lại khi hai người ghi đồng thời cùng tính ra một rank


def list_proposals(session: Session, case: Case) -> list[SubstituteProposal]:
    """Các bản ghi bố trí của ca theo thứ tự tiết (ngày, số tiết), rồi rank trong tiết. Dữ liệu cũ chưa gắn tiết xếp trước."""
    return list(
        session.scalars(
            select(SubstituteProposal)
            .outerjoin(CasePeriod, CasePeriod.id == SubstituteProposal.case_period_id)
            .where(SubstituteProposal.case_id == case.id, SubstituteProposal.tenant_id == case.tenant_id)
            .order_by(
                CasePeriod.date.nulls_first(),
                func.coalesce(CasePeriod.period, 1_000_000),
                CasePeriod.id,
                SubstituteProposal.rank,
                SubstituteProposal.created_at,
                SubstituteProposal.id,
            )
        )
    )


def active_proposal(session: Session, period: CasePeriod) -> SubstituteProposal | None:
    """Bản ghi đang hiệu lực của tiết (người đang được bố trí dạy tiết này), mới nhất."""
    return session.scalars(
        select(SubstituteProposal)
        .where(
            SubstituteProposal.case_period_id == period.id,
            SubstituteProposal.tenant_id == period.tenant_id,
            SubstituteProposal.status.in_(ACTIVE_STATUSES),
        )
        .order_by(SubstituteProposal.rank.desc())
    ).first()


def create_proposal(
    session: Session,
    case: Case,
    period: CasePeriod,
    *,
    teacher_id: str,
    reason: str | None = None,
    violations: list | None = None,
    rank: int | None = None,
) -> tuple[SubstituteProposal, list[str]]:
    """Bố trí một người dạy một tiết: tạo bản ghi `assigned`; bản ghi đang hiệu lực cũ của tiết thành `released`.

    `rank` tự tính là max + 1 trong tiết. Hai người ghi đồng thời có thể cùng tính ra một rank; ràng buộc duy nhất
    (case_period_id, rank) chặn bản ghi thứ hai, và bản ghi được chèn trong SAVEPOINT nên bị trùng chỉ hoàn tác riêng lần
    chèn đó (không mất các thay đổi khác trong giao dịch). Rank tự tính thì thử lại với rank mới (tối đa
    MAX_RANK_ATTEMPTS lần rồi báo VersionConflict, 409); rank do người gọi chỉ định mà đã dùng thì báo ValidationFailed.

    Trả (bản ghi mới, id các bản ghi bị thay thế).
    """
    superseded = []
    for old in list_proposals(session, case):
        if old.case_period_id == period.id and old.status in ACTIVE_STATUSES:
            old.status = RELEASED
            superseded.append(old.id)
    for _ in range(MAX_RANK_ATTEMPTS):
        use_rank = rank if rank is not None else _next_rank(session, period)
        proposal = SubstituteProposal(
            id=uuid.uuid4().hex,
            tenant_id=case.tenant_id,
            case_id=case.id,
            case_period_id=period.id,
            teacher_id=teacher_id,
            rank=use_rank,
            reason=reason,
            violations=violations or [],
            status=ASSIGNED,
        )
        if _insert(session, proposal):
            return proposal, superseded
        if rank is not None:
            raise ValidationFailed(f"rank {rank} đã được dùng trong tiết này", fields=["rank"])
    raise VersionConflict("Ca vừa được người khác thay đổi; tải lại rồi thử lại")


def _next_rank(session: Session, period: CasePeriod) -> int:
    return (
        session.scalar(select(func.max(SubstituteProposal.rank)).where(SubstituteProposal.case_period_id == period.id))
        or 0
    ) + 1


def _insert(session: Session, proposal: SubstituteProposal) -> bool:
    """Chèn trong SAVEPOINT. Trả False nếu trùng (case_period_id, rank); lỗi toàn vẹn khác (khóa ngoại...) ném lại."""
    try:
        with session.begin_nested():
            session.add(proposal)
            session.flush()
    except IntegrityError as exc:
        text = str(exc.orig)
        if RANK_CONSTRAINT in text or "substitute_proposals.rank" in text:  # Postgres | SQLite
            return False
        raise
    return True
