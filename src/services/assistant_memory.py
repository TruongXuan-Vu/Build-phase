from __future__ import annotations

import logging
import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from src.agents.guardrails import GuardrailViolation, guardrails
from src.agents.guards import crisis_reply
from src.config import get_settings
from src.core import clock
from src.core.auth import CurrentUser
from src.core.errors import NotFound
from src.core.labels import fmt_date
from src.db.assistant_models import AssistantMemory, AssistantMessage
from src.services.timetable_import import fold

logger = logging.getLogger("ai20k.assistant_memory")

USER, ASSISTANT, SUMMARY = "user", "assistant", "summary"
MAX_MESSAGE_TEXT = 8000
MAX_ITEM_TEXT = 200
SUMMARY_TEXT = "Đã tóm tắt trao đổi trước {day} vào trí nhớ của trợ lý."

Summarizer = Callable[[list[AssistantMessage], list[str]], list[str]]


class MemorySummary(BaseModel):
    """Output của bước tóm tắt bằng LLM: chỉ các điều ngắn, không có gì khác."""

    items: list[str] = Field(default_factory=list, description="Các điều ngắn đáng nhớ về người dùng, bắt đầu bằng 'Bạn'")


@dataclass(frozen=True)
class HistoryPolicy:
    max_messages: int
    keep_recent: int
    max_age_days: int
    max_items: int

    @classmethod
    def from_settings(cls) -> HistoryPolicy:
        s = get_settings()
        return cls(
            s.assistant_history_max_messages,
            s.assistant_history_keep_recent,
            s.assistant_history_max_age_days,
            s.assistant_memory_max_items,
        )


def _aware(value: datetime) -> datetime:
    """SQLite trả datetime không múi giờ: coi là UTC (luôn ghi bằng giờ UTC)."""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _owned(model, user: CurrentUser):
    return select(model).where(model.tenant_id == user.tenant_id, model.user_id == user.id)


def add_message(session: Session, user: CurrentUser, role: str, text: str, *, at: datetime | None = None) -> None:
    text = (text or "").strip()
    if not text:
        return
    session.add(
        AssistantMessage(
            id=str(uuid.uuid4()),
            tenant_id=user.tenant_id,
            user_id=user.id,
            role=role,
            text=text[:MAX_MESSAGE_TEXT],
            created_at=at or clock.now(),
        )
    )
    session.flush()


def history(session: Session, user: CurrentUser, limit: int = 200) -> list[AssistantMessage]:
    rows = session.scalars(
        _owned(AssistantMessage, user).order_by(AssistantMessage.created_at.desc(), AssistantMessage.id.desc()).limit(limit)
    ).all()
    return list(reversed(rows))


def memory_items(session: Session, user: CurrentUser) -> list[AssistantMemory]:
    return list(session.scalars(_owned(AssistantMemory, user).order_by(AssistantMemory.created_at, AssistantMemory.id)))


def memory_texts(session: Session, user: CurrentUser) -> list[str]:
    return [m.text for m in memory_items(session, user)]


def memory_count(session: Session, user: CurrentUser) -> int:
    return session.scalar(
        select(func.count()).select_from(AssistantMemory).where(
            AssistantMemory.tenant_id == user.tenant_id, AssistantMemory.user_id == user.id
        )
    ) or 0


def forget(session: Session, user: CurrentUser, memory_id: str) -> None:
    row = session.scalars(_owned(AssistantMemory, user).where(AssistantMemory.id == memory_id)).first()
    if row is None:
        raise NotFound("Không tìm thấy điều trợ lý nhớ")
    session.delete(row)
    session.flush()


def forget_all(session: Session, user: CurrentUser) -> int:
    result = session.execute(
        delete(AssistantMemory).where(AssistantMemory.tenant_id == user.tenant_id, AssistantMemory.user_id == user.id)
    )
    session.flush()
    return result.rowcount or 0


def _safe_item(text: str) -> str | None:
    text = " ".join((text or "").split()).strip(" -•*")
    if len(text) < 4:
        return None
    if crisis_reply(text) or any(_private(s) or _about_other_person(s) for s in map(str.strip, _SENTENCES.split(text))):
        return None
    text = text[:MAX_ITEM_TEXT].rstrip()
    try:
        guardrails.check_input(text)
    except GuardrailViolation:
        return None
    return text


def remember(session: Session, user: CurrentUser, items: list[str], max_items: int) -> list[AssistantMemory]:
    existing = memory_items(session, user)
    seen = {fold(m.text) for m in existing}
    fresh: list[str] = []
    for raw in items:
        text = _safe_item(raw)
        if text is None or fold(text) in seen:
            continue
        seen.add(fold(text))
        fresh.append(text)
    max_items = max(max_items, 0)
    fresh = fresh[len(fresh) - max_items :] if len(fresh) > max_items else fresh
    now = clock.now()
    added: list[AssistantMemory] = []
    for i, text in enumerate(fresh):
        row = AssistantMemory(
            id=str(uuid.uuid4()),
            tenant_id=user.tenant_id,
            user_id=user.id,
            text=text,
            source="summary",
            created_at=now + timedelta(microseconds=i),
        )
        session.add(row)
        added.append(row)
    overflow = len(existing) + len(added) - max_items
    for old in existing[: max(overflow, 0)]:
        session.delete(old)
    session.flush()
    return added


_PRONOUN = r"(?:tôi|toi|mình|minh)"
_HABIT = re.compile(
    rf"\b{_PRONOUN}\s+((?:thường|thuong|hay|muốn|muon|thích|thich|ưu tiên|uu tien|dạy|day|chủ nhiệm|chu nhiem"
    r"|không muốn|khong muon|không thích|khong thich|luôn|luon)\b.*)",
    re.IGNORECASE,
)
_ONE_OFF = ("xin nghi", "nghi om", "nghi phep", "hom nay", "ngay mai", "tuan sau", "tuan nay", "dang o", "bi om")
_DAY = re.compile(r"(?<!lớp )(?<!lop )(?<!\d)\d{1,2}\s*/\s*\d{1,2}", re.IGNORECASE)
_REMEMBER = re.compile(r"^\s*(?:hãy\s+|hay\s+|ghi\s+|làm ơn\s+)?nhớ\s+(?:giúp\s+(?:tôi|mình)\s+)?(?:là|rằng|giùm)?\s*(.+)$", re.I)
_SENTENCES = re.compile(r"(?<=[.!?;\n])\s+")
_PRIVATE = re.compile(
    r"\b(?:benh|om|kham|mang thai|co thai|thai san|thai ky|sinh con|sinh de|sau sinh|nhap vien|phau thuat|"
    r"uong thuoc|bac si|suc khoe|gia dinh|vo toi|chong toi|vo minh|chong minh|bo me|me toi|bo toi|me chong|bo chong|"
    r"ong ba|dam hieu|con nho|con toi|con minh|con gai|con trai|con be|cac con|chau toi|chau minh|cham con|cham bo|"
    r"cham me|ly hon|tram cam|ung thu|dieu tri|huyet ap|da day|benh vien|nam vien|di vien|xet nghiem|cap cuu|"
    r"tieu duong|be nha|chau nha|dua don|dua be|don be|dua con|don con|"
    r"dam gio|dam cuoi|dam tang|dam ma|ma chay|qua doi|gia yeu|om dau|cam cum|cam lanh)\b"
)
_FAMILY_WORDS = (
    r"vợ|chồng(?! chéo)|(?<!công )bố(?! trí| cục)|mẹ(?! học sinh)|(?:ông|bà)(?:\s+\w+){0,2}?\s+(?:mất|ốm|yếu|nội|ngoại)"
)
_PRIVATE_ACCENTED = re.compile(rf"\b(?:đau|sốt|mệt|viện|cháu|bé|thuốc|cúm|bị cảm|{_FAMILY_WORDS})\b", re.IGNORECASE)
_PRIVATE_ASCII = re.compile(r"\b(?:dau|sot|met|vien|chau|be|thuoc|cum|bi cam|vo sinh|chong(?! cheo)|me(?! hoc sinh))\b")
_OTHER_TITLE = re.compile(r"(?<!\w)(?:cô|thầy|đồng chí|đ/c)\s+\w", re.IGNORECASE)
_NOT_A_NAME = frozenset(
    "thứ hai ba tư năm sáu bảy chủ nhật tháng sáng chiều tối buổi lớp khối tiết tuần học kỳ kì "
    "toán văn ngữ tiếng anh pháp nhật trung lý lí vật hóa hoá sinh sử lịch địa tin công nghệ thể dục âm nhạc mỹ mĩ thuật "
    "khoa tự nhiên xã hội giáo dân quốc phòng hoạt động trải nghiệm hướng nghiệp "
    "hiệu trưởng phó ban giám tổ chuyên môn trợ tôi mình bạn".split()
)
_WORD = re.compile(r"\b[^\W\d_][\w/]*")


def _about_other_person(sentence: str) -> bool:
    if _OTHER_TITLE.search(sentence):
        return True
    words = _WORD.findall(sentence)
    for w in words[1:]:
        if not w[0].isupper() or w.lower() in _NOT_A_NAME:
            continue
        if len(w) >= 2 and w.isupper():
            continue
        return True
    return False


def _private(sentence: str) -> bool:
    folded = fold(sentence)
    if _PRIVATE.search(folded) or _PRIVATE_ACCENTED.search(sentence):
        return True
    return sentence.isascii() and bool(_PRIVATE_ASCII.search(folded))


_FIRST_PERSON = re.compile(r"\b(?:tôi|mình)\b", re.IGNORECASE)
_FIRST_PERSON_ASCII = re.compile(r"^(?:toi|minh)\b|\b(cua|cho|giup|voi|ho) toi\b", re.IGNORECASE)


def _as_you(body: str) -> str:
    if body.isascii():
        body = _FIRST_PERSON_ASCII.sub(lambda m: f"{m.group(1)} bạn" if m.group(1) else "bạn", body)
    else:
        body = _FIRST_PERSON.sub("bạn", body)
    return body[:1].upper() + body[1:]


def rule_summarize(messages: list[AssistantMessage], existing: list[str]) -> list[str]:
    out: list[str] = []
    for m in messages:
        if m.role != USER:
            continue
        for sentence in _SENTENCES.split(m.text):
            s = sentence.strip()
            if not s or s.endswith("?") or _DAY.search(s) or any(w in fold(s) for w in _ONE_OFF):
                continue
            if _private(s) or _about_other_person(s):
                continue
            if r := _REMEMBER.match(s):
                out.append(_as_you(r.group(1).strip()))
            elif h := _HABIT.search(s):
                out.append(_as_you(h.group(0).strip()))
    return [x.rstrip(" .") for x in out]


def llm_summarize(messages: list[AssistantMessage], existing: list[str]) -> list[str]:
    from src.agents.prompts import load_prompt
    from src.services.llm import get_structured_llm

    convo = "\n".join(f"{'Người dùng' if m.role == USER else 'Trợ lý'}: {m.text}" for m in messages if m.role != SUMMARY)
    prompt = (
        load_prompt("memory_summary.md")
        .replace("{{existing}}", "\n".join(f"- {x}" for x in existing) or "(chưa có)")
        .replace("{{conversation}}", convo)
    )
    result = get_structured_llm("classify", MemorySummary).invoke(prompt)
    if isinstance(result, dict):
        result = MemorySummary.model_validate(result)
    return list(result.items)


def default_summarizer() -> Summarizer:
    from src.services.llm import llm_enabled

    if not llm_enabled():
        return rule_summarize

    def _summarize(messages: list[AssistantMessage], existing: list[str]) -> list[str]:
        try:
            return llm_summarize(messages, existing)
        except Exception:
            logger.warning("tóm tắt trí nhớ bằng LLM lỗi, dùng luật")
            return rule_summarize(messages, existing)

    return _summarize


def due_for_summary(rows: list[AssistantMessage], policy: HistoryPolicy, now: datetime) -> list[AssistantMessage]:
    talk = [m for m in rows if m.role != SUMMARY]
    cutoff = now - timedelta(days=policy.max_age_days)
    old = {m.id for m in talk if _aware(m.created_at) < cutoff}
    if len(talk) > policy.max_messages:
        keep = min(policy.keep_recent, len(talk))
        old |= {m.id for m in talk[: len(talk) - keep]}
    return [m for m in talk if m.id in old]


class CompactionRacedError(Exception):
    pass


def _delete_messages(session: Session, user: CurrentUser, ids: set[str]) -> int:
    if not ids:
        return 0
    result = session.execute(
        delete(AssistantMessage)
        .where(AssistantMessage.tenant_id == user.tenant_id, AssistantMessage.user_id == user.id)
        .where(AssistantMessage.id.in_(ids))
        .execution_options(synchronize_session=False)
    )
    return result.rowcount or 0


def compact(
    session: Session,
    user: CurrentUser,
    *,
    policy: HistoryPolicy | None = None,
    summarizer: Summarizer | None = None,
    now: datetime | None = None,
) -> int:
    """Hai tab/hai máy cùng tóm tắt một lúc: bước tóm tắt (có thể là LLM chậm) chạy ngoài khóa, rồi lượt này GIÀNH các tin
    cũ bằng một câu DELETE trước mọi ghi khác. DELETE khóa các dòng đó (Postgres: lượt kia chờ tới khi lượt này commit
    rồi thấy 0 dòng; SQLite: khóa ghi cả file), nên chỉ lượt xóa được đủ tin mới ghi trí nhớ và tin "Đã tóm tắt..."."""
    policy = policy or HistoryPolicy.from_settings()
    now = now or clock.now()
    rows = list(
        session.scalars(_owned(AssistantMessage, user).order_by(AssistantMessage.created_at, AssistantMessage.id))
    )
    old = due_for_summary(rows, policy, now)
    if not old:
        return 0
    items = (summarizer or default_summarizer())(old, memory_texts(session, user))
    old_ids = {m.id for m in old}
    claimed = _delete_messages(session, user, old_ids)
    if claimed == 0:
        logger.info("bỏ tóm tắt trí nhớ: lượt khác đã tóm tắt các tin này user=%s", user.id)
        return 0
    if claimed != len(old_ids):
        raise CompactionRacedError("lượt khác đang tóm tắt cùng các tin này")
    remember(session, user, items, policy.max_items)
    kept = [m for m in rows if m.role != SUMMARY and m.id not in old_ids]
    boundary = _aware(kept[0].created_at) if kept else now
    _delete_messages(session, user, {m.id for m in rows if m.role == SUMMARY})
    day = boundary.astimezone(clock.VN_TZ).date()
    add_message(session, user, SUMMARY, SUMMARY_TEXT.format(day=fmt_date(day)), at=_aware(old[-1].created_at))
    return len(old)


RESUME_TEXT = {"approve": "Đồng ý", "reject": "Không đồng ý"}


RECENT_MESSAGES = 6
RECENT_WITHIN = timedelta(hours=2)
MAX_RECENT_TEXT = 600
_SPEAKER = {USER: "Người hỏi", ASSISTANT: "Trợ lý"}


def recent_texts(session: Session, user: CurrentUser) -> list[str]:
    """Vài tin vừa trao đổi, để hiểu câu nối tiếp. Tin từng bị guardrail chặn thì bỏ, không cho đi vòng ở lượt sau."""
    since = clock.now() - RECENT_WITHIN
    out = []
    for m in history(session, user, RECENT_MESSAGES):
        if m.role not in _SPEAKER or _aware(m.created_at) < since:
            continue
        try:
            guardrails.check_input(m.text)
        except GuardrailViolation:
            continue
        out.append(f"{_SPEAKER[m.role]}: {' '.join(m.text.split())[:MAX_RECENT_TEXT]}")
    return out


def start_turn(bind, user: CurrentUser, message: str) -> tuple[list[str], list[str]]:
    """(điều trợ lý nhớ, các tin gần đây trước tin này)."""
    try:
        policy = HistoryPolicy.from_settings()
        with Session(bind=bind, expire_on_commit=False) as s:
            try:
                compact(s, user, policy=policy)
            except CompactionRacedError:
                s.rollback()
            recent = recent_texts(s, user)
            add_message(s, user, USER, message)
            extracted = rule_summarize([AssistantMessage(role=USER, text=message)], memory_texts(s, user))
            if extracted:
                remember(s, user, extracted, policy.max_items)
            items = memory_texts(s, user)
            s.commit()
            return items, recent
    except Exception:
        logger.exception("FAILED lưu tin nhắn trợ lý (đầu lượt) user=%s", user.id)
        return [], []


def record(bind, user: CurrentUser, role: str, text: str) -> None:
    try:
        with Session(bind=bind) as s:
            add_message(s, user, role, text)
            s.commit()
    except Exception:
        logger.exception("FAILED lưu tin nhắn trợ lý user=%s", user.id)
