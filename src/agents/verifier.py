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
from dataclasses import dataclass, field

from src.services.timetable_import import fold

_WRITE_VERBS = r"(gửi|gui|duyệt|duyet|tạo|tao|hủy|huy|bố trí|bo tri|phân công|phan cong|lưu|luu|xác nhận|xac nhan|nộp|nop|cập nhật|cap nhat|xóa|xoa|thu hồi|thu hoi|ủy quyền|uy quyen)"
_CLAIM = re.compile(
    rf"\b(tôi|toi|mình|minh|trợ lý|tro ly|em)\s+(đã|da|vừa|vua|đã giúp bạn|da giup ban)\s+(giúp bạn\s+)?{_WRITE_VERBS}",
    re.IGNORECASE,
)
_CITE = re.compile(r"\[([A-Z][A-Z0-9_.-]{1,40})\]")
_POLICY_HINT = ("quy dinh", "quy che", "toi da", "ngay moi nam", "giay kham", "giay to", "duoc phep")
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


def verify(answer: str, *, citation_ids: set[str], looked_up_policy: bool, performed_write: bool = False) -> Verdict:
    """`performed_write`: lượt này có hành động người dùng đã xác nhận và chạy thành công (khi đó câu "đã gửi" là đúng)."""
    issues: list[str] = []
    sentences = [s for s in _SENTENCE.split(answer.strip()) if s]
    kept = sentences if performed_write else [s for s in sentences if not _CLAIM.search(s)]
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
    if not looked_up_policy and any(h in _CAPABILITY.sub(" ", fold(text)) for h in _POLICY_HINT):
        issues.append("uncited_policy")
        text = f"{text} {UNVERIFIED_NOTE}".strip()
    if "claimed_write" in issues:
        text = f"{text} {WRITE_NOTE}".strip()
    return Verdict(answer=text or WRITE_NOTE, issues=issues)
