"""Nút trên thẻ khớp endpoint thật: nút bấm được thì endpoint KHÔNG từ chối; nút khóa thì endpoint từ chối.

Mỗi kịch bản dựng ca MỘT lần, chụp DB (sqlite backup), rồi với từng người xem và từng nút: gọi endpoint đúng như thẻ chỉ
(method, path, headers, body_template điền input mẫu) và khôi phục DB. Nhờ đó mọi nút của mọi thẻ đều được thử mà không
phải dựng lại ca.
"""

import sqlite3

import pytest

from tests.test_cards import scenarios as sc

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
    return {"note": "Ghi chú thử", "date": SAMPLE_DATE, "teacher_picker": SAMPLE_TEACHER, "period_selection": None}[
        inp["kind"]
    ]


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
def world(flow, grant, timetable):
    grant("u-bgh-a", "campus-a")
    timetable(sc.SLOTS)
    return flow


@pytest.mark.parametrize("name", list(sc.SCENARIOS))
async def test_every_button_matches_its_endpoint(name, world, client, auth, engine):
    case = await sc.SCENARIOS[name](world)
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
