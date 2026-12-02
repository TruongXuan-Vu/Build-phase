"""Trợ lý chạy KHÔNG cần LLM (mock-first): chọn tool bằng luật từ khóa tiếng Việt, viết câu trả lời từ kết quả tool.

Dùng khi chưa có OPENAI_API_KEY (graph tự chọn), và cho eval offline (T-013) để kết quả tất định. Chỉ hiểu các ý định
chính: soạn đơn nghỉ (cả ngày tương đối "thứ 2 tuần sau"), xem đơn của tôi, xem tiết dạy thay của tôi, số tiết dạy thay
của tôi so với tổ, vì sao tôi được bố trí một tiết, gợi ý người thay (người điều phối), xem ghi chú bàn giao bài dạy
của một tiết, hỏi quy chế, gửi đơn nháp (hỏi xác nhận trước khi gửi). Yêu cầu GHI khác ("duyệt giúp", "bố trí giúp")
được trả lời là phải bấm nút trên thẻ; câu khác thì hướng dẫn những gì trợ lý làm được.

Luật gửi đơn, từ chối ghi và số liệu đồng nghiệp chạy cả khi có LLM nên nằm ở `src/agents/guards.py`, không ở đây.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

from src.agents import guards
from src.agents.guards import (
    _ASSIGNED_WORDS,
    _CASE_ID,
    _DRAFT_WORDS,
    _ME,
    _POLICY_WORDS,
    _WHY,
    _asks_substitute_count,
    _has,
    other_person,
    parse_dates,
)
from src.agents.state import AgentState
from src.core import clock
from src.models.schemas import AgentDecision, FinalAnswer
from src.services.timetable_import import fold

HELP = (
    'Tôi giúp được: soạn đơn xin nghỉ (ví dụ "xin nghỉ ốm từ 23/11 đến 24/11 vì sốt"), xem đơn của bạn, xem các tiết '
    "bạn được bố trí dạy thay, xem số tiết dạy thay của bạn so với tổ, giải thích vì sao bạn được bố trí một tiết, xem việc hôm nay theo vai trò, "
    "xem ai nghỉ trong tuần, xem đơn chờ bạn duyệt, xem tiết chưa có người dạy và gợi ý người dạy thay (người điều phối), và tra quy chế nghỉ."
)

_REASON = re.compile(r"\b(?:vì|vi|do|lý do|ly do|lí do)\s*[:,]?\s*(.+)$", re.IGNORECASE)
_MY_PERIODS = ("day thay", "duoc bo tri", "tiet thay", "lich day thay")
_SUGGEST_WORDS = ("goi y nguoi", "goi y day thay", "de xuat nguoi", "ai day thay duoc", "ai co the day thay",
                  "xep ai day thay", "nen xep ai", "nen de ai", "ai trong tiet")  # fmt: skip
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
_MY_CASES = ("don cua toi", "don nghi cua toi", "trang thai don", "da duyet chua", "don toi", "xem don", "cac don")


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
_DAYS_WORDS = ("bao nhieu ngay lam viec", "may ngay lam viec", "dem ngay")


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


BLOCKED_TEXT = "Đã hủy theo lựa chọn của bạn, chưa gửi gì cho ai."


def decide(query: str) -> AgentDecision:
    if (refusal := guards.write_refusal(query)) is not None:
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
        if (route := guards.submit_route(query, state.get("viewing"))) is not None:
            return route
        if guards.write_refusal(query) is None and (route := open_case_route(query, state.get("viewing"))) is not None:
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
