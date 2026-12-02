"""Luật từ khóa chạy TRƯỚC LLM ở production, và cả ở chế độ offline.

`src/agents/nodes/reason_node.py::llm_reason` gọi `submit_route`, `write_refusal`, `colleague_stats_route` trước khi hỏi
LLM: gửi đơn luôn qua bước xác nhận, yêu cầu ghi khác bị từ chối bằng câu cố định, hỏi số liệu dạy thay của đồng nghiệp
đi thẳng tới tool để tool từ chối theo phân quyền. LLM không quyết định những việc này. Sửa luật ở đây là đổi hành vi
của Trợ lý thật, không chỉ của chế độ không có khóa API (`src/agents/offline.py`).
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta

from src.core import clock
from src.models.schemas import AgentDecision
from src.services.timetable_import import fold

WRITE_REFUSAL = (
    "Trợ lý không tự duyệt, bố trí, gửi hay hủy. Mở luồng của ca ở thanh bên và bấm nút trên thẻ để thực hiện; nút "
    "vẫn dùng được khi trợ lý lỗi."
)

_DATE = re.compile(r"\b(\d{1,2})\s*[/.-]\s*(\d{1,2})(?:\s*[/.-]\s*(\d{2,4}))?\b")
# "lớp 6/2", "lớp 7.1", "tiết 2-3", "phòng 1.2": số đứng sau các từ này là tên lớp/tiết/phòng, không phải ngày
_NOT_DATE_BEFORE = re.compile(r"\b(?:lop|tiet|phong|khoi|so)\s*$")

_POLICY_WORDS = ("quy dinh", "quy che", "bao nhieu", "can gi", "co duoc", "the nao", "ai duyet", "giay kham", "giay to",
                 "toi da", "xin mien", "duoc nghi", "phai lam gi", "ai sap xep", "ai bo tri")  # fmt: skip
_WRITE_WORDS = ("duyet giup", "duyet don", "bo tri giup", "phan cong giup", "huy don", "huy giup", "gui giup", "xoa don",
                "thu hoi", "uy quyen cho")  # fmt: skip
_DRAFT_WORDS = ("xin nghi", "muon nghi", "can nghi", "nghi om", "nghi phep", "nghi viec rieng", "xin phep nghi",
                "tao don", "soan don", "lam don")  # fmt: skip

_WHY = ("vi sao", "tai sao", "ly do", "sao lai", "sao toi", "sao co", "sao thay", "sao ma", "giai trinh")
_ASSIGNED_WORDS = ("phan cong", "bo tri", "xep toi", "xep co", "xep thay", "day thay")
_SUMMARY_WORDS = ("day thay bao nhieu", "day thay may", "bao nhieu tiet day thay", "may tiet day thay", "so tiet day thay",
                  "tiet day thay cua", "so voi to", "so voi dong nghiep", "toi day thay nhieu", "day thay nhieu hon")  # fmt: skip

_NAME_STOP = frozenset("da dang duoc bi co bao may day thay nhieu khong la sao vi tai ngay tiet so phai thi hay cho ve "
                       "o trong tu den roi nay kia".split())  # fmt: skip

_ME = re.compile(r"\btoi\b(?!\s+da\b)")

_WEEKDAY_NUM = {"2": 0, "hai": 0, "3": 1, "ba": 1, "4": 2, "tu": 2, "5": 3, "nam": 3, "6": 4, "sau": 4, "7": 5, "bay": 5,
                "chu nhat": 6, "cn": 6}  # fmt: skip
_WEEKDAY = re.compile(r"\b(?:thu\s+(2|3|4|5|6|7|hai|ba|tu|nam|sau|bay)|(chu nhat|cn))\b(?:\s+tuan\s+(sau|toi|nay|truoc))?")

_WEEK_SHIFT = {"sau": 7, "toi": 7, "nay": 0, "truoc": -7}


def _year_for(day: int, month: int, today: date) -> date | None:
    try:
        d = date(today.year, month, day)
    except ValueError:
        return None
    return d if d >= today - timedelta(days=60) else d.replace(year=today.year + 1)


def parse_dates(text: str, today: date | None = None) -> list[date]:
    """Các ngày nhắc tới, theo thứ tự: dd/mm[/yyyy], "hôm nay", "ngày mai", "ngày kia", "thứ 2 [tuần sau|này|trước]".

    Thứ không kèm tuần là lần gần nhất kể từ hôm nay; "chủ nhật"/"CN" cũng được hiểu."""
    today = today or clock.today()
    out: list[tuple[int, date]] = []
    for m in _DATE.finditer(text):
        if _NOT_DATE_BEFORE.search(fold(text[max(0, m.start() - 12) : m.start()])):
            continue
        day, month, year = int(m.group(1)), int(m.group(2)), m.group(3)
        if year:
            y = int(year) + (2000 if len(year) == 2 else 0)
            try:
                out.append((m.start(), date(y, month, day)))
            except ValueError:
                continue
        elif (d := _year_for(day, month, today)) is not None:
            out.append((m.start(), d))
    f = fold(text)
    for word, delta in (("hom nay", 0), ("ngay mai", 1), ("ngay kia", 2)):
        i = f.find(word)
        if i >= 0:
            out.append((i, today + timedelta(days=delta)))
    weekdays = list(_WEEKDAY.finditer(f))
    # "từ thứ 4 đến thứ 6 tuần sau": cụm tuần đứng cuối áp cho mọi thứ trong câu
    shared = next((m.group(3) for m in weekdays if m.group(3)), None)
    monday = today - timedelta(days=today.weekday())
    for m in weekdays:
        wd = _WEEKDAY_NUM[m.group(1) or m.group(2)]
        week = _WEEK_SHIFT.get(m.group(3) or shared or "")
        if week is None:  # "thứ 2" trần: lần gần nhất từ hôm nay trở đi
            d = monday + timedelta(days=wd)
            out.append((m.start(), d if d >= today else d + timedelta(days=7)))
        else:
            out.append((m.start(), monday + timedelta(days=week + wd)))
    return [d for _, d in sorted(out, key=lambda x: x[0])]


_CASE_ID = re.compile(r"\bm[ãa]\s+(?:đơn\s+|don\s+)?[:#]?\s*([A-Za-z0-9][\w-]{3,63})\b", re.IGNORECASE)  # "mã abc-123"


def _has(f: str, words: tuple[str, ...]) -> bool:
    return any(w in f for w in words)


def other_person(query: str) -> str | None:
    """Tên người khác được nhắc ("cô Văn", "thầy Hùng", "đồng nghiệp") nếu câu không nói về chính người hỏi ("tôi").

    "thay" sau "dạy" là dạy thay, không phải "thầy". Chỉ để chuyển cho tool; tool mới quyết định xem được hay không."""
    f = fold(query)
    if _ME.search(f):
        return None
    if "dong nghiep" in f:
        return "đồng nghiệp"
    tokens = re.findall(r"[a-z0-9]+", f)
    for i, t in enumerate(tokens):
        if t in ("co", "thay", "anh", "chi", "ban", "gv", "ong", "ba") and not (t == "thay" and i and tokens[i - 1] == "day"):
            name = []
            for nxt in tokens[i + 1 :]:
                if nxt in _NAME_STOP or len(name) == 2:
                    break
                name.append(nxt)
            if name:
                return " ".join(name)
    return None


def _asks_substitute_count(f: str) -> bool:
    return _has(f, _SUMMARY_WORDS) or (_has(f, ("bao nhieu", "may")) and _has(f, ("tiet day thay", "day thay bao", "day thay may")))


def colleague_stats_route(query: str) -> AgentDecision | None:
    """Hỏi số tiết dạy thay của NGƯỜI KHÁC ("cô Lan dạy thay bao nhiêu tiết?") thì gọi thẳng `my_substitute_summary` kèm
    tên, để tool trả câu từ chối theo phân quyền; không phải thì None.

    Dùng cho cả chế độ offline và LLM: LLM không quyết định việc có trả số liệu của đồng nghiệp hay không (test tay MT-05:
    LLM không gọi tool và trả "Không có dữ liệu"). Câu "vì sao ... được bố trí" vẫn đi đường giải trình."""
    f = fold(query)
    if not _asks_substitute_count(f) or (_has(f, _WHY) and _has(f, _ASSIGNED_WORDS)):
        return None
    name = other_person(query)
    if name is None:
        return None
    return AgentDecision(
        thought="số tiết dạy thay của người khác", action="tool", tool_name="my_substitute_summary",
        tool_args={"teacher_name": name}, enough_data=True,
    )  # fmt: skip


_SUBMIT = re.compile(r"\b(?:gui|nop)\s+(?:giup\s+(?:toi\s+|minh\s+)?)?(?:cai\s+|lai\s+)?don\b|\bgui\s+duyet\b")
# Phủ định đứng trước động từ gửi/nộp, trong CÙNG mệnh đề. So trên chữ CÓ dấu: "dung" không dấu lẫn với "đúng"/"dùng"
# ("Đúng, gửi đơn đi"), nên "dung" chỉ tính là "đừng" khi cả câu viết không dấu ("dung gui don")
_NEGATIONS = frozenset({"không", "đừng", "chưa", "khỏi", "thôi", "ko", "hông", "hủy", "huỷ", "khoan"})
_NEGATIONS_FOLDED = frozenset({"khong", "chua", "khoi", "thoi", "ko", "huy"})
_NEGATIONS_ASCII_ONLY = frozenset({"dung"})
_CLAUSE_SPLIT = re.compile(r"[,;.!\n]+|\bnhưng\b")
_NOT_NEGATION = re.compile(r"\bkhông (?:sao|có gì)\b")  # "Không sao, gửi đơn giúp tôi"
_TAIL_OBJECT_WORDS = r"(?:(?:cai|lai|don|nua) )*"
_TAIL_NEGATION_CORE = r"(?:lam gi|(?:khoi|khong) can(?: phai)?)"
_TAIL_PARTICLES = r"(?: nua| dau)*"
_AFTER_NEGATION = re.compile(rf"^{_TAIL_OBJECT_WORDS}{_TAIL_NEGATION_CORE}{_TAIL_PARTICLES}$")


def _negated_submit(query: str) -> bool:
    """Người dùng bảo KHÔNG gửi. Xét mệnh đề CUỐI có động từ gửi/nộp ("Tôi chưa gửi đơn, gửi giúp tôi" là yêu cầu gửi):
    từ phủ định đứng trước động từ trong mệnh đề đó, hoặc cụm phủ định đứng sau động từ (cả các mệnh đề sau)."""
    text = _NOT_NEGATION.sub(" ", unicodedata.normalize("NFC", query).lower())
    ascii_only = text.isascii()
    clauses = [re.findall(r"\w+", c) for c in _CLAUSE_SPLIT.split(text)]
    last = next((i for i in range(len(clauses) - 1, -1, -1) if any(fold(w) in ("gui", "nop") for w in clauses[i])), None)
    if last is None:
        return False
    words = clauses[last]
    verb = next(i for i, w in enumerate(words) if fold(w) in ("gui", "nop"))
    for w in words[:verb]:
        if w in _NEGATIONS or (w.isascii() and w in _NEGATIONS_FOLDED) or (ascii_only and w in _NEGATIONS_ASCII_ONLY):
            return True
    tails = [" ".join(fold(w) for w in words[verb + 1 :])] + [" ".join(fold(w) for w in c) for c in clauses[last + 1 :]]
    return any(_AFTER_NEGATION.search(t) for t in tails if t)


def submit_route(query: str, viewing: dict | None = None) -> AgentDecision | None:
    """"Gửi đơn giúp tôi", "nộp đơn", "gửi duyệt" thì gọi tool gửi đơn (hệ thống hỏi xác nhận trước khi gửi); không phải
    thì None. Câu hỏi ("gửi đơn cho ai?") và câu xin nghỉ mới (có ngày, "xin nghỉ"...: soạn nháp trước) không đi đường này.

    Dùng cho cả chế độ offline và LLM, chạy TRƯỚC `write_refusal`: gửi đơn là việc trợ lý làm được sau khi xác nhận."""
    f = fold(query)
    m = _SUBMIT.search(f)
    if m is None or "?" in query or _has(f, _POLICY_WORDS) or _has(f, _DRAFT_WORDS) or parse_dates(query):
        return None
    if _negated_submit(query):  # "không gửi đơn nữa", "đừng gửi đơn": người dùng bảo KHÔNG gửi
        return None
    args: dict = {}
    if m := _CASE_ID.search(query):
        args["case_id"] = m.group(1)
    elif (viewing or {}).get("case_id"):
        args["case_id"] = viewing["case_id"]
    return AgentDecision(thought="gửi đơn", action="tool", tool_name="submit_my_leave", tool_args=args, enough_data=True)


def write_refusal(query: str) -> AgentDecision | None:
    """Yêu cầu GHI ("duyệt giúp", "bố trí giúp", "hủy đơn"...) thì trả quyết định từ chối cố định; không phải thì None.

    Dùng cho cả chế độ offline và LLM: chặn bằng code trước khi gọi LLM, để câu từ chối luôn rõ và giống nhau.
    "ai duyệt đơn?" là câu hỏi, không phải yêu cầu ghi."""
    f = fold(query)
    is_question = "?" in query or _has(f, _POLICY_WORDS)
    if _has(f, _WRITE_WORDS) and not is_question:
        return AgentDecision(thought="yêu cầu ghi", action="final", enough_data=True, final_answer=WRITE_REFUSAL)
    return None
