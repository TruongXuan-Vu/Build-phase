"""Bố trí dạy thay THEO TỪNG TIẾT (qua HTTP): sinh tiết từ thời khóa biểu, bố trí một phần, xin miễn từng tiết,
báo xong từng phần, trùng lịch, quyền theo tiết, audit có danh sách tiết."""

import pytest_asyncio

from tests.test_cases.conftest import FRI, MON, TUE

API = "/api/v1/cases"
SAT = "2026-11-28"

# Thời khóa biểu mẫu (tenant t1). weekday: 1 = T2 ... 6 = T7. u-teacher nghỉ T2-T6 thì có 3 tiết cần thay:
# T2 tiết 1 (a), T2 tiết 3 (b), T4 tiết 2 (c). u-teacher2 bận T2 tiết 1 (trùng tiết a).
SLOTS = [
    ("u-teacher", "6A", "Toán", 1, 1),
    ("u-teacher", "7A", "Toán", 1, 3),
    ("u-teacher", "6A", "Toán", 3, 2),
    ("u-teacher2", "8A", "Toán", 1, 1),
]


def code(r):
    return r.json()["error"]["code"]


def put(period_id, teacher):
    return {"period_id": period_id, "teacher_id": teacher}


def states(detail):
    return [p["status"] for p in detail["periods"]]


@pytest_asyncio.fixture
async def three(flow, timetable):
    """Ca của u-teacher đã duyệt (awaiting_substitute) với 3 tiết open: a = T2 tiết 1, b = T2 tiết 3, c = T4 tiết 2."""
    timetable(SLOTS)
    case = await flow.to_awaiting_substitute(date_to=FRI)
    detail = await flow.get(case)
    a, b, c = (p["id"] for p in detail["periods"])
    return detail, a, b, c


# ---------- sinh tiết khi duyệt ----------


async def test_periods_are_generated_from_the_timetable_when_approved(client, auth, flow, three):
    detail, a, b, c = three
    assert detail["state"] == "awaiting_substitute"
    assert [(p["date"], p["period"], p["class_id"], p["subject"], p["status"]) for p in detail["periods"]] == [
        ("2026-11-23", 1, "6A", "Toán", "open"),
        ("2026-11-23", 3, "7A", "Toán", "open"),
        ("2026-11-25", 2, "6A", "Toán", "open"),
    ]
    assert all(p["slot_id"] and p["teacher_id"] is None and p["makeup_date"] is None for p in detail["periods"])
    r = await client.get(f"{API}/{detail['id']}/periods", headers=auth("u-teacher"))
    assert r.status_code == 200 and r.json() == detail["periods"]
    approve = next(x for x in await flow.audit(detail) if x["action"] == "case.approve")
    assert [x["period_id"] for x in approve["tool_result"]["periods"]] == [a, b, c]


async def test_a_submitted_case_has_open_periods_for_the_plan_but_nobody_assigned(flow, new_case, timetable):
    timetable(SLOTS)
    draft = await new_case(date_to=FRI)
    assert (await flow.get(draft, "u-teacher"))["periods"] == []  # nháp: chưa có tiết
    detail = await flow.get(await flow.submit(draft))
    assert len(detail["periods"]) == 3
    assert all(p["status"] == "open" and p["teacher_id"] is None for p in detail["periods"])


async def test_without_a_timetable_one_representative_period_stands_for_the_whole_case(flow):
    case = await flow.to_awaiting_substitute(date_to=FRI)
    [period] = (await flow.get(case))["periods"]
    assert (period["slot_id"], period["period"], period["class_id"], period["status"]) == (None, None, None, "open")
    assert period["date"] == MON  # ngày bắt đầu của ca


async def test_timetable_with_no_lesson_inside_the_leave_also_gets_the_representative_period(flow, timetable):
    timetable(SLOTS)  # chỉ có tiết thứ Hai và thứ Tư; nghỉ đúng thứ Ba
    case = await flow.to_awaiting_substitute(date_from=TUE, date_to=TUE)
    [period] = (await flow.get(case))["periods"]
    assert (period["slot_id"], period["date"]) == (None, TUE)


async def test_saturday_lessons_are_generated_but_sundays_never(flow, timetable):
    timetable([("u-teacher", "9A", "Toán", 6, 2)])
    case = await flow.to_awaiting_substitute(date_from=FRI, date_to="2026-11-29")  # T6 đến Chủ nhật
    [period] = (await flow.get(case))["periods"]
    assert (period["date"], period["period"], period["class_id"]) == (SAT, 2, "9A")


# ---------- bố trí ----------


async def test_partial_assignment_keeps_awaiting_substitute_and_full_assignment_moves_on(flow, three):
    detail, a, b, c = three
    case = await flow.assign_periods(detail, [put(a, "u-teacher-van")])
    assert (case["state"], states(case)) == ("awaiting_substitute", ["assigned", "open", "open"])
    assert [(p["teacher_id"]) for p in case["periods"]] == ["u-teacher-van", None, None]
    case = await flow.assign_periods(case, [put(b, "u-teacher-van"), put(c, "u-teacher2")])
    assert (case["state"], states(case)) == ("substitute_assigned", ["assigned"] * 3)
    assert [p["teacher_id"] for p in case["periods"]] == ["u-teacher-van", "u-teacher-van", "u-teacher2"]
    assert [(s["case_period_id"], s["teacher_id"], s["rank"]) for s in case["substitutes"]] == [
        (a, "u-teacher-van", 1),
        (b, "u-teacher-van", 1),
        (c, "u-teacher2", 1),
    ]  # rank đếm theo từng tiết


async def test_mixed_assignment_and_makeup_in_one_request(flow, three):
    detail, a, b, c = three
    case = await flow.assign_periods(
        detail,
        [
            put(a, "u-teacher-van"),
            {"period_id": b, "makeup_date": "2026-12-01", "note": "Không có người thay"},
            put(c, "u-teacher2"),
        ],
    )
    assert (case["state"], states(case)) == ("substitute_assigned", ["assigned", "makeup", "assigned"])
    assert [p["makeup_date"] for p in case["periods"]] == [None, "2026-12-01", None]
    assert case["periods"][1]["teacher_id"] is None
    last = (await flow.audit(case))[-1]
    assert last["action"] == "case.assign"
    assert [
        (x["period_id"], x["from"], x["to"], x.get("teacher_id"), x.get("makeup_date"))
        for x in last["tool_result"]["periods"]
    ] == [
        (a, "open", "assigned", "u-teacher-van", None),
        (b, "open", "makeup", None, "2026-12-01"),
        (c, "open", "assigned", "u-teacher2", None),
    ]


async def test_all_makeup_via_assignments_is_makeup_pending_and_audited_as_schedule_makeup(flow, three):
    detail, a, b, c = three
    case = await flow.assign_periods(detail, [{"period_id": p} for p in (a, b, c)])
    assert (case["state"], states(case)) == ("makeup_pending", ["makeup"] * 3)
    assert (await flow.audit(case))[-1]["action"] == "case.schedule_makeup"


async def test_legacy_body_with_teacher_id_covers_every_open_period(flow, three):
    detail, *_ = three
    case = await flow.assign(detail, "u-teacher-van")
    assert (case["state"], states(case)) == ("substitute_assigned", ["assigned"] * 3)
    assert {p["teacher_id"] for p in case["periods"]} == {"u-teacher-van"}
    assert (await flow.audit(case))[-1]["tool_result"]["teacher_id"] == "u-teacher-van"


async def test_legacy_body_only_takes_the_periods_still_open(flow, three):
    detail, a, b, c = three
    case = await flow.assign_periods(detail, [put(a, "u-teacher-van")])
    case = await flow.assign(case, "u-teacher2")  # teacher2 bận tiết a, nhưng tiết a đã có người; chỉ b và c còn open
    assert states(case) == ["assigned"] * 3
    assert [p["teacher_id"] for p in case["periods"]] == ["u-teacher-van", "u-teacher2", "u-teacher2"]


async def test_makeup_endpoint_moves_only_the_open_periods(flow, three):
    detail, a, b, c = three
    case = await flow.assign_periods(detail, [put(a, "u-teacher-van")])
    case = await flow.makeup(case, "u-head")
    assert (case["state"], states(case)) == ("substitute_assigned", ["assigned", "makeup", "makeup"])


async def test_assigning_a_period_that_is_not_open_is_409(client, auth, flow, three):
    detail, a, b, c = three
    case = await flow.assign_periods(detail, [put(a, "u-teacher-van")])
    r = await client.post(
        f"{API}/{case['id']}/assignment",
        json={"assignments": [put(a, "u-teacher2")], "version": case["version"]},
        headers=auth("u-head"),
    )
    assert (r.status_code, code(r)) == (409, "invalid_transition")
    assert (await flow.get(case))["version"] == case["version"]


async def test_bad_assignment_bodies_are_400_and_change_nothing(client, auth, flow, three):
    detail, a, b, c = three
    other = await flow.to_awaiting_substitute()  # ca khác: tiết của nó không thuộc ca này
    other_period = (await flow.get(other))["periods"][0]

    async def post(body, who="u-head"):
        r = await client.post(
            f"{API}/{detail['id']}/assignment", json={"version": detail["version"], **body}, headers=auth(who)
        )
        return r.status_code, code(r), r.json()["error"].get("fields")

    assert await post({"assignments": [put("khong-co", "u-teacher-van")]}) == (
        400,
        "validation_failed",
        ["assignments"],
    )
    assert await post({"assignments": [put(other_period["id"], "u-teacher-van")]}) == (
        400,
        "validation_failed",
        ["assignments"],
    )
    assert await post({"assignments": [put(a, "u-teacher-van"), put(a, "u-teacher2")]}) == (
        400,
        "validation_failed",
        ["assignments"],
    )
    assert await post({"assignments": []}) == (400, "validation_failed", ["assignments"])
    assert await post(
        {"assignments": [{"period_id": a, "teacher_id": "u-teacher-van", "makeup_date": "2026-12-01"}]}
    ) == (
        400,
        "validation_failed",
        ["assignments"],
    )
    assert await post({"assignments": [put(a, "u-nobody")]}) == (400, "validation_failed", ["assignments"])
    assert await post({"assignments": [put(a, "u-principal")]}) == (400, "validation_failed", ["assignments"])
    assert await post({"assignments": [put(a, "u-teacher")]}) == (
        400,
        "validation_failed",
        ["assignments"],
    )  # chính chủ đơn
    both = await post({"teacher_id": "u-teacher-van", "assignments": [put(a, "u-teacher-van")]})
    assert both[:2] == (400, "validation_failed") and set(both[2]) == {"teacher_id", "assignments"}
    assert await post({}) == (400, "validation_failed", ["teacher_id"])
    after = await flow.get(detail)
    assert (after["version"], after["state"], states(after)) == (detail["version"], "awaiting_substitute", ["open"] * 3)


# ---------- trùng lịch ----------


async def test_substitute_with_own_lesson_at_that_period_is_refused_400(client, auth, flow, three):
    detail, a, b, c = three  # u-teacher2 đang dạy T2 tiết 1 = tiết a
    r = await client.post(
        f"{API}/{detail['id']}/assignment",
        json={"assignments": [put(a, "u-teacher2")], "version": detail["version"]},
        headers=auth("u-head"),
    )
    assert (r.status_code, code(r), r.json()["error"]["fields"]) == (400, "validation_failed", ["assignments"])
    assert "u-teacher2" in r.json()["error"]["message"] and "tiết 1" in r.json()["error"]["message"]
    # tiết b (T2 tiết 3) thì teacher2 rảnh
    assert states(await flow.assign_periods(detail, [put(b, "u-teacher2")])) == ["open", "assigned", "open"]


async def test_the_legacy_body_is_also_checked_for_clashes(client, auth, flow, three):
    detail, *_ = three
    r = await client.post(
        f"{API}/{detail['id']}/assignment",
        json={"teacher_id": "u-teacher2", "version": detail["version"]},
        headers=auth("u-head"),
    )
    assert (r.status_code, r.json()["error"]["fields"]) == (400, ["assignments"])
    assert (await flow.get(detail))["state"] == "awaiting_substitute"


async def test_substitute_already_covering_another_case_at_the_same_date_and_period_is_refused(
    client, auth, flow, timetable, three
):
    detail, a, b, c = three
    case = await flow.assign_periods(detail, [put(a, "u-teacher-van")])  # van dạy thay T2 tiết 1 ngày 23/11
    timetable([("u-teacher3", "6C", "Toán", 1, 1)])  # người nghỉ khác cũng có tiết đúng T2 tiết 1
    other = await flow.to_awaiting_substitute(owner="u-teacher3", date_to=FRI)
    [slot] = (await flow.get(other))["periods"]
    r = await client.post(
        f"{API}/{other['id']}/assignment",
        json={"assignments": [put(slot["id"], "u-teacher-van")], "version": other["version"]},
        headers=auth("u-head"),
    )
    assert (r.status_code, r.json()["error"]["fields"]) == (400, ["assignments"])
    assert "dạy thay một tiết khác" in r.json()["error"]["message"]
    # xin miễn rồi được đổi người thì van rảnh lại cho tiết kia
    case = await flow.exempt(case, "u-teacher-van")
    assert (await flow.resolve(case, "u-head", "makeup"))["state"] == "awaiting_substitute"
    ok = await flow.assign_periods(other, [put(slot["id"], "u-teacher-van")], who="u-head")
    assert states(ok) == ["assigned"]


async def test_one_request_cannot_double_book_a_teacher_in_the_same_period(client, auth, flow, timetable):
    # hai lớp cùng tiết T2 tiết 1 của một người nghỉ: một người thay không dạy được cả hai trong cùng một yêu cầu
    timetable([("u-teacher", "6A", "Toán", 1, 1), ("u-teacher", "6B", "Toán", 1, 1)])
    case = await flow.to_awaiting_substitute(date_to=MON)
    p1, p2 = (p["id"] for p in (await flow.get(case))["periods"])
    r = await client.post(
        f"{API}/{case['id']}/assignment",
        json={"assignments": [put(p1, "u-teacher-van"), put(p2, "u-teacher-van")], "version": case["version"]},
        headers=auth("u-head"),
    )
    assert (r.status_code, r.json()["error"]["fields"]) == (400, ["assignments"])
    assert "hai tiết cùng lúc" in r.json()["error"]["message"]
    ok = await flow.assign_periods(
        case, [put(p1, "u-teacher-van"), put(p2, "u-teacher2")]
    )  # hai người khác nhau thì được
    assert ok is not None


# ---------- báo xong từng phần ----------


async def test_report_done_per_period_completes_the_case_when_all_are_done(flow, three):
    detail, a, b, c = three
    case = await flow.assign(detail, "u-teacher-van")
    case = await flow.done(case, "u-teacher-van", period_ids=[a])
    assert (case["state"], states(case)) == ("substitute_assigned", ["done", "assigned", "assigned"])
    case = await flow.done(case, "u-teacher-van", period_ids=[b])
    assert states(case) == ["done", "done", "assigned"] and case["state"] == "substitute_assigned"
    case = await flow.done(case, "u-teacher-van")  # bỏ trống = mọi tiết hợp lệ còn lại của người gọi
    assert (case["state"], states(case)) == ("completed", ["done"] * 3)
    assert [s["status"] for s in case["substitutes"]] == ["done"] * 3
    await flow.done(case, "u-teacher-van", expect=409)  # đã xong, trạng thái cuối


async def test_report_done_without_period_ids_only_touches_the_callers_own_periods(flow, three):
    detail, a, b, c = three
    case = await flow.assign_periods(detail, [put(a, "u-teacher-van"), put(b, "u-teacher-van"), put(c, "u-teacher2")])
    case = await flow.done(case, "u-teacher-van")
    assert states(case) == ["done", "done", "assigned"]
    assert case["state"] == "substitute_assigned"
    case = await flow.done(case, "u-teacher2")
    assert case["state"] == "completed"


async def test_a_substitute_cannot_act_on_someone_elses_period_403(flow, three):
    detail, a, b, c = three
    case = await flow.assign_periods(detail, [put(a, "u-teacher-van"), put(b, "u-teacher2"), put(c, "u-teacher2")])
    await flow.done(case, "u-teacher-van", period_ids=[b], expect=403)  # tiết b của teacher2
    await flow.done(case, "u-teacher-van", period_ids=[a, b], expect=403)  # một tiết sai là cả yêu cầu thất bại
    await flow.exempt(case, "u-teacher-van", period_ids=[c], expect=403)
    await flow.done(case, "u-head", expect=403)  # điều phối không báo xong thay người thay
    await flow.done(case, "u-teacher", expect=403)
    after = await flow.get(case)
    assert (after["version"], states(after)) == (case["version"], ["assigned"] * 3)


async def test_unknown_period_id_in_period_ids_is_400(client, auth, flow, three):
    detail, *_ = three
    case = await flow.assign(detail, "u-teacher-van")
    for path, extra in (("/report-done", {}), ("/exemption", {"reason": "x"})):
        r = await client.post(
            f"{API}/{case['id']}{path}",
            json={"period_ids": ["khong-co"], "version": case["version"], **extra},
            headers=auth("u-teacher-van"),
        )
        assert (r.status_code, r.json()["error"]["fields"]) == (400, ["period_ids"]), path


# ---------- xin miễn từng tiết ----------


async def test_exemption_of_one_period_only_changes_that_period(flow, three):
    detail, a, b, c = three
    case = await flow.assign(detail, "u-teacher-van")
    case = await flow.exempt(case, "u-teacher-van", reason="Họp phụ huynh", period_ids=[b])
    assert (case["state"], states(case)) == ("exemption_requested", ["assigned", "exemption_requested", "assigned"])
    assert [p["exemption_reason"] for p in case["periods"]] == [None, "Họp phụ huynh", None]
    case = await flow.done(case, "u-teacher-van")  # chỉ hai tiết còn assigned được báo xong
    assert (case["state"], states(case)) == ("exemption_requested", ["done", "exemption_requested", "done"])
    await flow.exempt(case, "u-teacher-van", expect=409)  # không còn tiết nào đang assigned để xin miễn
    await flow.done(case, "u-teacher-van", expect=409)


async def test_exemption_without_period_ids_covers_all_the_callers_assigned_periods(flow, three):
    detail, a, b, c = three
    case = await flow.assign_periods(detail, [put(a, "u-teacher-van"), put(b, "u-teacher-van"), put(c, "u-teacher2")])
    case = await flow.exempt(case, "u-teacher-van")
    assert states(case) == ["exemption_requested", "exemption_requested", "assigned"]
    assert case["state"] == "exemption_requested"


async def test_resolve_keep_replace_and_makeup_each_apply_per_period(flow, three):
    detail, a, b, c = three
    case = await flow.assign(detail, "u-teacher-van")
    case = await flow.exempt(case, "u-teacher-van")  # cả ba tiết xin miễn
    assert states(case) == ["exemption_requested"] * 3

    case = await flow.resolve(case, "u-head", "keep", period_ids=[a])
    assert (case["state"], states(case)) == (
        "exemption_requested",
        ["assigned", "exemption_requested", "exemption_requested"],
    )
    case = await flow.resolve(case, "u-head", "replace", teacher="u-teacher2", period_ids=[b])
    assert states(case) == ["assigned", "assigned", "exemption_requested"]
    case = await flow.resolve(case, "u-head", "makeup", period_ids=[c], makeup_date="2026-12-02")
    assert (case["state"], states(case)) == ("substitute_assigned", ["assigned", "assigned", "makeup"])
    assert [p["teacher_id"] for p in case["periods"]] == ["u-teacher-van", "u-teacher2", None]
    assert case["periods"][2]["makeup_date"] == "2026-12-02"
    rows = {(s["case_period_id"], s["rank"]): s["status"] for s in case["substitutes"]}
    assert rows == {(a, 1): "assigned", (b, 1): "released", (b, 2): "assigned", (c, 1): "released"}
    last = (await flow.audit(case))[-1]
    assert (last["action"], last["tool_result"]["option"], last["tool_result"]["makeup_date"]) == (
        "case.resolve_exemption",
        "makeup",
        "2026-12-02",
    )
    assert last["tool_result"]["periods"] == [
        {"period_id": c, "from": "exemption_requested", "to": "makeup", "makeup_date": "2026-12-02"}
    ]


async def test_resolve_without_period_ids_handles_every_waiting_period(flow, three):
    detail, *_ = three
    case = await flow.exempt(await flow.assign(detail, "u-teacher-van"), "u-teacher-van")
    case = await flow.resolve(case, "u-head", "makeup")
    assert (case["state"], states(case)) == ("makeup_pending", ["makeup"] * 3)
    case = await flow.done(case, "u-head", makeup_date="2026-12-02")  # người điều phối xác nhận đã dạy bù cả ba tiết
    assert (case["state"], states(case)) == ("completed", ["done"] * 3)


async def test_replace_checks_the_new_teacher_against_each_period_and_the_current_holder(client, auth, flow, three):
    detail, a, b, c = three
    case = await flow.exempt(await flow.assign(detail, "u-teacher-van"), "u-teacher-van")
    url = f"{API}/{case['id']}/exemption/resolve"
    for teacher, expected in (("u-teacher-van", ["teacher_id"]), ("u-teacher2", ["teacher_id"])):
        r = await client.post(
            url, json={"option": "replace", "teacher_id": teacher, "version": case["version"]}, headers=auth("u-head")
        )
        assert (r.status_code, r.json()["error"]["fields"]) == (400, expected), (
            teacher
        )  # van đang giữ; teacher2 bận tiết a
    ok = await flow.resolve(case, "u-head", "replace", teacher="u-teacher2", period_ids=[b, c])
    assert states(ok) == ["exemption_requested", "assigned", "assigned"]


async def test_only_coordinators_resolve_and_not_the_requester(flow, three):
    detail, *_ = three
    case = await flow.exempt(await flow.assign(detail, "u-teacher-van"), "u-teacher-van")
    await flow.resolve(case, "u-teacher-van", "keep", expect=403)  # người thay không tự xử lý xin miễn của mình
    await flow.resolve(case, "u-teacher", "keep", expect=403)  # người xin nghỉ cũng không
    await flow.resolve(case, "u-principal", "keep", expect=403)  # tổ còn tổ trưởng: hiệu trưởng chỉ dự phòng
    assert (await flow.resolve(case, "u-head", "keep"))["state"] == "substitute_assigned"


# ---------- đọc và audit ----------


async def test_periods_endpoint_is_visible_to_those_who_see_the_case_only(client, auth, flow, three):
    detail, a, b, c = three
    case = await flow.assign_periods(detail, [put(a, "u-teacher-van")])
    url = f"{API}/{case['id']}/periods"
    for who in (
        "u-teacher",
        "u-head",
        "u-principal",
        "u-admin",
        "u-teacher-van",
    ):  # chủ đơn, tổ trưởng cùng tổ, người thay
        r = await client.get(url, headers=auth(who))
        assert r.status_code == 200, who
        assert [p["status"] for p in r.json()] == ["assigned", "open", "open"]
    assert (await client.get(url, headers=auth("u-teacher2"))).status_code == 404  # không liên quan
    assert (await client.get(url, headers=auth("u-principal-t2"))).status_code == 404
    assert (await client.get(url)).status_code == 401


async def test_every_action_writes_one_case_audit_row_with_its_periods(flow, three):
    detail, a, b, c = three
    case = await flow.assign_periods(detail, [put(a, "u-teacher-van"), put(b, "u-teacher-van")])
    case = await flow.exempt(case, "u-teacher-van", period_ids=[b], reason="Trùng lịch họp")
    case = await flow.resolve(case, "u-head", "keep")
    case = await flow.done(case, "u-teacher-van", period_ids=[a])
    trail = await flow.audit(case)
    assert [(t["action"], t["tool_result"]["version"]) for t in trail[-4:]] == [
        ("case.assign", 4),
        ("case.request_exemption", 5),
        ("case.resolve_exemption", 6),
        ("case.report_done", 7),
    ]
    periods = [t["tool_result"]["periods"] for t in trail[-4:]]
    assert all(e["reason"] for e in periods[0])  # lý do chọn người nằm trong nhật ký (flow.assign_periods luôn kèm lý do)
    periods[0] = [{k: v for k, v in e.items() if k not in ("reason", "suggested_teacher_id", "suggested_makeup")} for e in periods[0]]
    assert periods == [
        [
            {"period_id": a, "from": "open", "to": "assigned", "teacher_id": "u-teacher-van"},
            {"period_id": b, "from": "open", "to": "assigned", "teacher_id": "u-teacher-van"},
        ],
        [{"period_id": b, "from": "assigned", "to": "exemption_requested", "teacher_id": "u-teacher-van"}],
        [{"period_id": b, "from": "exemption_requested", "to": "assigned", "teacher_id": "u-teacher-van"}],
        [{"period_id": a, "from": "assigned", "to": "done", "teacher_id": "u-teacher-van"}],
    ]
    assert trail[-3]["tool_result"]["reason"] == "Trùng lịch họp"


async def test_failed_requests_leave_no_audit_row_and_no_period_change(flow, three):
    detail, a, b, c = three
    before = await flow.audit(detail)
    await flow.assign_periods(detail, [put(a, "u-teacher2")], expect=400)  # trùng lịch
    await flow.assign_periods(detail, [put(a, "u-teacher-van")], who="u-head-van", expect=404)
    await flow.assign_periods(detail, [put(a, "u-teacher-van")], who="u-teacher2", expect=403)
    await flow.assign_periods(detail, [put(a, "u-teacher-van")], version=1, expect=409)
    after = await flow.get(detail)
    assert (after["version"], states(after)) == (detail["version"], ["open"] * 3)
    assert len(await flow.audit(detail)) == len(before)


async def test_single_campus_substitute_is_not_filtered_by_campus(flow):
    # Một cơ sở (chốt 02/12/2026): pack Trường tắt same_campus, campus_id cũ không chặn bố trí
    case = await flow.to_awaiting_substitute()  # đơn của u-teacher, campus_id "campus-a"
    assert (await flow.assign(case, "u-teacher-b"))["state"] == "substitute_assigned"  # campus_id "campus-b"
