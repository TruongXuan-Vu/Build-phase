"""Nút trên thẻ khớp endpoint thật: nút bấm được thì endpoint KHÔNG từ chối; nút khóa thì endpoint từ chối.

Mỗi kịch bản dựng ca MỘT lần, chụp DB (sqlite backup), rồi với từng người xem và từng nút: gọi endpoint đúng như thẻ chỉ
(method, path, headers, body_template điền input mẫu) và khôi phục DB. Nhờ đó mọi nút của mọi thẻ đều được thử mà không
phải dựng lại ca.
"""

import sqlite3
from datetime import UTC, date, datetime, time

import pytest

from src.core import clock
from tests.test_cards import scenarios as sc
from tests.test_cases.test_cover import SLOTS as COVER_SLOTS

SAMPLE_TEACHER = "u-teacher-van"  # rảnh mọi tiết của mẫu, không đang nghỉ
SAMPLE_DATE = "2026-12-02"  # sau mọi ngày tiết mẫu


def snapshot(engine) -> sqlite3.Connection:
    raw = engine.raw_connection()
    try:
        copy = sqlite3.connect(":memory:")
        raw.driver_connection.backup(copy)
        return copy
    finally:
        raw.close()


def restore(engine, copy: sqlite3.Connection) -> None:
    raw = engine.raw_connection()
    try:
        copy.backup(raw.driver_connection)
    finally:
        raw.close()


def sample(inp: dict):
    if inp["default"] is not None:
        return inp["default"]
    if inp["kind"] == "period_selection":  # không có mặc định: chọn tiết đầu tiên (vd giữ lại một tiết khi duyệt một phần)
        return [inp["options"][0]["value"]] if inp.get("options") else None
    return {"note": "Ghi chú thử", "date": SAMPLE_DATE, "teacher_picker": SAMPLE_TEACHER}[inp["kind"]]


def fill(action: dict) -> tuple[dict | None, dict]:
    """Thay "{{input}}" trong body_template bằng giá trị mẫu; input trống thì bỏ khóa (đúng quy tắc docs/card-schema.md)."""
    values = {i["name"]: sample(i) for i in action["inputs"]}
    template = action["body_template"]
    headers = dict(action["headers"] or {})
    if template is None:
        return None, headers
    body = {}
    for key, value in template.items():
        if isinstance(value, str) and value.startswith("{{") and value.endswith("}}"):
            filled = values.get(value[2:-2])
            if filled is not None:
                body[key] = filled
        else:
            body[key] = value
    return body, headers


@pytest.fixture
def world(flow, timetable):
    timetable(sc.SLOTS)
    return flow


@pytest.mark.parametrize("name", list(sc.SCENARIOS))
async def test_every_button_matches_its_endpoint(name, world, client, auth, engine):
    case = await sc.SCENARIOS[name](world)
    await check_every_button(name, case, client, auth, engine)


async def check_every_button(name, case, client, auth, engine) -> None:
    snap = snapshot(engine)
    checked = 0
    for viewer in sc.VIEWERS:
        r = await client.get(f"/api/v1/cases/{case['id']}/cards", headers=auth(viewer))
        if r.status_code == 404:
            continue  # không xem được ca hoặc không có việc gì với ca
        assert r.status_code == 200, (viewer, r.text)
        for card in r.json():
            for action in card["actions"]:
                body, headers = fill(action)
                request = await client.request(
                    action["method"], action["path"], json=body, headers={**auth(viewer), **headers}
                )
                where = f"{name}/{viewer}/{card['type']}/{action['id']}: {request.status_code} {request.text[:300]}"
                if action["disabled_reason"] is None:
                    assert request.status_code in (200, 201), where
                else:
                    assert request.status_code in (400, 403, 404, 409), where
                restore(engine, snap)
                checked += 1
    assert checked >= 0


async def test_the_matrix_exercises_enabled_and_locked_buttons(world, client, auth):
    """Chống test rỗng: kịch bản nhiều việc phải có cả nút bấm được lẫn nút khóa, đúng người."""
    case = await sc.exemption(world)
    seen = {"enabled": set(), "locked": set()}
    for viewer in sc.VIEWERS:
        r = await client.get(f"/api/v1/cases/{case['id']}/cards", headers=auth(viewer))
        if r.status_code != 200:
            continue
        for card in r.json():
            for a in card["actions"]:
                seen["locked" if a["disabled_reason"] else "enabled"].add((viewer, card["type"], a["id"]))
    assert ("u-head", "replan", "resolve_replace") in seen["enabled"]
    assert ("u-head", "replan", "resolve_keep") in seen["enabled"]
    assert ("u-principal", "replan", "resolve_replace") in seen["locked"]  # tổ còn tổ trưởng: hiệu trưởng chỉ dự phòng
    assert ("u-teacher2", "assigned_to_me", "report_done") in seen["enabled"]
    assert ("u-admin", "replan", "resolve_replace") in seen["locked"]
    assert ("u-teacher2", "replan", "resolve_replace") not in seen["enabled"]


async def _seen(client, auth, case) -> dict[str, set]:
    seen = {"enabled": set(), "locked": set()}
    for viewer in sc.VIEWERS:
        r = await client.get(f"/api/v1/cases/{case['id']}/cards", headers=auth(viewer))
        if r.status_code != 200:
            continue
        for card in r.json():
            for a in card["actions"]:
                seen["locked" if a["disabled_reason"] else "enabled"].add((viewer, card["type"], a["id"]))
    return seen


@pytest.mark.parametrize(
    ("name", "enabled", "locked"),
    [
        ("planned", [("u-principal", "pending_approval", "approve_partial"), ("u-bgh-a", "pending_approval", "return"),
                     ("u-head", "period_plan", "plan_pick")],
         [("u-head", "pending_approval", "return"), ("u-head", "pending_approval", "approve_partial")]),
        ("returned", [("u-head", "period_plan", "resubmit")], []),
        ("partial", [("u-teacher", "own_request", "request_cancel"), ("u-head", "period_plan", "assign_one")], []),
        ("cancel_requested", [("u-principal", "pending_approval", "approve_cancel"),
                              ("u-bgh-a", "pending_approval", "deny_cancel")],
         [("u-teacher", "own_request", "request_cancel"), ("u-head", "pending_approval", "approve_cancel")]),
        ("cancel_requested_after_done", [("u-principal", "pending_approval", "deny_cancel")],
         [("u-principal", "pending_approval", "approve_cancel")]),
    ],
)  # fmt: skip
async def test_new_operations_have_buttons_enabled_and_locked_for_the_right_people(
    name, enabled, locked, world, client, auth
):
    """Mọi thao tác mới (trả lại, duyệt một phần, gửi lại, chuẩn bị phương án, xin hủy và quyết định xin hủy) có nút; ma
    trận ở trên đã đối chiếu từng nút với endpoint theo cả hai chiều (bấm được thì endpoint nhận, khóa thì từ chối)."""
    seen = await _seen(client, auth, await sc.SCENARIOS[name](world))
    assert set(enabled) <= seen["enabled"], seen
    assert set(locked) <= seen["locked"], seen


@pytest.mark.parametrize("also_outside_window", [True, False])
async def test_inside_the_reply_window_the_card_offers_confirm_and_decline_not_exemption(
    also_outside_window, flow, timetable, client, auth, engine, monkeypatch, set_today
):
    """Review: tiết ngày khác còn hạn trả lời, thẻ vẫn bật "Xin miễn" (endpoint trả 409) và không có nút từ chối, nên
    người được phân công không từ chối được trên web. Nay: tiết còn hạn có nút xác nhận và từ chối kèm lý do; xin miễn
    chỉ chọn được tiết đã hết hạn trả lời, không còn tiết nào như vậy thì không có nút xin miễn."""
    local = datetime.combine(date(2026, 12, 2), time(8, 0), clock.VN_TZ)  # 08:00 thứ Tư
    monkeypatch.setattr(clock, "now", lambda: local.astimezone(UTC))
    set_today("2026-12-02")
    timetable(COVER_SLOTS)
    case = await flow.to_awaiting_substitute(date_from="2026-12-02", date_to="2026-12-04")
    _, _, p5, pf = [p["id"] for p in (await flow.get(case))["periods"]]  # p5: T5 tiết 2 (gần hơn 24 giờ), pf: T6
    mine = [pf, p5] if also_outside_window else [pf]
    case = await flow.assign_periods(await flow.get(case), [{"period_id": p, "teacher_id": "u-teacher2"} for p in mine])
    assert next(p for p in case["periods"] if p["id"] == pf)["respond_by"]  # pf còn hạn trả lời

    r = await client.get(f"/api/v1/cases/{case['id']}/cards", headers=auth("u-teacher2"))
    card = next(c for c in r.json() if c["type"] == "assigned_to_me")
    actions = {a["id"]: a for a in card["actions"]}
    confirm, decline = actions[f"cover_confirm_{pf}"], actions[f"cover_decline_{pf}"]
    assert confirm["disabled_reason"] is None and confirm["path"] == f"/api/v1/cover/periods/{pf}/confirm"
    assert decline["disabled_reason"] is None and decline["path"] == f"/api/v1/cover/periods/{pf}/decline"
    assert decline["body_template"] == {"reason": "{{reason}}"}
    assert [(i["name"], i["kind"], i["required"]) for i in decline["inputs"]] == [("reason", "note", True)]
    if also_outside_window:
        [selection] = [i for i in actions["request_exemption"]["inputs"] if i["kind"] == "period_selection"]
        assert [o["value"] for o in selection["options"]] == [p5] and selection["default"] == [p5]
    else:
        assert "request_exemption" not in actions
    threads = (await client.get("/api/v1/threads", headers=auth("u-teacher2"))).json()
    assert next(t for t in threads if t["case_id"] == case["id"])["group"] == "need_action"

    await check_every_button("reply_window", case, client, auth, engine)
