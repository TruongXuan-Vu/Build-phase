"""Hình dạng JSON của thẻ (card) và luồng (thread) — hợp đồng ở docs/card-schema.md.

Thẻ KHÔNG lưu trong DB: `src/services/cards.py` dựng lại mỗi lần từ trạng thái ca/tiết + vai trò người xem.
Nút (`actions`) sinh từ dữ liệu đó, không do LLM viết, nên vẫn bấm được khi LLM lỗi.

Mọi chuỗi hiển thị là tiếng Việt. Các trường `code` chỉ để frontend chọn kiểu hiển thị (màu, biểu tượng), KHÔNG hiển
thị cho người dùng; luôn hiển thị `label`.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

CardType = Literal[
    "own_request",  # đơn của chính người xem
    "pending_approval",  # đơn chờ duyệt (và dấu "đã được ... duyệt lúc ...")
    "period_plan",  # phương án trọn ca theo tiết (người điều phối bố trí)
    "replan",  # lập lại phương án khi người thay xin miễn
    "assigned_to_me",  # "Bạn được bố trí" (người thay)
    "makeup_pending",  # tiết chờ dạy bù (người điều phối xác nhận)
    "delegation_draft",  # không còn dùng (đã bỏ ủy quyền duyệt 02/12/2026); giữ để hợp đồng không gãy
    "leave_draft",  # bản nháp đơn do Trợ lý soạn từ lời người dùng, CHƯA lưu (chỉ có trong /chat/stream)
    "handover_notes",  # ghi chú bàn giao bài dạy theo tiết đã lưu (người nghỉ sửa được; người điều phối xem)
    "handover_draft",  # bản nháp ghi chú bàn giao Trợ lý tách từ giáo án, CHƯA lưu (chỉ là kết quả của POST .../handover/draft)
]
Tone = Literal["neutral", "info", "success", "warning", "danger"]
ActionKind = Literal["primary", "secondary", "danger"]
InputKind = Literal["note", "date", "teacher_picker", "period_selection", "choice"]
ThreadGroup = Literal["need_action", "waiting_others", "done"]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Badge(_Model):
    label: str
    tone: Tone


class Fact(_Model):
    label: str
    value: str


class FactsBlock(_Model):
    type: Literal["facts"] = "facts"
    title: str | None = None
    rows: list[Fact]


class StatusRef(_Model):
    code: str  # mã để chọn màu, KHÔNG hiển thị
    label: str  # nhãn tiếng Việt để hiển thị


class PersonRef(_Model):
    id: str
    name: str


class Alternative(_Model):
    """Một ứng viên dự phòng của đề xuất."""

    teacher: PersonRef
    reason: str


class Proposal(_Model):
    """Đề xuất cho một tiết (do hệ thống gợi ý TẤT ĐỊNH, không dùng LLM; chỉ là đề xuất, người điều phối chốt bằng nút)."""

    teacher: PersonRef | None = None  # trống khi đề xuất dạy bù hoặc chưa gợi ý được
    makeup_date: date | None = None
    reason: str  # lý do bằng chữ, tiếng Việt
    fallbacks: list[Alternative] = Field(default_factory=list)  # dự phòng theo cùng tiêu chí
    # Thứ tự gợi ý theo tiêu chí TẠM của pack (chờ trường xác nhận), không phải điểm số; nêu rõ khi tắt xếp hạng
    ranking_note: str | None = None
    # Đề xuất dạy bù khi không ai cùng môn trống tiết: người trống tiết lên TRÔNG lớp (không phải người dạy thay)
    supervisor: PersonRef | None = None
    warnings: list[str] = Field(default_factory=list)  # mã cảnh báo, vd "exam_scheduled_in_affected_slot"


class PeriodRow(_Model):
    period_id: str
    date: date
    period: int | None  # số tiết; trống ở tiết đại diện cả ca
    class_name: str | None
    subject: str | None
    status: StatusRef
    current_teacher: PersonRef | None  # người đang được bố trí (hoặc đã dạy)
    proposal: Proposal | None = None  # đề xuất, nếu có
    makeup_date: date | None = None  # ngày dạy bù đã xếp
    exemption_reason: str | None = None  # chỉ người điều phối và người thay mới thấy; người xin nghỉ không
    tag: StatusRef | None = None  # "Kiểm tra" | "Dạy bù"
    editable: bool = False  # người xem có thể đổi người cho dòng này (client sửa mục tương ứng trong body_template)
    # Chỉ ở thẻ "Bạn được bố trí": lý do tiết này CHƯA báo xong được (vd chưa tới ngày dạy); None = báo được hoặc không áp dụng
    done_disabled_reason: str | None = None


class PeriodRowsBlock(_Model):
    type: Literal["period_rows"] = "period_rows"
    title: str | None = None
    rows: list[PeriodRow]


class CheckItem(_Model):
    title: str
    result: str
    level: Literal["ok", "warn"] = "ok"


class ChecksBlock(_Model):
    type: Literal["checks"] = "checks"
    title: str | None = None
    items: list[CheckItem]


class CitationBlock(_Model):
    type: Literal["citation"] = "citation"
    source: str  # vd "Điều 115, Bộ luật Lao động 2019"
    quote: str
    verified: bool  # đã đối chiếu với văn bản gốc


class ImpactNote(_Model):
    text: str
    tone: Tone = "neutral"


class ImpactNotesBlock(_Model):
    type: Literal["impact_notes"] = "impact_notes"
    title: str | None = None
    items: list[ImpactNote]


class TimelineEvent(_Model):
    text: str
    at: datetime
    actor_id: str | None = None


class TimelineBlock(_Model):
    type: Literal["timeline"] = "timeline"
    title: str | None = None
    events: list[TimelineEvent]


Block = Annotated[
    FactsBlock | PeriodRowsBlock | ChecksBlock | CitationBlock | ImpactNotesBlock | TimelineBlock,
    Field(discriminator="type"),
]


class ActionOption(_Model):
    value: str
    label: str


class ActionInput(_Model):
    name: str  # khóa thay vào body_template, dạng "{{name}}"
    kind: InputKind
    label: str
    required: bool = False
    default: Any = None
    # period_selection: các tiết chọn được (chọn nhiều); choice: các giá trị chọn được (chọn MỘT, vd loại nghỉ)
    options: list[ActionOption] | None = None
    min: date | None = None  # date: ngày sớm nhất chọn được
    # teacher_picker: chỉ hiện người thuộc cơ sở này (pack hard_constraints.same_campus); null = không lọc
    campus_id: str | None = None
    # teacher_picker: chỉ hiện người có một vai trò (chính hoặc phụ) trong danh sách này (approval.substitute_roles)
    substitute_roles: list[str] | None = None


class ActionConfirm(_Model):
    title: str
    consequence: str  # hậu quả bằng chữ, hiện trong hộp xác nhận
    irreversible: bool


class CardAction(_Model):
    id: str
    label: str
    kind: ActionKind
    method: Literal["POST", "PATCH", "DELETE"]
    path: str  # đường dẫn đầy đủ, gồm /api/v1
    headers: dict[str, str] | None = None  # chỉ DELETE ca: If-Match = version
    body_template: dict[str, Any] | None = None
    inputs: list[ActionInput] = Field(default_factory=list)
    confirm: ActionConfirm | None = None
    disabled_reason: str | None = None  # None = bấm được; có chữ = khóa và hiện lý do


class Stamp(_Model):
    """Dấu "ai làm gì lúc nào", kể cả khi người khác đã xử lý trước (vd "Hiệu trưởng ... đã duyệt lúc 08:05")."""

    text: str
    at: datetime | None = None
    actor_id: str | None = None


class Card(_Model):
    id: str
    type: CardType
    thread_id: str
    case_id: str | None = None
    delegation_id: str | None = None
    version: int | None = None  # version của ca lúc dựng thẻ; ủy quyền không có version
    title: str
    subtitle: str | None = None
    badge: Badge
    blocks: list[Block]
    actions: list[CardAction]
    stamp: Stamp | None = None


class ThreadSummary(_Model):
    id: str  # "case:<case_id>" hoặc "delegation:<delegation_id>"
    case_id: str | None = None
    delegation_id: str | None = None
    title: str
    subtitle: str
    group: ThreadGroup
    unread: bool
    updated_at: datetime
    urgent: bool = False  # C-15: đơn nghỉ đột xuất (luồng ủy quyền luôn False)


class ThreadDetail(_Model):
    thread: ThreadSummary
    cards: list[Card]
