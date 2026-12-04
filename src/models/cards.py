from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

CardType = Literal[
    "own_request",
    "pending_approval",
    "period_plan",
    "replan",
    "assigned_to_me",
    "makeup_pending",
    "delegation_draft",
    "leave_draft",
    "handover_notes",
    "handover_draft",
]
Tone = Literal["neutral", "info", "success", "warning", "danger"]
ActionKind = Literal["primary", "secondary", "danger"]
ActionMethod = Literal["POST", "PATCH", "DELETE"]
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
    code: str
    label: str


class PersonRef(_Model):
    id: str
    name: str


class Alternative(_Model):
    """Một ứng viên dự phòng của đề xuất."""

    teacher: PersonRef
    reason: str


class Proposal(_Model):
    """Đề xuất cho một tiết (do hệ thống gợi ý TẤT ĐỊNH, không dùng LLM; chỉ là đề xuất, người điều phối chốt bằng nút)."""

    teacher: PersonRef | None = None
    makeup_date: date | None = None
    reason: str
    fallbacks: list[Alternative] = Field(default_factory=list)
    ranking_note: str | None = None
    supervisor: PersonRef | None = None
    warnings: list[str] = Field(default_factory=list)


class PeriodRow(_Model):
    period_id: str
    date: date
    period: int | None
    class_name: str | None
    subject: str | None
    status: StatusRef
    current_teacher: PersonRef | None
    proposal: Proposal | None = None
    makeup_date: date | None = None
    exemption_reason: str | None = None
    tag: StatusRef | None = None
    editable: bool = False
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
    source: str
    quote: str
    verified: bool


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
    name: str
    kind: InputKind
    label: str
    required: bool = False
    default: Any = None
    options: list[ActionOption] | None = None
    min: date | None = None
    campus_id: str | None = None
    substitute_roles: list[str] | None = None


class ActionConfirm(_Model):
    title: str
    consequence: str
    irreversible: bool


class CardAction(_Model):
    id: str
    label: str
    kind: ActionKind
    method: ActionMethod
    path: str
    headers: dict[str, str] | None = None
    body_template: dict[str, Any] | None = None
    inputs: list[ActionInput] = Field(default_factory=list)
    confirm: ActionConfirm | None = None
    disabled_reason: str | None = None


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
    version: int | None = None
    title: str
    subtitle: str | None = None
    badge: Badge
    blocks: list[Block]
    actions: list[CardAction]
    stamp: Stamp | None = None


class ThreadSummary(_Model):
    id: str
    case_id: str | None = None
    delegation_id: str | None = None
    title: str
    subtitle: str
    badge: Badge
    group: ThreadGroup
    unread: bool
    updated_at: datetime
    urgent: bool = False


class ThreadDetail(_Model):
    thread: ThreadSummary
    cards: list[Card]
