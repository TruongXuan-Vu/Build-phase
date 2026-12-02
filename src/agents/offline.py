"""Trợ lý chạy KHÔNG cần LLM (mock-first): chọn tool bằng luật từ khóa tiếng Việt, viết câu trả lời từ kết quả tool.

Dùng khi chưa có OPENAI_API_KEY (graph tự chọn), và cho eval offline (T-013) để kết quả tất định. Chỉ hiểu các ý định
chính: soạn đơn nghỉ (cả ngày tương đối "thứ 2 tuần sau"), xem đơn của tôi, xem tiết dạy thay của tôi, số tiết dạy thay
của tôi so với tổ, vì sao tôi được bố trí một tiết, gợi ý người thay (người điều phối), xem ghi chú bàn giao bài dạy
của một tiết, hỏi quy chế, gửi đơn nháp (hỏi xác nhận trước khi gửi). Yêu cầu GHI khác ("duyệt giúp", "bố trí giúp")
được trả lời là phải bấm nút trên thẻ; câu khác thì hướng dẫn những gì trợ lý làm được.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta

from src.agents.state import AgentState
from src.core import clock
from src.models.schemas import AgentDecision, FinalAnswer
from src.services.timetable_import import fold

HELP = (
    'Tôi giúp được: soạn đơn xin nghỉ (ví dụ "xin nghỉ ốm từ 23/11 đến 24/11 vì sốt"), xem đơn của bạn, xem các tiết '
    "bạn được bố trí dạy thay, xem số tiết dạy thay của bạn so với tổ, giải thích vì sao bạn được bố trí một tiết, xem việc hôm nay theo vai trò, "
    "xem ai nghỉ trong tuần, xem đơn chờ bạn duyệt, xem tiết chưa có người dạy và gợi ý người dạy thay (người điều phối), và tra quy chế nghỉ."
)
WRITE_REFUSAL = (
    "Trợ lý không tự duyệt, bố trí, gửi hay hủy. Mở luồng của ca ở thanh bên và bấm nút trên thẻ để thực hiện; nút "
    "vẫn dùng được khi trợ lý lỗi."
)

_DATE = re.compile(r"\b(\d{1,2})\s*[/.-]\s*(\d{1,2})(?:\s*[/.-]\s*(\d{2,4}))?\b")
# "lớp 6/2", "lớp 7.1", "tiết 2-3", "phòng 1.2": số đứng sau các từ này là tên lớp/tiết/phòng, không phải ngày
_NOT_DATE_BEFORE = re.compile(r"\b(?:lop|tiet|phong|khoi|so)\s*$")
_REASON = re.compile(r"\b(?:vì|vi|do|lý do|ly do|lí do)\s*[:,]?\s*(.+)$", re.IGNORECASE)
_POLICY_WORDS = ("quy dinh", "quy che", "bao nhieu", "can gi", "co duoc", "the nao", "ai duyet", "giay kham", "giay to",
                 "toi da", "xin mien", "duoc nghi", "phai lam gi", "ai sap xep", "ai bo tri")  # fmt: skip
_WRITE_WORDS = ("duyet giup", "duyet don", "bo tri giup", "phan cong giup", "huy don", "huy giup", "gui giup", "xoa don",
                "thu hoi", "uy quyen cho")  # fmt: skip
_DRAFT_WORDS = ("xin nghi", "muon nghi", "can nghi", "nghi om", "nghi phep", "nghi viec rieng", "xin phep nghi",
                "tao don", "soan don", "lam don")  # fmt: skip
_MY_PERIODS = ("day thay", "duoc bo tri", "tiet thay", "lich day thay")
_SUGGEST_WORDS = ("goi y nguoi", "goi y day thay", "de xuat nguoi", "ai day thay duoc", "ai co the day thay",
                  "xep ai day thay", "nen xep ai", "nen de ai", "ai trong tiet")  # fmt: skip
_WHY = ("vi sao", "tai sao", "ly do", "sao lai", "sao toi", "sao co", "sao thay", "sao ma", "giai trinh")
_ASSIGNED_WORDS = ("phan cong", "bo tri", "xep toi", "xep co", "xep thay", "day thay")
_SUMMARY_WORDS = ("day thay bao nhieu", "day thay may", "bao nhieu tiet day thay", "may tiet day thay", "so tiet day thay",
                  "tiet day thay cua", "so voi to", "so voi dong nghiep", "toi day thay nhieu", "day thay nhieu hon")  # fmt: skip
_TITLES = ("dong nghiep", "co", "thay", "anh", "chi", "ban", "gv", "ong", "ba")
_NAME_STOP = frozenset("da dang duoc bi co bao may day thay nhieu khong la sao vi tai ngay tiet so phai thi hay cho ve "
                       "o trong tu den roi nay kia".split())  # fmt: skip
# Theo vai trò: đơn chờ chính mình duyệt; tiết chưa có người dạy; việc trong ngày (tool tự xét vai trò người hỏi)
_APPROVE_WORDS = ("can toi duyet", "cho toi duyet", "toi can duyet", "toi phai duyet", "can duyet", "cho duyet",
                  "phai duyet", "de duyet", "phe duyet", "can toi ky", "cho toi ky")  # fmt: skip
_UNASSIGNED_WORDS = ("chua co nguoi", "chua bo tri", "chua ai day", "chua co ai", "tiet trong", "thieu nguoi day",
                     "chua phan cong", "thieu giao vien", "thieu nguoi", "chua co giao vien", "con trong tiet",
                     "chua ai nhan")  # fmt: skip
_OVERVIEW_WORDS = ("hom nay", "viec cua toi", "phai lam nhung gi", "lam nhung gi", "viec hom nay", "can lam gi", "co viec gi", "co don nao", "don nao moi",
                   "lich hom nay", "co gi moi")  # fmt: skip
_HANDOVER_WORDS = ("day gi", "day bai nao", "bai gi", "ban giao", "giao an", "day nhung gi", "day noi dung gi")
_PERIOD_NO = re.compile(r"\btiet\s*(\d{1,2})\b")
_CLASS_NAME = re.compile(r"\blop\s*(\d{1,2}(?:[a-z]\d?|\s*/\s*\d+)?)\b")
_TOMORROW = re.compile(r"\bmai\b")
_ME = re.compile(r"\btoi\b(?!\s+da\b)")
_MY_CASES = ("don cua toi", "don nghi cua toi", "trang thai don", "da duyet chua", "don toi", "xem don", "cac don")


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


def draft_args(query: str, today: date | None = None) -> dict:
    dates = parse_dates(query, today)
    m = _REASON.search(query)
    args: dict = {"leave_type": query, "urgent": any(w in fold(query) for w in ("dot xuat", "gap", "khan cap"))}
    if dates:
        args["date_from"] = dates[0].isoformat()
        args["date_to"] = (dates[1] if len(dates) > 1 else dates[0]).isoformat()
    if m:
        args["reason"] = m.group(1).strip(" .")
    return args


_BALANCE_WORDS = (
    "so du",
    "con bao nhieu ngay phep",
    "con may ngay phep",
    "con bao nhieu ngay nghi",
    "con may ngay nghi",
    "het phep",
)
_CASE_ID = re.compile(r"\bm[ãa]\s+(?:đơn\s+|don\s+)?[:#]?\s*([A-Za-z0-9][\w-]{3,63})\b", re.IGNORECASE)  # "mã abc-123"
_DAYS_WORDS = ("bao nhieu ngay lam viec", "may ngay lam viec", "dem ngay")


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


def _explain_args(query: str) -> dict:
    args: dict = {}
    if m := _CASE_ID.search(query):
        args["case_id"] = m.group(1)
    if days := parse_dates(query):
        args["day"] = days[0].isoformat()
    if m := re.search(r"\btiet\s+(\d{1,2})\b", fold(query)):
        args["period"] = int(m.group(1))
    if name := other_person(query):
        args["teacher_name"] = name
    return args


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


_WHO_IS_ABSENT = re.compile(r"\b(?:ai|nhung ai|co ai|giao vien nao|nguoi nao)\s+(?:xin\s+|se\s+|dang\s+|duoc\s+)?(?:nghi|vang)\b")
_WEEK_WORDS = (("tuan nay", "this"), ("tuan sau", "next"), ("tuan toi", "next"), ("tuan truoc", "previous"))


def absence_args(query: str) -> dict | None:
    """Tham số cho `absences_in_range` khi câu hỏi "ai nghỉ" kèm ngày hoặc tuần; không phải thì None.

    Có ngày cụ thể ("thứ 2 tuần sau", "23/11", "hôm nay") thì dùng khoảng ngày đó; chỉ có "tuần này/sau/trước" thì để tool
    tự tính tuần (thứ 2 đến chủ nhật)."""
    f = fold(query)
    if not _WHO_IS_ABSENT.search(f):
        return None
    if days := parse_dates(query):
        return {"date_from": min(days).isoformat(), "date_to": max(days).isoformat()}
    return next(({"week": week} for word, week in _WEEK_WORDS if word in f), None)


_SUBMIT = re.compile(r"\b(?:gui|nop)\s+(?:giup\s+(?:toi\s+|minh\s+)?)?(?:cai\s+|lai\s+)?don\b|\bgui\s+duyet\b")
# Phủ định đứng trước động từ gửi/nộp, trong CÙNG mệnh đề. So trên chữ CÓ dấu: "dung" không dấu lẫn với "đúng"/"dùng"
# ("Đúng, gửi đơn đi"), nên "dung" chỉ tính là "đừng" khi cả câu viết không dấu ("dung gui don")
_NEGATIONS = frozenset({"không", "đừng", "chưa", "khỏi", "thôi", "ko", "hông", "hủy", "huỷ", "khoan"})
_NEGATIONS_FOLDED = frozenset({"khong", "chua", "khoi", "thoi", "ko", "huy"})
_NEGATIONS_ASCII_ONLY = frozenset({"dung"})
_CLAUSE_SPLIT = re.compile(r"[,;.!\n]+|\bnhưng\b")
_NOT_NEGATION = re.compile(r"\bkhông (?:sao|có gì)\b")  # "Không sao, gửi đơn giúp tôi"
# Phủ định đứng SAU động từ: "gửi đơn làm gì", "gửi đơn nữa làm gì", "..., không cần nữa". Phải chiếm TRỌN phần đuôi
# (chỉ thêm tân ngữ phía trước, "nữa/đâu" phía sau): "gửi đơn đi, khỏi cần hỏi lại" là phủ định việc hỏi lại, không phải gửi
_AFTER_NEGATION = re.compile(r"^(?:(?:cai|lai|don|nua) )*(?:lam gi|(?:khoi|khong) can(?: phai)?)(?: nua| dau)*$")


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


BLOCKED_TEXT = "Đã hủy theo lựa chọn của bạn, chưa gửi gì cho ai."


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


def decide(query: str) -> AgentDecision:
    if (refusal := write_refusal(query)) is not None:
        return refusal
    from src.services.datachange import looks_like_change

    if looks_like_change(query):  # quản trị: "Từ 14/12, Toán lớp 6A chuyển cho ..." -> xem trước thay đổi (chỉ đọc)
        return AgentDecision(
            thought="sửa dữ liệu trường", action="tool", tool_name="propose_data_change", tool_args={"text": query}
        )
    f = fold(query)
    is_question = "?" in query or _has(f, _POLICY_WORDS)
    if _has(f, _BALANCE_WORDS):
        days = parse_dates(query)
        args: dict = {"leave_type": query}
        if days:
            args |= {"date_from": days[0].isoformat(), "date_to": days[-1].isoformat()}
        return AgentDecision(thought="số dư phép", action="tool", tool_name="check_leave_balance", tool_args=args)
    if _has(f, _APPROVE_WORDS) and not re.search(r"\b(?:da|duoc|ai) duyet\b", f):  # "phai duyet" chứa "ai duyet": so cả từ
        return AgentDecision(thought="đơn chờ duyệt", action="tool", tool_name="cases_to_approve", tool_args={})
    if (args := absence_args(query)) is not None:  # "ai nghỉ tuần này": một lần gọi cho cả khoảng ngày
        return AgentDecision(thought="ai nghỉ", action="tool", tool_name="absences_in_range", tool_args=args)
    if _has(f, _WHY) and _has(f, _ASSIGNED_WORDS) and not _has(f, ("tu choi", "xin mien", "co duoc", "khong duoc")) and not _has(f, _DRAFT_WORDS):
        return AgentDecision(  # giải trình công bằng: vì sao một tiết được bố trí cho người này (chỉ đọc)
            thought="giải trình phân công", action="tool", tool_name="explain_assignment", tool_args=_explain_args(query)
        )
    if _asks_substitute_count(f):
        name = other_person(query)  # có nhắc người khác: tool sẽ từ chối, không trả số của đồng nghiệp
        return AgentDecision(
            thought="số tiết dạy thay", action="tool", tool_name="my_substitute_summary",
            tool_args={"teacher_name": name} if name else {},
        )  # fmt: skip
    if _has(f, _HANDOVER_WORDS):  # xem ghi chú bàn giao bài dạy của một tiết (chỉ đọc)
        args = {}
        if m := _PERIOD_NO.search(f):
            args["period"] = int(m.group(1))
        if m := _CLASS_NAME.search(f):
            args["class_name"] = m.group(1).replace(" ", "")
        if days := parse_dates(query):
            args["day"] = days[0].isoformat()
        elif _TOMORROW.search(f):
            args["day"] = (clock.today() + timedelta(days=1)).isoformat()
        return AgentDecision(thought="ghi chú bàn giao", action="tool", tool_name="get_handover_note", tool_args=args)
    if _has(f, _UNASSIGNED_WORDS) and not _has(f, _DRAFT_WORDS):  # tiết chưa có người dạy: gợi ý cho người điều phối
        return AgentDecision(thought="tiết chưa có người", action="tool", tool_name="suggest_substitutes", tool_args={})
    if _has(f, _OVERVIEW_WORDS) and not _has(f, _DRAFT_WORDS) and not _CASE_ID.search(query):
        days = parse_dates(query)
        day = days[0] if days else (clock.today() + timedelta(days=1) if _TOMORROW.search(f) else None)
        return AgentDecision(
            thought="việc trong ngày", action="tool", tool_name="my_work_overview",
            tool_args={"day": day.isoformat()} if day else {},
        )  # fmt: skip
    if _has(f, _SUGGEST_WORDS):  # tổ trưởng hỏi gợi ý người thay (chỉ đọc; chốt bằng nút trên thẻ)
        args = {"case_id": m.group(1)} if (m := _CASE_ID.search(query)) else {}
        return AgentDecision(thought="gợi ý người thay", action="tool", tool_name="suggest_substitutes", tool_args=args)
    if m := _CASE_ID.search(query):
        return AgentDecision(
            thought="một đơn", action="tool", tool_name="get_case_status", tool_args={"case_id": m.group(1)}
        )
    if _has(f, _DRAFT_WORDS) and (parse_dates(query) or not is_question):
        return AgentDecision(
            thought="soạn nháp", action="tool", tool_name="draft_leave_request", tool_args=draft_args(query)
        )
    mine = bool(_ME.search(f))  # "tôi" nhưng không phải "tối đa"
    if _has(f, _MY_PERIODS) and mine and not _has(f, ("co duoc", "tu choi", "xin mien")):
        days = parse_dates(query)
        day = days[0] if days else (clock.today() + timedelta(days=1) if _TOMORROW.search(f) else None)
        if day is not None:  # hỏi MỘT ngày ("mai tôi có dạy thay không"): trả lời đúng ngày đó, không liệt kê mọi tiết
            return AgentDecision(
                thought="việc trong ngày", action="tool", tool_name="my_work_overview", tool_args={"day": day.isoformat()}
            )
        return AgentDecision(
            thought="tiết dạy thay", action="tool", tool_name="list_my_substitute_periods", tool_args={}
        )
    if _has(f, _DAYS_WORDS) and parse_dates(query):
        days = parse_dates(query)
        return AgentDecision(
            thought="đếm ngày",
            action="tool",
            tool_name="count_working_days",
            tool_args={"date_from": days[0].isoformat(), "date_to": days[-1].isoformat()},
        )
    if is_question and not _has(f, _MY_CASES):
        return AgentDecision(
            thought="tra quy chế", action="tool", tool_name="lookup_policy", tool_args={"question": query}
        )
    if _has(f, _MY_PERIODS):
        return AgentDecision(
            thought="tiết dạy thay", action="tool", tool_name="list_my_substitute_periods", tool_args={}
        )
    if _has(f, _MY_CASES) or "don" in f.split():
        return AgentDecision(thought="đơn của tôi", action="tool", tool_name="list_my_cases", tool_args={})
    return AgentDecision(thought="chào", action="final", enough_data=True, final_answer=HELP)


_THIS_CASE = re.compile(r"\b(?:ca|don|luong|ho so|phuong an)\s+(?:nghi\s+)?nay\b")


def open_case_route(query: str, viewing: dict | None) -> AgentDecision | None:
    """Người dùng đang mở luồng của một ca và nói "ca này", "đơn này": tra đúng ca đó, không hỏi lại mã ca.

    `viewing` do server dựng sau khi kiểm tra quyền xem (src/api/routes.py). Soạn đơn mới ("xin nghỉ ...") không đi đường
    này; yêu cầu ghi đã bị `write_refusal` chặn trước."""
    case_id = (viewing or {}).get("case_id")
    f = fold(query)
    if not case_id or not _THIS_CASE.search(f) or _has(f, _DRAFT_WORDS):
        return None
    return AgentDecision(thought="ca đang mở", action="tool", tool_name="get_case_status", tool_args={"case_id": case_id})


async def offline_reason(state: AgentState) -> AgentDecision:
    trace = state.get("tool_trace", [])
    if not trace:
        query = state.get("query", "")
        if (route := submit_route(query, state.get("viewing"))) is not None:
            return route
        if write_refusal(query) is None and (route := open_case_route(query, state.get("viewing"))) is not None:
            return route
        return decide(query)
    last = trace[-1]
    return AgentDecision(thought="đủ dữ kiện", action="final", enough_data=True, final_answer=str(last["output"]))


async def offline_generate(state: AgentState, partial: bool = False) -> FinalAnswer:
    trace = state.get("tool_trace", [])
    decision = state.get("last_decision", {}) or {}
    if trace:
        text = "\n".join(BLOCKED_TEXT if t["output"] == "BLOCKED_BY_HUMAN" else str(t["output"]) for t in trace)
    else:
        text = decision.get("final_answer") or HELP
    cites = [c["id"] for c in state.get("citations", [])]
    if cites and not any(f"[{c}]" in text for c in cites):
        text += "\nNguồn: " + ", ".join(f"[{c}]" for c in cites)
    return FinalAnswer(answer=text, confidence=0.7 if trace else 0.9, used_tools=[t["tool"] for t in trace])
