"""Kho quy chế để agent trích dẫn (T-015): đoạn văn có mã, dựng TỪ PACK và từ các file `policy_corpus` của pack.

Hai nguồn, cùng một hình dạng `PolicySnippet(id, source, title, text)`:
1. Sinh từ cấu hình pack (loại nghỉ, người duyệt, ủy quyền, điều phối, xin miễn...). Vì sinh từ chính cấu hình mà code
   dùng, câu trích không thể lệch với điều hệ thống thật sự làm. Mã dạng `PACK-...`.
2. File markdown trong `policy_corpus` (nếu có trên đĩa): mỗi mục `## [MÃ] Tiêu đề` là một đoạn. File không có thì bỏ
   qua (pack mẫu trỏ tới văn bản chưa đưa vào repo).

Tìm kiếm: nếu đã dựng index vector (`scripts/build_policy_index.py`, model e5 cục bộ, Chroma ở `data/chroma`) thì xếp
theo độ giống ngữ nghĩa cộng điểm từ khóa (`src/services/policy_index.py`); không có index, thiếu gói hay index cũ so với
kho thì rơi về so khớp từ khóa đã bỏ dấu (tất định, không cần mạng hay API key). Kết quả cùng một hình dạng.

Trích dẫn (`citation`): đoạn từ pack (`kind="pack"`, sinh từ chính cấu hình đang chạy) và đoạn từ file `verbatim: true`
(nguyên văn văn bản gốc) được đánh dấu đã đối chiếu khi câu trích khớp từng chữ với đoạn trong kho (`verify_quote`).
Ghi chép của nhóm (`verbatim: false`) luôn là "chưa đối chiếu".
"""

from __future__ import annotations

import logging
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from src.packs.models import Pack
from src.services.timetable_import import fold

log = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[2]
_SECTION = re.compile(r"^##\s*\[([A-Za-z0-9_.-]+)\]\s*(.+)$")
# Từ quá chung, bỏ khi chấm điểm khớp
_STOP = frozenset("toi ban la co khong the nao bao nhieu duoc cho cua va hay voi nhu thi gi ai khi de mot cac nhung".split())


@dataclass(frozen=True)
class PolicySnippet:
    id: str
    source: str  # tên văn bản hiển thị, vd "Quy chế của trường (cấu hình hệ thống)"
    title: str
    text: str
    kind: Literal["pack", "verbatim", "note"] = "pack"
    source_url: str | None = None

    @property
    def quote(self) -> str:
        return self.text

    @property
    def verifiable(self) -> bool:
        """Nguồn là cấu hình đang chạy hoặc nguyên văn văn bản gốc (không phải ghi chép, tóm tắt)."""
        return self.kind in ("pack", "verbatim")


def _days(x: float) -> str:
    return f"{int(x)}" if float(x).is_integer() else f"{x:g}"


def pack_snippets(pack: Pack) -> list[PolicySnippet]:
    src = f"Quy chế {pack.name} (cấu hình hệ thống, phiên bản {pack.version})"
    label = pack.roles.get
    out: list[PolicySnippet] = []
    for lt in pack.leave_types:
        attach = "cần kèm giấy tờ (ví dụ giấy khám bệnh)" if lt.needs_attachment else "không bắt buộc kèm giấy tờ"
        out.append(
            PolicySnippet(
                f"PACK-LEAVE-{lt.code.upper()}",
                src,
                lt.name,
                f"{lt.name}: tối đa {_days(lt.yearly_quota_days)} ngày mỗi năm; {attach}.",
            )
        )
    ap = pack.approval
    approver = label(ap.approver_role, ap.approver_role)
    requesters = ", ".join(label(r, r) for r in ap.requester_roles)
    out.append(
        PolicySnippet(
            "PACK-APPROVAL",
            src,
            "Ai duyệt đơn",
            f"Đơn nghỉ được duyệt MỘT bước. {approver} duyệt đơn của mọi cơ sở"
            + (
                f"; {label(ap.delegate_role, ap.delegate_role)} chỉ duyệt khi được {approver} ủy quyền cho đúng cơ sở của "
                "đơn, trong khoảng ngày ủy quyền"
                if ap.allow_delegation and ap.delegate_role
                else ""
            )
            + f". Người tạo đơn: {requesters}. {approver} xin nghỉ ngoài hệ thống.",
        )
    )
    if ap.coordinator_roles:
        coordinators = ", ".join(label(r, r) for r in ap.coordinator_roles)
        leaders = {ap.approver_role, ap.delegate_role}
        dept = [label(r, r) for r in ap.coordinator_roles if r not in leaders]
        backup = [label(r, r) for r in ap.coordinator_roles if r in leaders]
        if ap.leadership_backup_only and dept and backup:
            coordinators = (
                f"{', '.join(dept)} cùng tổ với người xin nghỉ; {', '.join(backup)} chỉ sắp xếp dự phòng khi tổ không có "
                "tổ trưởng hoặc tổ trưởng là người xin nghỉ"
            )
        subs = ", ".join(label(r, r) for r in ap.substitute_roles)
        out.append(
            PolicySnippet(
                "PACK-COORDINATION",
                src,
                "Ai sắp xếp người dạy thay",
                f"Sau khi đơn được duyệt, người sắp xếp dạy thay theo từng tiết là: {coordinators}. Người được bố trí dạy "
                f"thay: {subs}. Hệ thống chỉ gợi ý, người điều phối chốt bằng nút trên thẻ.",
            )
        )
    sub = pack.substitute
    if sub is not None:
        hc = sub.hard_constraints
        caps = []
        if hc.max_periods_per_day:
            caps.append(f"tối đa {hc.max_periods_per_day} tiết mỗi ngày")
        if hc.max_periods_per_week:
            caps.append(f"tối đa {hc.max_periods_per_week} tiết mỗi tuần")
        if caps:  # engine đếm tổng tiết, không chỉ tiết dạy thay (sửa chỗ lệch giữa quy chế và bộ lọc của PR #25)
            caps[-1] += " (tính cả tiết dạy chính, tiết dạy thay và tiết đã gợi ý trong cùng phương án)"
        caps_text = "; ".join(caps) if caps else "không giới hạn số tiết dạy thay mỗi ngày hay mỗi tuần"
        out.append(
            PolicySnippet(
                "PACK-SUBSTITUTE-RULES",
                src,
                "Điều kiện chọn người dạy thay",
                "Người dạy thay không được trùng tiết, không đang nghỉ, không phải người xin nghỉ; "
                f"{caps_text}.",
            )
        )
        from src.core.ranking import CRITERIA_LABELS, KNOWN_CRITERIA

        steps = [CRITERIA_LABELS[c] for c in sub.soft_preferences if c in KNOWN_CRITERIA]
        std = sub.workload_standard
        out.append(
            PolicySnippet(
                "PACK-SUBSTITUTE-RANKING",
                src,
                "Thứ tự chọn người dạy thay và định mức",
                (
                    "Sau khi lọc điều kiện cứng, hệ thống gợi ý người dạy thay theo thứ tự ưu tiên: "
                    + "; ".join(f"{i}) {t}" for i, t in enumerate(steps, 1))
                    if sub.rank_candidates and steps
                    else "Hệ thống chỉ lọc điều kiện cứng, chưa xếp hạng người dạy thay"
                )
                + ". Người điều phối chọn người khác với gợi ý đứng đầu phải ghi lý do, lưu trong nhật ký."
                + (
                    f" Định mức {std.periods_per_week} tiết mỗi tuần, {std.periods_per_year} tiết mỗi năm học chỉ để "
                    "thống kê, không dùng để loại người dạy thay."
                    if std
                    else ""
                ),
            )
        )
        limit = sub.max_exemption_requests
        out.append(
            PolicySnippet(
                "PACK-EXEMPTION",
                src,
                "Xin miễn dạy thay",
                "Người được bố trí không từ chối tùy ý; muốn đổi thì gửi xin miễn kèm lý do. "
                + (f"Mỗi người được xin miễn tối đa {limit} lần trong một ca." if limit else "Không giới hạn số lần xin miễn."),
            )
        )
    return out


def _file_snippets(
    path: Path, source: str, kind: Literal["verbatim", "note"] = "note", url: str | None = None
) -> list[PolicySnippet]:
    out: list[PolicySnippet] = []
    current: tuple[str, str] | None = None
    lines: list[str] = []

    def flush() -> None:
        if current and any(x.strip() for x in lines):
            text = " ".join(x.strip() for x in lines if x.strip())
            out.append(PolicySnippet(current[0], source, current[1], text, kind, url))

    for raw in path.read_text(encoding="utf-8").splitlines():
        m = _SECTION.match(raw)
        if m:
            flush()
            current, lines = (m.group(1), m.group(2).strip()), []
        elif current:
            lines.append(raw)
    flush()
    return out


# Cache theo đối tượng pack (pack đã nạp là dùng chung, không đổi sau khi nạp; reload_pack tạo đối tượng mới)
_CACHE: dict[int, tuple[Pack, tuple[PolicySnippet, ...]]] = {}


def corpus(pack: Pack) -> list[PolicySnippet]:
    hit = _CACHE.get(id(pack))
    if hit is not None and hit[0] is pack:
        return list(hit[1])
    snippets = list(pack_snippets(pack))
    for doc in pack.policy_corpus or []:
        p = (ROOT / doc.path) if not Path(doc.path).is_absolute() else Path(doc.path)
        if p.is_file():
            snippets.extend(_file_snippets(p, doc.title, "verbatim" if doc.verbatim else "note", doc.source_url))
    if len(_CACHE) > 16:
        _CACHE.clear()
    _CACHE[id(pack)] = (pack, tuple(snippets))
    return snippets


def _terms(text: str) -> list[str]:
    return [w for w in fold(text).split() if len(w) > 1 and w not in _STOP]


# Cách hỏi thường gặp -> chữ trong văn bản (đã bỏ dấu), thêm vào câu hỏi trước khi tìm từ khóa. Giữ nhỏ: chỉ những cặp
# mà eval cho thấy tìm từ khóa trượt. Tìm vector không cần bảng này.
_SYNONYMS = (
    ("toi da", "gioi han"),
    ("tran so tiet", "gioi han"),
    ("dam cuoi", "ket hon"),
    ("cuoi vo", "ket hon"),
    ("cuoi chong", "ket hon"),
    # viết tắt cấp học: văn bản luật luôn viết đầy đủ
    ("thcs", "trung hoc co so"),
    ("thpt", "trung hoc pho thong"),
    ("bhxh", "bao hiem xa hoi"),
)


def expand_question(question: str) -> str:
    f = fold(question)
    extra = [to for frm, to in _SYNONYMS if frm in f and to not in f]
    return f + (" " + " ".join(extra) if extra else "")


def keyword_scores(pack: Pack, question: str) -> dict[str, float]:
    """{mã đoạn: điểm} theo số từ và cặp từ chung với câu hỏi (bỏ dấu, thêm từ đồng nghĩa); chỉ đoạn có điểm > 0."""
    q = _terms(expand_question(question))
    if not q:
        return {}
    q_pairs = set(zip(q, q[1:], strict=False))
    docs = [(s.id, _terms(f"{s.title} {s.text}")) for s in corpus(pack)]
    pairs_of = [set(zip(words, words[1:], strict=False)) for _, words in docs]
    df: dict[str, int] = {}
    pair_df: dict[tuple[str, str], int] = {}
    for (_, words), pairs in zip(docs, pairs_of, strict=True):
        for w in set(words):
            df[w] = df.get(w, 0) + 1
        for pr in pairs:
            pair_df[pr] = pair_df.get(pr, 0) + 1
    # Trọng số theo độ hiếm (IDF), áp cho cả từ lẫn cặp từ liền nhau: có trong <= RARE_DOCS đoạn thì đủ điểm (1 cho từ,
    # 2 cho cặp), càng phổ biến càng ít điểm. Kho nhiều điều luật thì "phổ" (phổ thông), "này" (Điều này) và các cặp như
    # "giáo viên", "lao động" xuất hiện khắp nơi; tính đủ điểm thì "Cách nấu phở bò" hay "Giáo viên nên mặc gì" cũng khớp.
    # Kho rất nhỏ (<= RARE_DOCS đoạn) thì mọi từ đều coi là hiếm.
    n_docs = len(docs)
    if n_docs <= RARE_DOCS:

        def rarity(n: int) -> float:
            return 1.0

    else:
        denom = math.log(n_docs / RARE_DOCS)

        def rarity(n: int) -> float:
            return max(0.0, min(1.0, math.log(n_docs / n) / denom))

    out: dict[str, float] = {}
    for (sid, words), pairs in zip(docs, pairs_of, strict=True):
        shared = set(q) & set(words)
        hit = sum(rarity(df[w]) for w in shared) + sum(2 * rarity(pair_df[pr]) for pr in q_pairs & pairs)
        if hit:
            out[sid] = hit
    return out


# Từ có trong không quá chừng này đoạn được coi là hiếm (1 điểm khi trùng); xem keyword_scores
RARE_DOCS = 3
# Ngưỡng nhận một đoạn: tương đương một cặp từ hiếm, hoặc khoảng hai từ hiếm. Một từ chung là chưa đủ vì bỏ dấu làm trùng
# nghĩa ("thời tiết" và "tiết dạy", "bò" và "bố trí")
MIN_KEYWORD_SCORE = 2


def keyword_search(pack: Pack, question: str, k: int = 3) -> list[PolicySnippet]:
    """Đoạn khớp từ khóa nhất (điểm >= MIN_KEYWORD_SCORE); hòa thì theo thứ tự trong kho. Không khớp gì thì rỗng."""
    scores = keyword_scores(pack, question)
    ranked = sorted(
        (-scores[s.id], i, s) for i, s in enumerate(corpus(pack)) if scores.get(s.id, 0) >= MIN_KEYWORD_SCORE
    )
    return [s for _, _, s in ranked[:k]]


def search(pack: Pack, question: str, k: int = 3) -> list[PolicySnippet]:
    """Đoạn liên quan nhất: index vector nếu có và khớp kho hiện tại, không thì từ khóa."""
    from src.services import policy_index

    index = policy_index.active_index()
    if index is not None:
        try:
            hits = index.search(pack, question, k)
        except Exception as exc:  # index hỏng hay model lỗi giữa chừng: không làm Trợ lý gãy
            log.warning("Tìm vector lỗi (%s): dùng từ khóa", exc)
            hits = None
        if hits is not None:
            return hits
    return keyword_search(pack, question, k)


def _norm(text: str) -> str:
    return " ".join(text.split())


def verify_quote(pack: Pack, snippet_id: str, quote: str) -> bool:
    """Câu trích khớp từng chữ (chỉ gộp khoảng trắng) với một đoạn có nguồn kiểm chứng được trong kho."""
    s = by_id(pack, snippet_id)
    return bool(s and s.verifiable and _norm(quote) and _norm(quote) in _norm(s.text))


def cite(pack: Pack, s: PolicySnippet) -> dict[str, object]:
    """Trích dẫn gửi cho Trợ lý và giao diện: mã, nguồn, nguyên văn, đã đối chiếu chưa, đường dẫn văn bản gốc."""
    return {
        "id": s.id, "source": s.source, "title": s.title, "text": s.text,
        "verified": verify_quote(pack, s.id, s.text), "url": s.source_url,
    }  # fmt: skip


def by_id(pack: Pack, snippet_id: str) -> PolicySnippet | None:
    return next((s for s in corpus(pack) if s.id == snippet_id), None)
