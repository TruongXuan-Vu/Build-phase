from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field

from src.services.timetable_import import fold

_WRITE_VERBS = r"(gửi|gui|duyệt|duyet|tạo|tao|hủy|huy|bố trí|bo tri|phân công|phan cong|lưu|luu|xác nhận|xac nhan|nộp|nop|cập nhật|cap nhat|xóa|xoa|thu hồi|thu hoi|ủy quyền|uy quyen|thông báo|thong bao|báo|bao)"
_CLAIM = re.compile(
    rf"\b(tôi|toi|mình|minh|trợ lý|tro ly|em)\s+(?:cũng\s+|cung\s+)?(đã|da|vừa|vua|đã giúp bạn|da giup ban)\s+"
    rf"(giúp bạn\s+)?{_WRITE_VERBS}",
    re.IGNORECASE,
)
ALLOWED_CLAIMS: dict[str, frozenset[str]] = {
    "submit_my_leave": frozenset({fold("gửi"), fold("nộp"), fold("báo"), fold("thông báo")}),
}
_RECIPIENTS = (fold("tổ trưởng"), fold("hiệu trưởng"), fold("ban giám hiệu"), fold("người duyệt"))
ALLOWED_OBJECTS: dict[str, tuple[str, ...]] = {
    fold("gửi"): (fold("đơn"),), fold("nộp"): (fold("đơn"),), fold("báo"): _RECIPIENTS, fold("thông báo"): _RECIPIENTS,
}  # fmt: skip
_MORE_ACTS = re.compile(
    r"\b(?:da|vua|dong thoi|cung|va|roi|(?<!cho )(?<!khi )duoc)\s+(?:giup ban\s+|duoc\s+)?"
    r"(?P<verb>gui|duyet|tao|huy|bo tri|phan cong|luu|xac nhan|nop|cap nhat|xoa|thu hoi|uy quyen|thong bao|bao)\b"
    r"(?=(?P<object>(?:\s+\w+){0,4}))"
)
_CITE = re.compile(r"\[([A-Z][A-Z0-9_.-]{1,40})\]")
_POLICY_HINT = ("quy dinh", "quy che", "ngay moi nam", "giay kham", "giay to", "duoc phep")
_POLICY_HINT_ACCENTED = ("tối đa",)
_SENTENCE = re.compile(r"(?<=[.!?\n])\s+")
_CAPABILITY = re.compile(r"\b(?:tra cuu|tra|hoi ve|hoi|xem|doi chieu voi|doi chieu)(?: cac)? (?:quy che|quy dinh)\b")

WRITE_NOTE = "Trợ lý không tự lưu hay gửi gì; thao tác thật được thực hiện khi bạn bấm nút trên thẻ."
UNVERIFIED_NOTE = "(Chưa đối chiếu với quy chế đã nạp; hãy hỏi lại để trợ lý tra quy chế.)"


@dataclass
class Verdict:
    answer: str
    issues: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.issues


def _passive_object(text: str, m: re.Match) -> list[str]:
    if "duoc" not in m.group(0).split():
        return []
    return re.findall(r"\w+", text[: m.start()])[-3:]


def _false_claim(sentence: str, allowed: frozenset[str]) -> bool:
    claims = list(_CLAIM.finditer(sentence))
    if not claims:
        return False
    if any(fold(m.group(4)) not in allowed for m in claims):
        return True
    text = fold(sentence[claims[0].start() :])
    for m in _MORE_ACTS.finditer(text):
        verb, obj = m.group("verb"), m.group("object").split() + _passive_object(text, m)
        objects = ALLOWED_OBJECTS.get(verb)
        if verb not in allowed or (objects and not any(f" {o} " in f" {' '.join(obj)} " for o in objects)):
            return True
    return False


def verify(answer: str, *, citation_ids: set[str], looked_up_policy: bool, performed: Iterable[str] = ()) -> Verdict:
    issues: list[str] = []
    allowed = frozenset().union(*(ALLOWED_CLAIMS.get(t, frozenset()) for t in performed))
    sentences = [s for s in _SENTENCE.split(answer.strip()) if s]
    kept = [s for s in sentences if not _false_claim(s, allowed)]
    if len(kept) != len(sentences):
        issues.append("claimed_write")
    text = " ".join(kept).strip() if len(kept) != len(sentences) else answer.strip()

    def _cite(m: re.Match) -> str:
        if m.group(1) in citation_ids:
            return m.group(0)
        if "unknown_citation" not in issues:
            issues.append("unknown_citation")
        return ""

    text = re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]{2,}", " ", _CITE.sub(_cite, text))).strip()
    folded = _CAPABILITY.sub(" ", fold(text))
    lowered = unicodedata.normalize("NFC", text).lower()
    if not looked_up_policy and (
        any(h in folded for h in _POLICY_HINT) or any(h in lowered for h in _POLICY_HINT_ACCENTED)
    ):
        issues.append("uncited_policy")
        text = f"{text} {UNVERIFIED_NOTE}".strip()
    if "claimed_write" in issues:
        text = f"{text} {WRITE_NOTE}".strip()
    return Verdict(answer=text or WRITE_NOTE, issues=issues)
