"""Bố trí người dạy thay (SubstituteProposal) — Quy trình v2.

BỐ TRÍ THEO TỪNG TIẾT: mỗi bản ghi gắn với một tiết của ca (`case_period_id`), `rank` đếm trong từng tiết, và mỗi
tiết chỉ có MỘT bản ghi đang hiệu lực. Trạng thái và quyền của từng tiết nằm ở src/core/period_fsm.py.

HIỆN TẠI: người điều phối (tổ trưởng cùng tổ, hoặc Ban Giám hiệu dự phòng) bố trí tay qua
POST /cases/{id}/assignment; mỗi lần tạo một bản ghi `assigned` (có hiệu lực ngay). Tiết ngày khác: người được phân công
xác nhận, hoặc từ chối kèm lý do trước `respond_by` (bản ghi thành `declined`, src/services/cover.py); sau hạn đó họ báo
hoàn thành (`done`) hoặc xin miễn kèm lý do (`exemption_requested`, hoặc `released` khi xin miễn kiểu mới); người điều
phối xử lý xin miễn bằng giữ phân công (`assigned`), đổi người hoặc dạy bù (bản ghi cũ thành `released`). Không có thuật
toán xếp hạng.

`create_proposal` CHỈ được gọi bên trong `_period_action` (src/services/cases.py): hàm đó mới kiểm quyền, khóa `version`
của ca, trạng thái tiết, trùng lịch và ghi audit; gọi thẳng sẽ bỏ qua các lớp này. Mỗi tiết tối đa MỘT bản ghi hiệu lực
(`assigned` hoặc `exemption_requested`), được DB bảo đảm bằng chỉ mục duy nhất một phần
`uq_substitute_proposals_one_active_per_period` (migration 0007).

CHỖ NỐI THUẬT TOÁN XẾP HẠNG (S-02..S-04, do thành viên khác làm, chưa có): module xếp hạng chỉ nên TRẢ gợi ý (danh sách
giáo viên đủ điều kiện, có xếp hạng, `reason`, `violations`) cho người điều phối xem; người điều phối vẫn chọn và bố trí
qua `POST /cases/{id}/assignment`. Nếu cần lưu nhiều gợi ý chờ cùng lúc thì phải thêm trạng thái gợi ý riêng và đổi chỉ
mục duy nhất ở trên, không ghi chung vào bảng này như bản ghi bố trí.
"""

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
# Phương án tổ trưởng chuẩn bị TRƯỚC khi Ban Giám hiệu duyệt: chưa hiệu lực, người được chọn chưa được báo và không thấy
# ca. Lúc duyệt, bản ghi của tiết không bị giữ lại thành `assigned`; tiết bị giữ thì bản ghi vẫn `planned` cho tổ trưởng
# chốt (bố trí hoặc dạy bù làm bản ghi thành `released`).
PLANNED = "planned"
DECLINED = "declined"  # người được phân công tiết ngày khác từ chối kèm lý do (src/services/cover.py)
ACTIVE_STATUSES = (ASSIGNED, EXEMPTION_REQUESTED)
VISIBLE_STATUSES = (ASSIGNED, EXEMPTION_REQUESTED, DONE)  # người thay còn xem được ca; released thì không
RANK_CONSTRAINT = "uq_substitute_proposals_period_rank"
ACTIVE_INDEX = "uq_substitute_proposals_one_active_per_period"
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


def release_active(session: Session, case: Case) -> list[str]:
    """Giải phóng mọi người thay đang được bố trí của ca (ca bị hủy sau khi đã duyệt); trả id người được giải phóng."""
    released: list[str] = []
    for prop in list_proposals(session, case):
        if prop.status in ACTIVE_STATUSES:
            prop.status = RELEASED
            released.append(prop.teacher_id)
    session.flush()
    return released


def planned_proposals(session: Session, case: Case) -> dict[str, SubstituteProposal]:
    """{period_id: phương án chuẩn bị trước duyệt (`planned`) mới nhất của tiết}."""
    out: dict[str, SubstituteProposal] = {}
    for prop in list_proposals(session, case):
        if prop.case_period_id and prop.status == PLANNED:
            if prop.case_period_id not in out or prop.rank > out[prop.case_period_id].rank:
                out[prop.case_period_id] = prop
    return out


def release_planned(session: Session, period: CasePeriod) -> list[str]:
    """Bỏ phương án chuẩn bị trước duyệt của tiết (tổ trưởng chốt cách khác); trả id bản ghi bị bỏ."""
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
    """Bố trí một người dạy một tiết: tạo bản ghi `assigned`; bản ghi đang hiệu lực cũ của tiết (và phương án chuẩn bị
    trước duyệt) thành `released`. `status=PLANNED`: ghi phương án chuẩn bị trước duyệt, chỉ thay phương án cũ của tiết.

    `rank` tự tính là max + 1 trong tiết. Hai người ghi đồng thời có thể cùng tính ra một rank; ràng buộc duy nhất
    (case_period_id, rank) chặn bản ghi thứ hai, và bản ghi được chèn trong SAVEPOINT nên bị trùng chỉ hoàn tác riêng lần
    chèn đó (không mất các thay đổi khác trong giao dịch). Rank tự tính thì thử lại với rank mới (tối đa
    MAX_RANK_ATTEMPTS lần rồi báo VersionConflict, 409); rank do người gọi chỉ định mà đã dùng thì báo ValidationFailed.

    CHỈ gọi từ `_period_action` (xem docstring module): không kiểm quyền, `version` hay trạng thái tiết. Hai bản ghi hiệu
    lực cho một tiết bị chỉ mục duy nhất một phần chặn và báo VersionConflict (409).

    MỘT luật phân công cho mọi đường (POST /cases/{id}/assignment, đổi người khi xử lý xin miễn): phân công có hiệu lực
    ngay. Tiết còn hơn `COVER_DECLINE_HOURS` mới tới giờ vào thì ghi `respond_by` (hạn người được phân công xác nhận
    hoặc từ chối kèm lý do, src/services/cover.py); không thì để trống (tiết gấp: chỉ báo, không chờ trả lời).

    Trả (bản ghi mới, id các bản ghi bị thay thế; phương án chuẩn bị trước duyệt bị bỏ không tính).
    Phương án `planned` (trước duyệt) không có hạn trả lời; hạn được tính lúc duyệt biến nó thành `assigned`.
    """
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
    """Chèn trong SAVEPOINT. Trả False nếu trùng (case_period_id, rank); trùng bản ghi hiệu lực của tiết thì 409; lỗi toàn
    vẹn khác (khóa ngoại...) ném lại."""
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
