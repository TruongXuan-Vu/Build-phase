from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.core import bell, clock
from src.core.errors import ValidationFailed, VersionConflict
from src.db.models import Case, CasePeriod, SubstituteProposal

ASSIGNED, EXEMPTION_REQUESTED, DONE, RELEASED = "assigned", "exemption_requested", "done", "released"
PLANNED = "planned"
DECLINED = "declined"
ACTIVE_STATUSES = (ASSIGNED, EXEMPTION_REQUESTED)
VISIBLE_STATUSES = (ASSIGNED, EXEMPTION_REQUESTED, DONE)
RANK_CONSTRAINT = "uq_substitute_proposals_period_rank"
ACTIVE_INDEX = "uq_substitute_proposals_one_active_per_period"
MAX_RANK_ATTEMPTS = 3


def list_proposals(session: Session, case: Case) -> list[SubstituteProposal]:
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


def release_active(session: Session, case: Case) -> list[str]:
    released: list[str] = []
    for prop in list_proposals(session, case):
        if prop.status in ACTIVE_STATUSES:
            prop.status = RELEASED
            released.append(prop.teacher_id)
    session.flush()
    return released


def planned_proposals(session: Session, case: Case) -> dict[str, SubstituteProposal]:
    out: dict[str, SubstituteProposal] = {}
    for prop in list_proposals(session, case):
        if prop.case_period_id and prop.status == PLANNED:
            if prop.case_period_id not in out or prop.rank > out[prop.case_period_id].rank:
                out[prop.case_period_id] = prop
    return out


def release_planned(session: Session, period: CasePeriod) -> list[str]:
    dropped = []
    for prop in session.scalars(
        select(SubstituteProposal).where(
            SubstituteProposal.case_period_id == period.id,
            SubstituteProposal.tenant_id == period.tenant_id,
            SubstituteProposal.status == PLANNED,
        )
    ):
        prop.status = RELEASED
        dropped.append(prop.id)
    session.flush()
    return dropped


def active_proposal(session: Session, period: CasePeriod) -> SubstituteProposal | None:
    return session.scalars(
        select(SubstituteProposal)
        .where(
            SubstituteProposal.case_period_id == period.id,
            SubstituteProposal.tenant_id == period.tenant_id,
            SubstituteProposal.status.in_(ACTIVE_STATUSES),
        )
        .order_by(SubstituteProposal.rank.desc())
    ).first()


def respond_deadline(period: CasePeriod) -> datetime | None:
    """Hạn người được phân công xác nhận hoặc từ chối (UTC: SQLite bỏ múi giờ); None = tiết gấp, chỉ báo."""
    deadline = bell.reply_deadline(period.date, period.period, clock.now())
    return deadline.astimezone(UTC) if deadline else None


def create_proposal(
    session: Session,
    case: Case,
    period: CasePeriod,
    *,
    teacher_id: str,
    reason: str | None = None,
    violations: list | None = None,
    rank: int | None = None,
    status: str = ASSIGNED,
) -> tuple[SubstituteProposal, list[str]]:
    respond_by = respond_deadline(period)
    superseded = []
    replaces = (PLANNED,) if status == PLANNED else (*ACTIVE_STATUSES, PLANNED)
    for old in list_proposals(session, case):
        if old.case_period_id == period.id and old.status in replaces:
            if old.status != PLANNED:
                superseded.append(old.id)
            old.status = RELEASED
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
            status=status,
            respond_by=respond_by if status == ASSIGNED else None,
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
    try:
        with session.begin_nested():
            session.add(proposal)
            session.flush()
    except IntegrityError as exc:
        text = str(exc.orig)
        if RANK_CONSTRAINT in text or "substitute_proposals.rank" in text:  # Postgres | SQLite
            return False
        if ACTIVE_INDEX in text or "substitute_proposals.case_period_id" in text:
            raise VersionConflict("Tiết vừa được người khác bố trí; tải lại rồi thử lại") from None
        raise
    return True
