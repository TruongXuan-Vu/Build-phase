"""Verifier C-11 (T-021): kiểm câu trả lời cuối của Trợ lý BẰNG CODE, không chỉ bằng prompt.

Ba luật, chạy sau finalize, trước khi câu trả lời tới người dùng:

1. `claimed_write`: Trợ lý chỉ ghi khi người dùng đã xác nhận (HITL), nên câu nó tự nhận đã làm thao tác ghi ("tôi đã
   gửi đơn", "trợ lý vừa bố trí...") trong lượt KHÔNG có hành động đã xác nhận và chạy thành công là sai. Bỏ câu đó và
   nhắc người dùng bấm nút trên thẻ.
2. `unknown_citation`: mã trích dẫn dạng `[MÃ]` phải là đoạn quy chế tool đã trả trong lượt này. Mã lạ (LLM bịa) bị bỏ.
3. `uncited_policy`: câu trả lời nói về quy định (số ngày, giấy tờ, ai duyệt) mà lượt này không tra quy chế thì gắn lời
   nhắc "chưa đối chiếu quy chế" thay vì để người dùng tin là quy định.

Hàm thuần (không gọi LLM, không đọc DB) để test và eval chạy offline.
"""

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
# Câu "đã làm" chỉ được giữ khi đúng việc người dùng đã xác nhận và đã chạy (động từ viết không dấu). Gửi đơn là đưa đơn
# tới người duyệt và người điều phối, nên cho phép "đã gửi/nộp đơn" và "đã báo tổ trưởng"; KHÔNG cho phép "đã bố trí
# người thay", "đã duyệt", "đã báo cô Lan".
ALLOWED_CLAIMS: dict[str, frozenset[str]] = {"submit_my_leave": frozenset({"gui", "nop", "bao", "thong bao"})}
# Việc được phép thì tân ngữ phải đúng: "đã gửi ĐƠN", không phải "đã gửi email cho cô Lan"; "đã báo TỔ TRƯỞNG", không
# phải "đã báo phụ huynh"
_RECIPIENTS = ("to truong", "hieu truong", "ban giam hieu", "nguoi duyet")
ALLOWED_OBJECTS: dict[str, tuple[str, ...]] = {
    "gui": ("don",), "nop": ("don",), "bao": _RECIPIENTS, "thong bao": _RECIPIENTS,
}  # fmt: skip
# Trong câu đã có lời nhận "đã làm", dò thêm các việc ghi khác nối vào bằng "và/đồng thời/cũng/rồi/đã/vừa" hoặc bị động
# "được thông báo" (trên chữ không dấu). "chờ được duyệt", "khi được duyệt" là nói việc sắp tới, không phải nhận đã làm.
_MORE_ACTS = re.compile(
    r"\b(?:da|vua|dong thoi|cung|va|roi|(?<!cho )(?<!khi )duoc)\s+(?:giup ban\s+|duoc\s+)?"
    r"(gui|duyet|tao|huy|bo tri|phan cong|luu|xac nhan|nop|cap nhat|xoa|thu hoi|uy quyen|thong bao|bao)\b"
    r"(?=((?:\s+\w+){0,4}))"  # tân ngữ: nhìn trước, không nuốt việc kế tiếp ("gửi đơn và đã báo")
)
_CITE = re.compile(r"\[([A-Z][A-Z0-9_.-]{1,40})\]")
_POLICY_HINT = ("quy dinh", "quy che", "ngay moi nam", "giay kham", "giay to", "duoc phep")
# "tối đa" dò trên chữ CÓ dấu: bỏ dấu thì trùng "tôi đã" ("Tôi đã gửi đơn" không phải nêu quy định)
_POLICY_HINT_ACCENTED = ("tối đa",)
_SENTENCE = re.compile(r"(?<=[.!?\n])\s+")
# Câu nhắc tới việc TRA quy chế ("tra quy chế giúp bạn", "hỏi về quy định") không phải là nêu quy định: bỏ trước khi
# dò _POLICY_HINT, để câu chào hay câu giới thiệu khả năng không bị gắn UNVERIFIED_NOTE.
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


def _false_claim(sentence: str, allowed: frozenset[str]) -> bool:
    claims = list(_CLAIM.finditer(sentence))
    if not claims:
        return False
    if any(fold(m.group(4)) not in allowed for m in claims):
        return True
    # Lời nhận hợp lệ ("Tôi đã gửi đơn"): mọi việc ghi khác trong CÙNG câu cũng phải đúng việc đã làm, đúng tân ngữ
    text = fold(sentence[claims[0].start() :])
    for m in _MORE_ACTS.finditer(text):
        verb, obj = m.group(1), m.group(2).split()
        if "duoc" in m.group(0).split():  # bị động: tân ngữ đứng trước ("tổ trưởng đã được thông báo")
            obj += re.findall(r"\w+", text[: m.start()])[-3:]
        objects = ALLOWED_OBJECTS.get(verb)
        if verb not in allowed or (objects and not any(f" {o} " in f" {' '.join(obj)} " for o in objects)):
            return True
    return False


def verify(answer: str, *, citation_ids: set[str], looked_up_policy: bool, performed: Iterable[str] = ()) -> Verdict:
    """`performed`: tên các tool người dùng đã xác nhận và chạy thành công trong lượt này. Chỉ câu "đã làm" khớp đúng việc
    đó (gửi đơn -> "đã gửi") được giữ; câu nhận đã làm việc khác vẫn bị bỏ."""
    issues: list[str] = []
    allowed = frozenset().union(*(ALLOWED_CLAIMS.get(t, frozenset()) for t in performed))
    sentences = [s for s in _SENTENCE.split(answer.strip()) if s]
    kept = [s for s in sentences if not _false_claim(s, allowed)]
    if len(kept) != len(sentences):
        issues.append("claimed_write")
    # Không bỏ câu nào thì giữ nguyên văn (cả xuống dòng của danh sách); có bỏ thì nối các câu còn lại
    text = " ".join(kept).strip() if len(kept) != len(sentences) else answer.strip()

    def _cite(m: re.Match) -> str:
        if m.group(1) in citation_ids:
            return m.group(0)
        if "unknown_citation" not in issues:
            issues.append("unknown_citation")
        return ""

    # Gộp khoảng trắng thừa (chỗ mã trích dẫn bị bỏ) nhưng GIỮ xuống dòng: danh sách gạch đầu dòng không dính vào câu trước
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
