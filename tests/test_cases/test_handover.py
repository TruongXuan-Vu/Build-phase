"""Bàn giao bài dạy từ giáo án (hướng B): bản nháp không ghi gì, nút xác nhận có `version`, phân quyền xem/ghi, thẻ,
audit không chứa nội dung, công cụ chỉ đọc. Giáo án trong test đều TỔNG HỢP; LLM luôn là bộ tách giả (không gọi API)."""

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.agents.tools import TOOL_REGISTRY
from src.core.errors import VersionConflict
from src.db.models import AuditLog, LessonHandover
from src.services import handover as hv
from tests.test_cases.conftest import FRI
from tests.test_cases.test_agent_tools import ctx_for

API = "/api/v1/cases"
SLOTS = [
    ("u-teacher", "6A", "Toán", 1, 1),  # T2 23/11 tiết 1
    ("u-teacher", "7A", "Toán", 1, 3),  # T2 23/11 tiết 3
    ("u-teacher", "6A", "Toán", 3, 2),  # T4 25/11 tiết 2
]
PLAN = """Tiết 1 lớp 6A: Bài 5 Phương trình bậc nhất
Nội dung: ôn cách giải, làm ví dụ 1-3
Bài tập: bài 1, 2 trang 12
Lưu ý: tiết sau kiểm tra 15 phút
Tiết 3 lớp 7A: Bài 7 Tính chất hai tam giác
Tiết 2 ngày 25/11 lớp 6A: Ôn tập chương 1
Nhờ cô nhắc cả lớp mang thước kẻ"""
SECRET = "Bài 5 Phương trình bậc nhất"  # chuỗi giáo án không được xuất hiện trong audit


def code(r):
    return r.json()["error"]["code"]


@pytest_asyncio.fixture
async def approved(flow, timetable, set_today):
    """Ca của u-teacher đã duyệt, 3 tiết (a, b, c), hôm nay 20/11 nên chưa tiết nào diễn ra. u-teacher3 dạy thay a,
    u-teacher2 dạy thay b và c."""
    timetable(SLOTS)
    set_today("2026-11-20")
    case = await flow.to_awaiting_substitute(date_to=FRI)
    a, b, c = (p["id"] for p in (await flow.get(case))["periods"])
    case = await flow.get(case)
    case = await flow.assign_periods(
        case,
        [
            {"period_id": a, "teacher_id": "u-teacher3"},
            {"period_id": b, "teacher_id": "u-teacher2"},
            {"period_id": c, "teacher_id": "u-teacher2"},
        ],
    )
    return case, a, b, c


def fake_extractor(notes, unassigned=()):
    """Bộ tách giả: trả đúng schema LLMHandover (khóa p1, p2, p3 theo thứ tự tiết)."""

    def extract(text, catalog):
        return hv.LLMHandover(notes=[hv.LLMNote(**n) for n in notes], unassigned=list(unassigned))

    return extract


@pytest.fixture
def llm_on(monkeypatch):
    """Bật chế độ LLM và thay bộ tách bằng hàm giả; trả hàm `use(notes, unassigned)`."""
    from src.services import llm

    monkeypatch.setattr(llm, "llm_enabled", lambda: True)

    def use(notes, unassigned=()):
        monkeypatch.setattr(hv, "llm_extract", fake_extractor(notes, unassigned))

    return use


@pytest.fixture
def llm_off(monkeypatch):
    from src.services import llm

    monkeypatch.setattr(llm, "llm_enabled", lambda: False)


async def draft(client, auth, case, text=PLAN, who="u-teacher"):
    return await client.post(f"{API}/{case['id']}/handover/draft", json={"text": text}, headers=auth(who))


def rows(engine):
    with Session(engine) as s:
        return list(s.scalars(select(LessonHandover)))


def card_action(card, action_id):
    return next(a for a in card["actions"] if a["id"] == action_id)


NOTES_LLM = [
    {"period_key": "p1", "lesson_title": SECRET, "content": "Ôn cách giải", "homework": "Bài 1, 2 trang 12", "remarks": "Kiểm tra 15 phút"},
    {"period_key": "p2", "lesson_title": "Bài 7 Tính chất hai tam giác"},
]  # fmt: skip


# ---------- bản nháp: không ghi gì ----------


async def test_draft_writes_nothing_and_returns_a_confirm_button_with_versions(client, auth, engine, approved, llm_on):
    case, a, b, _c = approved
    llm_on(NOTES_LLM, ["Nhờ cô nhắc cả lớp mang thước kẻ"])
    r = await draft(client, auth, case)
    assert r.status_code == 200, r.text
    card = r.json()
    assert card["type"] == "handover_draft" and card["badge"]["label"] == "Bản nháp"
    assert rows(engine) == []  # chưa lưu gì
    with Session(engine) as s:
        assert not any(x.action == hv.AUDIT_SAVE for x in s.scalars(select(AuditLog)))
    titles = [blk["title"] for blk in card["blocks"] if blk["type"] == "facts"]
    # lớp, môn, tiết, ngày trong tiêu đề lấy từ DB
    assert titles == ["Tiết 1 ngày 23/11 lớp 6A · Toán", "Tiết 3 ngày 23/11 lớp 7A · Toán"]
    unassigned = next(blk for blk in card["blocks"] if blk["type"] == "impact_notes" and "Chưa gán" in (blk["title"] or ""))
    assert [i["text"] for i in unassigned["items"]] == ["Nhờ cô nhắc cả lớp mang thước kẻ"]
    confirm = card_action(card, "confirm_handover")
    assert confirm["disabled_reason"] is None and confirm["confirm"]["irreversible"] is False
    assert [(n["period_id"], n["version"]) for n in confirm["body_template"]["notes"]] == [(a, 0), (b, 0)]
    assert confirm["body_template"]["source"] == "llm"


async def test_confirm_button_saves_then_everything_is_versioned_and_audited_without_content(
    client, auth, engine, approved, llm_on
):
    case, a, b, _c = approved
    llm_on(NOTES_LLM)
    card = (await draft(client, auth, case)).json()
    body = card_action(card, "confirm_handover")["body_template"]
    r = await client.post(f"{API}/{case['id']}/handover", json=body, headers=auth("u-teacher"))
    assert r.status_code == 200, r.text
    saved = {n["period_id"]: n for n in r.json()}
    assert saved[a]["version"] == 1 and saved[a]["lesson_title"] == SECRET and saved[a]["source"] == "llm"
    assert (saved[a]["date"], saved[a]["period"], saved[a]["class_id"], saved[a]["subject"]) == ("2026-11-23", 1, "6A", "Toán")
    # audit: một dòng, có id tiết, KHÔNG có chữ nào của giáo án
    with Session(engine) as s:
        [entry] = [x for x in s.scalars(select(AuditLog)) if x.action == hv.AUDIT_SAVE]
        assert entry.actor_id == "u-teacher" and entry.case_id == case["id"]
        assert {p["period_id"] for p in entry.tool_result["periods"]} == {a, b}
        assert SECRET not in str(entry.tool_result) and "Ôn cách giải" not in str(entry.tool_result)
    audit = await flow_audit(client, auth, case)
    assert SECRET not in str(audit)
    # bấm lại đúng nút cũ (version 0) khi ghi chú đã có thì lệch version, không ghi đè
    again = await client.post(f"{API}/{case['id']}/handover", json=body, headers=auth("u-teacher"))
    assert again.status_code == 409 and code(again) == "version_conflict"


async def flow_audit(client, auth, case):
    r = await client.get(f"{API}/{case['id']}/audit", headers=auth("u-principal"))
    assert r.status_code == 200
    return r.json()


async def test_one_bad_item_saves_nothing(client, auth, engine, approved):
    case, a, _b, _c = approved
    notes = [{"period_id": a, "lesson_title": "Bài 1", "version": 0}, {"period_id": "khong-co", "lesson_title": "X"}]
    r = await client.post(f"{API}/{case['id']}/handover", json={"notes": notes}, headers=auth("u-teacher"))
    assert r.status_code == 400 and code(r) == "validation_failed"
    assert rows(engine) == []


async def test_empty_note_is_rejected(client, auth, approved):
    case, a, *_ = approved
    r = await client.patch(f"{API}/{case['id']}/handover/{a}", json={"version": 0, "lesson_title": "  "}, headers=auth("u-teacher"))
    assert r.status_code == 400


# ---------- không có LLM / LLM lỗi / LLM bịa ----------


def notes_text(card):
    return [i["text"] for blk in card["blocks"] if blk["type"] == "impact_notes" for i in blk["items"]]


async def test_without_llm_the_draft_is_empty_and_asks_for_manual_entry(client, auth, engine, approved, llm_off):
    case, *_ = approved
    r = await draft(client, auth, case)
    assert r.status_code == 200
    card = r.json()
    assert card["actions"] == []  # không có gì để lưu: người nghỉ nhập tay ở thẻ Ghi chú bàn giao
    assert hv.MANUAL_NO_LLM in notes_text(card)
    assert rows(engine) == []


async def test_unparseable_text_leaves_manual_entry_and_no_save_button(client, auth, approved, llm_off):
    case, *_ = approved
    card = (await draft(client, auth, case, text="Cô dặn các em chăm chỉ nhé")).json()
    assert card["actions"] == []
    texts = [i["text"] for blk in card["blocks"] if blk["type"] == "impact_notes" for i in blk["items"]]
    assert any("nhập tay" in t for t in texts) and "Cô dặn các em chăm chỉ nhé" in texts


async def test_llm_failure_asks_for_manual_entry_instead_of_failing(client, auth, engine, approved, monkeypatch):
    from src.services import llm

    monkeypatch.setattr(llm, "llm_enabled", lambda: True)

    def boom(text, catalog):
        raise RuntimeError("hết hạn mức")

    monkeypatch.setattr(hv, "llm_extract", boom)
    case, *_ = approved
    r = await draft(client, auth, case)
    assert r.status_code == 200
    card = r.json()
    assert hv.MANUAL_LLM_FAILED in notes_text(card) and card["actions"] == []
    assert rows(engine) == []


async def test_invented_period_keys_go_to_unassigned_not_to_a_new_period(client, auth, approved, llm_on):
    case, a, *_ = approved
    llm_on([{"period_key": "p9", "lesson_title": "Bài bịa", "content": "Không có tiết này"}, {"period_key": "p1", "lesson_title": "Bài thật"}])
    card = (await draft(client, auth, case)).json()
    body = card_action(card, "confirm_handover")["body_template"]
    assert [n["period_id"] for n in body["notes"]] == [a]
    text = str(card["blocks"])
    assert "Bài bịa" in text and "Chưa gán tiết" in text


# ---------- quyền ghi ----------


async def test_only_the_requester_can_draft_or_save(client, auth, approved, llm_on):
    case, a, *_ = approved
    llm_on(NOTES_LLM)
    for who in ("u-head", "u-principal", "u-teacher2"):  # điều phối, người duyệt, người thay: xem được ca nhưng không ghi
        r = await draft(client, auth, case, who=who)
        assert r.status_code in (403, 404), (who, r.status_code)
        r = await client.post(f"{API}/{case['id']}/handover", json={"notes": [{"period_id": a, "lesson_title": "X"}]}, headers=auth(who))
        assert r.status_code in (403, 404), (who, r.status_code)
    assert code(await draft(client, auth, case, who="u-head")) == "forbidden"
    assert (await draft(client, auth, case, who="u-teacher-t2")).status_code == 404  # tenant khác
    assert (await client.get(f"{API}/{case['id']}/handover", headers=auth("u-teacher-t2"))).status_code == 404


@pytest.fixture
def sent(flow, new_case, timetable, set_today):
    timetable(SLOTS)
    set_today("2026-11-20")

    async def _send():
        return await flow.submit(await new_case(date_to=FRI))

    return _send


async def _periods(flow, case):
    return (await flow.get(case, "u-teacher"))["periods"]


async def _note(client, auth, case, period, title, version=0):
    return await client.patch(
        f"{API}/{case['id']}/handover/{period['id']}",
        json={"version": version, "lesson_title": title},
        headers=auth("u-teacher"),
    )


async def _titles(client, auth, case, who="u-teacher"):
    r = await client.get(f"{API}/{case['id']}/handover", headers=auth(who))
    return {(n["date"], n["period"]): n["lesson_title"] for n in r.json()} if r.status_code == 200 else r.status_code


async def test_handover_can_be_written_while_waiting_for_approval(client, auth, new_case, flow, sent, llm_off):
    case = await new_case(date_from=FRI, date_to=FRI)
    assert (await draft(client, auth, case)).status_code == 409
    await flow.cancel(case)
    case = await sent()
    first = (await _periods(flow, case))[0]
    assert (await draft(client, auth, case)).status_code == 200
    assert (await _note(client, auth, case, first, "Phân số")).status_code == 200
    case = await flow.decide(case, "u-principal", "approve")
    assert await _titles(client, auth, case) == {(first["date"], first["period"]): "Phân số"}


async def test_notes_survive_request_changes_and_follow_the_lesson(client, auth, flow, sent, llm_off):
    case = await sent()
    rows = await _periods(flow, case)
    first, last = rows[0], rows[-1]
    assert first["date"] != last["date"]
    await _note(client, auth, case, first, "Giữ lại")
    await _note(client, auth, case, last, "Bỏ ngày này")
    case = await flow.decide(case, "u-principal", "request_changes", note="Rút ngắn lại")
    assert (await _note(client, auth, case, first, "Lúc đang sửa", 1)).status_code == 409
    case = await flow.submit(await flow.patch(case, date_to=first["date"]))
    assert {p["date"] for p in await _periods(flow, case)} == {first["date"]}
    assert await _titles(client, auth, case) == {(first["date"], first["period"]): "Giữ lại"}


@pytest.mark.parametrize("end", ["reject", "cancel"])
async def test_a_request_with_notes_can_still_be_rejected_or_cancelled(
    client, auth, flow, sent, llm_off, end
):
    case = await sent()
    await _note(client, auth, case, (await _periods(flow, case))[0], "Phân số")
    if end == "reject":
        case = await flow.decide(case, "u-principal", "reject", note="Không đủ người")
    else:
        await flow.cancel(case)
    assert await _titles(client, auth, case) == {}


async def test_past_periods_cannot_be_written(client, auth, approved, set_today):
    case, a, b, c = approved
    set_today("2026-11-24")  # tiết a và b (23/11) đã qua, c (25/11) còn
    r = await client.patch(f"{API}/{case['id']}/handover/{a}", json={"version": 0, "lesson_title": "Muộn"}, headers=auth("u-teacher"))
    assert r.status_code == 409 and code(r) == "invalid_transition"
    ok = await client.patch(f"{API}/{case['id']}/handover/{c}", json={"version": 0, "lesson_title": "Kịp"}, headers=auth("u-teacher"))
    assert ok.status_code == 200
    set_today("2026-11-26")  # hết tiết
    r = await draft(client, auth, case)
    assert r.status_code == 409


async def test_done_periods_cannot_be_written(client, auth, flow, approved, set_today):
    case, a, *_ = approved
    set_today("2026-11-23")
    case = await flow.done(await flow.get(case), "u-teacher3", period_ids=[a])
    r = await client.patch(f"{API}/{case['id']}/handover/{a}", json={"version": 0, "lesson_title": "Sau khi dạy"}, headers=auth("u-teacher"))
    assert r.status_code == 409


async def test_stale_version_on_edit_is_a_conflict_and_edit_bumps_version(client, auth, approved):
    case, a, *_ = approved
    url = f"{API}/{case['id']}/handover/{a}"
    first = await client.patch(url, json={"version": 0, "lesson_title": "Bài 1", "content": "a"}, headers=auth("u-teacher"))
    assert first.json()[0]["version"] == 1
    second = await client.patch(url, json={"version": 1, "lesson_title": "Bài 1 (sửa)"}, headers=auth("u-teacher"))
    assert second.status_code == 200 and second.json()[0]["version"] == 2 and second.json()[0]["content"] is None
    stale = await client.patch(url, json={"version": 1, "lesson_title": "Ghi đè"}, headers=auth("u-teacher"))
    assert stale.status_code == 409 and code(stale) == "version_conflict"


# ---------- quyền xem ----------


@pytest_asyncio.fixture
async def with_notes(client, auth, approved):
    case, a, b, c = approved
    for pid, title in ((a, "Bài của tiết a"), (b, "Bài của tiết b"), (c, "Bài của tiết c")):
        r = await client.patch(f"{API}/{case['id']}/handover/{pid}", json={"version": 0, "lesson_title": title}, headers=auth("u-teacher"))
        assert r.status_code == 200, r.text
    return approved


def titles(r):
    assert r.status_code == 200, r.text
    return sorted(n["lesson_title"] for n in r.json())


async def test_who_sees_which_notes(client, auth, with_notes):
    case, *_ = with_notes
    url = f"{API}/{case['id']}/handover"
    everything = ["Bài của tiết a", "Bài của tiết b", "Bài của tiết c"]
    assert titles(await client.get(url, headers=auth("u-teacher"))) == everything  # người xin nghỉ
    assert titles(await client.get(url, headers=auth("u-head"))) == everything  # tổ trưởng cùng tổ
    assert titles(await client.get(url, headers=auth("u-principal"))) == everything  # người duyệt
    assert titles(await client.get(url, headers=auth("u-teacher3"))) == ["Bài của tiết a"]  # người thay chỉ tiết của mình
    assert titles(await client.get(url, headers=auth("u-teacher2"))) == ["Bài của tiết b", "Bài của tiết c"]
    for outsider in ("u-teacher-van", "u-head-van", "u-teacher-b"):  # không liên quan tới ca
        assert (await client.get(url, headers=auth(outsider))).status_code == 404, outsider


async def test_a_released_substitute_no_longer_sees_the_note(client, auth, flow, with_notes):
    case, a, *_ = with_notes
    case = await flow.exempt(await flow.get(case), "u-teacher3", period_ids=[a])
    case = await flow.resolve(case, "u-head", "makeup", period_ids=[a])  # chuyển dạy bù: người thay được miễn
    r = await client.get(f"{API}/{case['id']}/handover", headers=auth("u-teacher3"))
    assert r.status_code == 404  # hết là người thay của ca nên không còn thấy


# ---------- thẻ ----------


async def cards(client, auth, case, who):
    r = await client.get(f"{API}/{case['id']}/cards", headers=auth(who))
    assert r.status_code == 200, r.text
    return {c["type"]: c for c in r.json()}


def fact_values(card):
    return [row["value"] for blk in card["blocks"] if blk["type"] == "facts" for row in blk["rows"]]


async def test_substitute_sees_the_title_on_their_own_card_only(client, auth, with_notes):
    case, *_ = with_notes
    mine = (await cards(client, auth, case, "u-teacher3"))["assigned_to_me"]
    assert fact_values(mine).count("Bài của tiết a") == 1
    assert "Bài của tiết b" not in fact_values(mine) and "Bài của tiết c" not in fact_values(mine)
    blk = next(b for b in mine["blocks"] if b["type"] == "facts" and "Bài dạy" in (b["title"] or ""))
    assert blk["title"] == "Bài dạy tiết 1 ngày 23/11 lớp 6A, người nghỉ dặn"
    assert blk["rows"][0]["label"] == "Tên bài (ghi sổ đầu bài)"
    other = (await cards(client, auth, case, "u-teacher2"))["assigned_to_me"]
    assert {"Bài của tiết b", "Bài của tiết c"} <= set(fact_values(other))
    assert "Bài của tiết a" not in fact_values(other)


async def test_requester_card_has_draft_button_and_per_period_edit_buttons(client, auth, approved):
    case, a, b, c = approved
    got = await cards(client, auth, case, "u-teacher")
    handover = card_action(got["own_request"], "handover")
    assert handover["path"] == f"/api/v1/cases/{case['id']}/handover/draft" and handover["disabled_reason"] is None
    assert handover["inputs"][0]["kind"] == "note" and handover["inputs"][0]["required"] is True
    notes_card = got["handover_notes"]
    assert [x["id"] for x in notes_card["actions"]] == [f"handover_edit_{p}" for p in (a, b, c)]
    edit = notes_card["actions"][0]
    assert edit["method"] == "PATCH" and edit["body_template"]["version"] == 0
    assert [i["name"] for i in edit["inputs"]] == ["lesson_title", "content", "homework", "remarks"]
    assert notes_card["badge"]["label"] == "Chưa bàn giao"


async def test_edit_button_carries_current_version_and_values(client, auth, with_notes):
    case, a, *_ = with_notes
    edit = card_action((await cards(client, auth, case, "u-teacher"))["handover_notes"], f"handover_edit_{a}")
    assert edit["body_template"]["version"] == 1
    assert edit["inputs"][0]["default"] == "Bài của tiết a" and edit["label"].startswith("Sửa ghi chú tiết 1 ngày 23/11 lớp 6A")


async def test_coordinator_gets_a_read_only_card_with_notes_and_no_buttons(client, auth, with_notes):
    case, *_ = with_notes
    for who in ("u-head", "u-principal"):
        card = (await cards(client, auth, case, who))["handover_notes"]
        assert card["actions"] == [] and set(fact_values(card)) == {"Bài của tiết a", "Bài của tiết b", "Bài của tiết c"}


async def test_coordinator_sees_no_handover_card_when_nothing_was_written(client, auth, approved):
    case, *_ = approved
    assert "handover_notes" not in await cards(client, auth, case, "u-head")


async def test_handover_button_is_locked_once_every_period_has_passed(client, auth, approved, set_today):
    case, *_ = approved
    set_today("2026-12-01")
    got = await cards(client, auth, case, "u-teacher")
    assert "chưa diễn ra" in card_action(got["own_request"], "handover")["disabled_reason"]
    assert "handover_notes" not in got


async def test_no_handover_button_without_a_timetable(flow, client, auth, set_today):
    set_today("2026-11-20")
    case = await flow.to_awaiting_substitute(date_to=FRI)  # không có thời khóa biểu: một tiết đại diện cả ca
    got = await cards(client, auth, case, "u-teacher")
    assert all(a["id"] != "handover" for a in got["own_request"]["actions"]) and "handover_notes" not in got


async def test_timeline_mentions_the_save_without_content(client, auth, with_notes):
    case, *_ = with_notes
    own = (await cards(client, auth, case, "u-teacher"))["own_request"]
    timeline = next(b for b in own["blocks"] if b["type"] == "timeline")
    assert any("lưu ghi chú bàn giao 1 tiết" in e["text"] for e in timeline["events"])
    assert "Bài của tiết" not in str(timeline)


# ---------- công cụ chỉ đọc ----------


async def test_read_only_tool_answers_what_to_teach(engine, with_notes):
    out = TOOL_REGISTRY["get_handover_note"].run(ctx_for(engine, "u-teacher3"), {"period": 1, "class_name": "6a", "day": "2026-11-23"})
    assert out.ok and "Bài của tiết a" in out.text and "tiết 1 lớp 6A" in out.text
    assert TOOL_REGISTRY["get_handover_note"].read_only


async def test_read_only_tool_respects_scope(engine, with_notes):
    mine = TOOL_REGISTRY["get_handover_note"].run(ctx_for(engine, "u-teacher3"), {})
    assert "Bài của tiết a" in mine.text and "Bài của tiết b" not in mine.text
    # tiết 3 lớp 7A là của u-teacher2, u-teacher3 không thấy ca-tiết đó
    miss = TOOL_REGISTRY["get_handover_note"].run(ctx_for(engine, "u-teacher3"), {"period": 3, "class_name": "7A"})
    assert not miss.ok and "Bài của tiết b" not in miss.text
    nobody = TOOL_REGISTRY["get_handover_note"].run(ctx_for(engine, "u-teacher-van"), {})
    assert not nobody.ok


async def test_tool_says_when_no_note_was_left(engine, approved):
    out = TOOL_REGISTRY["get_handover_note"].run(ctx_for(engine, "u-teacher3"), {"period": 1})
    assert out.ok and "chưa để lại ghi chú" in out.text


# ---------- nút trên thẻ khớp endpoint ----------


def fill_body(action, **values):
    """Điền body_template như frontend (docs/card-schema.md mục 4.1): "{{tên}}" thay bằng giá trị, giá trị khác gửi nguyên."""
    body = {}
    for key, raw in action["body_template"].items():
        if isinstance(raw, str) and raw.startswith("{{") and raw.endswith("}}"):
            body[key] = values.get(raw[2:-2], "Ghi chú thử")
        else:
            body[key] = raw
    return body


async def test_every_handover_button_does_what_the_card_says(client, auth, with_notes, llm_on):
    case, a, *_ = with_notes
    llm_on([{"period_key": "p1", "lesson_title": "Bài 9"}])
    got = await cards(client, auth, case, "u-teacher")
    draft_btn = card_action(got["own_request"], "handover")
    r = await client.request(draft_btn["method"], draft_btn["path"], json=fill_body(draft_btn, text="Tiết 1 lớp 6A: Bài 9"), headers=auth("u-teacher"))
    assert r.status_code == 200 and r.json()["type"] == "handover_draft"
    confirm = card_action(r.json(), "confirm_handover")
    r = await client.request(confirm["method"], confirm["path"], json=confirm["body_template"], headers=auth("u-teacher"))
    assert r.status_code == 200 and r.json()[0]["lesson_title"] == "Bài 9" and r.json()[0]["version"] == 2  # thay ghi chú cũ của tiết a
    assert "sẽ được thay" in confirm["confirm"]["consequence"]
    for action in (await cards(client, auth, case, "u-teacher"))["handover_notes"]["actions"]:
        r = await client.request(action["method"], action["path"], json=fill_body(action, lesson_title="Bài mới"), headers=auth("u-teacher"))
        assert r.status_code == 200, (action["id"], r.text)


async def test_locked_handover_buttons_are_refused_by_the_endpoint(client, auth, approved, set_today, llm_off):
    case, a, *_ = approved
    set_today("2026-12-01")
    btn = card_action((await cards(client, auth, case, "u-teacher"))["own_request"], "handover")
    assert btn["disabled_reason"]
    r = await client.request(btn["method"], btn["path"], json=fill_body(btn), headers=auth("u-teacher"))
    assert r.status_code == 409


async def test_two_saves_from_the_same_version_do_not_overwrite_each_other(engine, approved):
    case, a, _b, _c = approved
    ctx = ctx_for(engine, "u-teacher")

    def save(session, title, version):
        item = hv.NoteInput(period_id=a, lesson_title=title, version=version)
        hv.save_notes(session, ctx.user, case["id"], [item], ctx.cfg, source="manual")
        session.commit()

    with Session(engine) as first:
        save(first, "Bản đầu", 0)
    with Session(engine) as slow, Session(engine) as fast:
        held = slow.scalars(select(LessonHandover)).all()
        assert [n.version for n in held] == [1]
        save(fast, "Người lưu trước", 1)
        with pytest.raises(VersionConflict):
            save(slow, "Người lưu sau", 1)
    with Session(engine) as s:
        assert [(n.lesson_title, n.version) for n in s.scalars(select(LessonHandover))] == [("Người lưu trước", 2)]
