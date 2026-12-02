"""Gợi ý người thay tất định nối vào thẻ period_plan và replan (src/services/suggestions.py): dữ liệu từ DB, ngưỡng và cờ từ pack."""

import pytest
import yaml

from src.services import suggestions
from tests.pack_util import pack_dict
from tests.test_cards import scenarios as sc
from tests.test_cases.test_pack_roles import create

C = "/api/v1/cases"
T = "/api/v1/threads"

# u-teacher (Toán) nghỉ T2 23/11 tiết 1-2 (lớp 7A) và T3 24/11 tiết 3 (lớp 7B).
# Người thay tiềm năng (tenant t1, vai trò teacher/dept_head): u-teacher-b (Toán, bận T2 tiết 1), u-teacher2 (chưa có TKB), u-head (Toán, tổ trưởng Toán),
# u-teacher-van (Văn), u-head-van (Văn), u-teacher-b (Toán, cơ sở B), u-head-nodept.
EXTRA_SLOTS = [
    ("u-teacher-b", "8A", "Toán", 1, 1),  # trùng tiết 1 ngày 23/11: bị loại ở tiết đó
    ("u-head", "9A", "Toán", 4, 1),  # dạy Toán nên cùng môn
    ("u-teacher-van", "7A", "Ngữ văn", 3, 2),
    ("u-head-van", "7B", "Ngữ văn", 3, 3),
]


@pytest.fixture
def world(flow, timetable):
    timetable([*sc.SLOTS, *EXTRA_SLOTS])
    return flow


async def plan_card(client, auth, case, who="u-head"):  # tổ trưởng cùng tổ điều phối (18/11)
    r = await client.get(f"{C}/{case['id']}/cards", headers=auth(who))
    assert r.status_code == 200, r.text
    return {c["type"]: c for c in r.json()}


def rows_of(card):
    return next(b for b in card["blocks"] if b["type"] == "period_rows")["rows"]


async def test_plan_card_carries_deterministic_proposals_with_reasons_and_fallbacks(world, client, auth):
    case = await sc.awaiting_substitute(world)
    rows = rows_of((await plan_card(client, auth, case))["period_plan"])
    assert len(rows) == 3
    p1, p2, p3 = (r["proposal"] for r in rows)
    assert p1["teacher"]["id"] == "u-head"  # u-teacher2 bận tiết 1; u-head cùng môn Toán và cùng tổ
    assert "Cùng môn Toán" in p1["reason"] and "Tiết này đang trống" in p1["reason"]
    assert p1["ranking_note"] == "Thứ tự gợi ý theo tiêu chí tạm của pack (chờ trường xác nhận), không phải điểm số"
    assert [f["teacher"]["id"] for f in p1["fallbacks"]] and p1["teacher"]["id"] not in {f["teacher"]["id"] for f in p1["fallbacks"]}
    assert "u-teacher-b" not in {f["teacher"]["id"] for f in p1["fallbacks"]}  # đã bị loại cứng (bận)
    # rotation đứng đầu (18/11): u-head đã nhận tiết 1 trong phương án nên tiết 2 chia cho người khác
    assert p2["teacher"]["id"] != "u-head" and "Năm học này chưa dạy thay tiết nào" in p2["reason"]
    assert p3["teacher"] is not None and p3["teacher"]["id"] != "u-teacher"


async def test_nothing_is_written_by_looking_at_the_plan(world, client, auth):
    case = await sc.awaiting_substitute(world)
    await plan_card(client, auth, case)
    await plan_card(client, auth, case)
    detail = await world.get(case)
    assert detail["version"] == case["version"] and all(p["status"] == "open" for p in detail["periods"])  # chỉ là gợi ý


async def test_assign_plan_button_applies_the_proposals_when_pressed(world, client, auth):
    case = await sc.awaiting_substitute(world)
    cards = await plan_card(client, auth, case)
    plan = cards["period_plan"]
    assign = next(a for a in plan["actions"] if a["id"] == "assign_plan")
    assert assign["disabled_reason"] is None and assign["kind"] == "primary"
    assert next(a for a in plan["actions"] if a["id"] == "assign_one")["kind"] == "secondary"  # có đề xuất: nút chính là phương án
    r = await client.post(assign["path"], json=assign["body_template"], headers=auth("u-head"))
    assert r.status_code == 200, r.text
    proposed = {row["period_id"]: row["proposal"]["teacher"]["id"] for row in rows_of(plan)}
    assert {p["id"]: p["teacher_id"] for p in r.json()["periods"]} == proposed  # đúng người đã đề xuất


async def test_impact_notes_show_load_and_class_changes(world, client, auth):
    case = await sc.awaiting_substitute(world)
    block = next(b for b in (await plan_card(client, auth, case))["period_plan"]["blocks"] if b["type"] == "impact_notes")
    texts = [i["text"] for i in block["items"]]
    assert any("dạy thay" in t and "tiết trong phương án này" in t for t in texts)
    assert any(t.startswith("Lớp 7A đổi giáo viên") for t in texts)


async def test_a_person_on_leave_is_not_proposed(world, client, auth):
    other = await world._create("u-head")  # u-head xin nghỉ đúng T2 23/11 và T3 24/11 rồi được duyệt
    other = await world.submit(other, "u-head")
    await world.decide(other, "u-principal")
    case = await sc.awaiting_substitute(world)
    rows = rows_of((await plan_card(client, auth, case))["period_plan"])
    proposed = [(r["proposal"].get("teacher") or r["proposal"].get("supervisor") or {}).get("id") for r in rows if r["proposal"]]
    assert proposed and "u-head" not in proposed  # không làm người dạy thay, cũng không làm người trông lớp
    # u-head nghỉ nên không còn ai cùng môn trống tiết: pack Trường đề xuất dạy bù + người trống tiết trông lớp
    first = rows[0]["proposal"]
    assert first["teacher"] is None and first["makeup_date"] and first["supervisor"]["id"] != "u-head"
    assert "trông lớp" in first["reason"]


async def test_replan_proposes_someone_other_than_the_person_who_asked_to_be_excused(world, client, auth):
    case = await sc.exemption(world)  # u-teacher2 xin miễn tiết 1
    cards = await plan_card(client, auth, case)
    [row] = rows_of(cards["replan"])
    assert row["status"]["label"] == "Xin miễn"
    assert row["proposal"]["teacher"]["id"] not in {"u-teacher2", "u-teacher"}
    replace = next(a for a in cards["replan"]["actions"] if a["id"] == "resolve_replace")
    default = next(i for i in replace["inputs"] if i["name"] == "teacher_id")["default"]
    assert default == row["proposal"]["teacher"]["id"]  # ô chọn người mặc định là đề xuất
    r = await client.post(replace["path"], json={**replace["body_template"], "teacher_id": default, "period_ids": [row["period_id"]]}, headers=auth("u-head"))
    assert r.status_code == 200, r.text


async def test_requester_and_substitute_do_not_get_proposals_or_compute_them(world, client, auth, monkeypatch):
    calls = []
    original = suggestions.build_world
    monkeypatch.setattr(suggestions, "build_world", lambda *a, **k: calls.append(1) or original(*a, **k))
    case = await sc.partly_assigned(world)
    calls.clear()  # bố trí lệch gợi ý tự tính gợi ý để kiểm lý do: chỉ đếm từ lúc xem thẻ
    for who in ("u-teacher", "u-teacher2"):
        await client.get(f"{C}/{case['id']}/cards", headers=auth(who))
    assert calls == []  # người không điều phối: không tốn truy vấn gợi ý
    await client.get(f"{C}/{case['id']}/cards", headers=auth("u-principal"))
    assert calls  # người điều phối thì có
    calls.clear()
    await client.get(T, headers=auth("u-principal"))
    assert calls == []  # liệt kê sidebar không tính gợi ý


async def test_pack_caps_and_the_ranking_switch_are_read_from_the_pack(world, client, auth, tmp_path, use_pack):
    data = pack_dict()
    data["substitute"]["hard_constraints"] = [{"max_periods_per_day": 1}, {"max_periods_per_week": 18}]
    data["substitute"]["no_same_subject"] = "other_subject"  # test trần tiết, không test nhánh dạy bù
    path = tmp_path / "gioi-han-1.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    use_pack(path)
    case = await sc.awaiting_substitute(world)
    rows = rows_of((await plan_card(client, auth, case))["period_plan"])
    first, second = rows[0]["proposal"]["teacher"]["id"], rows[1]["proposal"]["teacher"]["id"]
    assert first != second  # mỗi người tối đa 1 tiết một ngày: tiết 2 không giao lại cho người đã nhận tiết 1

    data = pack_dict()
    data["substitute"]["rank_candidates"] = False
    data["substitute"]["no_same_subject"] = "other_subject"
    path = tmp_path / "khong-xep-hang.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    use_pack(path)
    rows = rows_of((await plan_card(client, auth, case))["period_plan"])
    assert rows[0]["proposal"]["ranking_note"].startswith("Chưa xếp hạng")
    assert rows[0]["proposal"]["teacher"]["id"] == "u-head"  # theo id (không còn ưu tiên cùng môn): 'u-head' đứng đầu bảng chữ cái
    assert "Cùng môn" not in rows[0]["proposal"]["reason"]


async def test_pack_without_a_substitute_block_has_no_proposals_and_no_plan_cards(client, bo07):
    case = await create(client, bo07["b-emp"])
    await client.post(f"{C}/{case['id']}/submit", json={"version": case["version"]}, headers=bo07["b-emp"])
    cards = (await client.get(f"{C}/{case['id']}/cards", headers=bo07["b-mgr"])).json()
    assert [c["type"] for c in cards] == ["pending_approval"]


async def test_exam_in_an_affected_period_is_tagged_and_warned(world, client, auth, engine):
    from datetime import date

    from sqlalchemy.orm import Session

    from src.db.models import ExamSlot

    with Session(engine) as s:  # lịch kiểm tra tổng hợp: lớp 7A, T2 23/11 tiết 1 (tiết u-teacher nghỉ)
        s.add(ExamSlot(id="ex-1", tenant_id="t1", class_id="7A", date=date(2026, 11, 23), period=1, subject="Toán"))
        s.commit()
    case = await sc.awaiting_substitute(world)
    card = (await plan_card(client, auth, case))["period_plan"]
    rows = rows_of(card)
    exam = next(r for r in rows if r["date"] == "2026-11-23" and r["period"] == 1)
    assert exam["tag"] == {"code": "exam", "label": "Có kiểm tra"}
    assert "exam_scheduled_in_affected_slot" in exam["proposal"]["warnings"]
    assert all(r["tag"]["code"] != "exam" for r in rows if r is not exam)
    notes = next(b for b in card["blocks"] if b["type"] == "impact_notes")["items"]
    assert any("có lịch kiểm tra" in n["text"] and n["tone"] == "warning" for n in notes)


async def test_makeup_with_supervisor_goes_into_the_apply_plan_note(world, client, auth):
    other = await world.submit(await world._create("u-head"), "u-head")  # u-head (người Toán còn lại) nghỉ cùng ngày
    await world.decide(other, "u-principal")
    case = await sc.awaiting_substitute(world)
    card = (await plan_card(client, auth, case))["period_plan"]
    apply = next(a for a in card["actions"] if a["id"] == "assign_plan")
    planned = apply["body_template"]["assignments"]
    guard = next(a for a in planned if "teacher_id" not in a)
    assert guard["makeup_date"] and "trông lớp" in guard["note"]


async def test_single_campus_teachers_with_another_campus_id_are_still_proposed(world, client, auth):
    # Một cơ sở (chốt 02/12/2026): pack Trường tắt same_campus. u-teacher-b (Toán, campus_id cũ "B") trống tiết 2 và 3
    # nên vẫn được xét gợi ý như mọi giáo viên khác.
    case = await sc.awaiting_substitute(world)
    rows = rows_of((await plan_card(client, auth, case))["period_plan"])
    named = {
        x["teacher"]["id"]
        for r in rows
        for x in [r["proposal"], *r["proposal"]["fallbacks"]]
        if x and x.get("teacher")
    }
    assert named and "u-teacher-b" in named
