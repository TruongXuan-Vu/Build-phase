"""Nhóm datachange: sửa dữ liệu trường sau khi nạp (đề xuất -> áp dụng -> hoàn tác), xuất CSV nhật ký, 403 theo vai trò.

Tên người trong test là tên bịa."""

from datetime import date

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.agents.tools import TOOL_REGISTRY
from src.core.approval_config import get_approval_config
from src.core.auth import CurrentUser
from src.db.datachange_models import DataChange
from src.db.models import TimetableSlot, User
from src.packs.loader import get_pack
from src.services import datachange as svc
from src.services.timetable_lock import lock_timetable

API = "/api/v1"
DC = f"{API}/data-changes"
TODAY = date(2026, 12, 2)  # thứ Tư
EFF = "2026-12-14"  # thứ Hai
TEXT = "Từ 14/12, Toán lớp 6A chuyển cho Lan"


@pytest.fixture(autouse=True)
def school(engine, timetable, set_today):
    """u-teacher dạy Toán 6A (thứ Hai tiết 1, thứ Tư tiết 2); u-teacher2 ("Lan") dạy Toán 6B thứ Hai tiết 2."""
    set_today(TODAY)
    with Session(engine) as s:
        s.get(User, "u-teacher").name = "Phạm Văn Hùng"
        s.get(User, "u-teacher2").name = "Vũ Thị Lan"
        s.get(User, "u-teacher3").name = "Hoàng Văn Nam"
        s.commit()
    timetable(
        [("u-teacher", "6A", "Toán", 1, 1), ("u-teacher", "6A", "Toán", 3, 2), ("u-teacher2", "6B", "Toán", 1, 2)]
    )


def slots_on(engine, day: date, class_id="6A"):
    with Session(engine) as s:
        rows = s.scalars(select(TimetableSlot).where(TimetableSlot.class_id == class_id))
        return sorted(
            (r.teacher_id, r.weekday, r.period)
            for r in rows
            if r.valid_from <= day and (r.valid_to is None or day <= r.valid_to)
        )


async def propose(client, auth, body=None, who="u-admin", expect=201):
    r = await client.post(DC, json=body or {"text": TEXT}, headers=auth(who))
    assert r.status_code == expect, r.text
    return r.json()


# ---------- đọc câu nói ----------


def test_parser_reads_the_sentence_with_or_without_accents():
    p = svc.parse_text(TEXT, today=TODAY)
    assert p == {
        "kind": "reassign",
        "effective_from": date(2026, 12, 14),
        "subject": "Toán",
        "class_id": "6A",
        "to_teacher_name": "Lan",
    }
    q = svc.parse_text("tu 14/12 toan lop 6a chuyen cho co Lan", today=TODAY)
    assert q["class_id"] == "6A" and q["to_teacher_name"] == "Lan" and q["subject"] == "toan"
    assert svc.parse_text("xin nghỉ ngày 14/12", today=TODAY) is None


def test_a_day_month_already_past_this_year_means_next_year():
    assert svc.parse_text("Từ 05/01, Văn lớp 7B chuyển cho Nam", today=TODAY)["effective_from"] == date(2027, 1, 5)


async def test_unknown_or_ambiguous_teacher_names_are_refused(client, auth, engine):
    r = await client.post(DC, json={"text": "Từ 14/12, Toán lớp 6A chuyển cho Quang"}, headers=auth("u-admin"))
    assert r.status_code == 400 and "Không tìm thấy" in r.json()["error"]["message"]
    r = await client.post(DC, json={"text": "Từ 14/12, Toán lớp 6A chuyển cho Văn"}, headers=auth("u-admin"))
    assert r.status_code == 400 and "giáo viên khớp" in r.json()["error"]["message"]  # Phạm Văn Hùng, Hoàng Văn Nam


async def test_effective_date_in_the_past_is_refused(client, auth):
    r = await client.post(DC, json={"text": "Từ 01/12/2026, Toán lớp 6A chuyển cho Lan"}, headers=auth("u-admin"))
    assert r.status_code == 400 and r.json()["error"]["fields"] == ["effective_from"]


# ---------- đề xuất: Trước/Sau, trùng giờ, định mức ----------


async def test_proposal_has_before_after_and_checks(client, auth):
    c = await propose(client, auth)
    assert c["status"] == "proposed" and c["kind"] == "reassign" and c["effective_from"] == EFF
    assert c["diff"] == [
        {
            "field": "teacher",
            "before": "Toán lớp 6A: Phạm Văn Hùng · 2 tiết/tuần",
            "after": "Toán lớp 6A: Vũ Thị Lan · 2 tiết/tuần, từ Thứ Hai 14/12/2026",
        }
    ]
    assert c["checks"]["can_apply"] is True and c["checks"]["clashes"] == []
    assert c["checks"]["workload"] == {"teacher_id": "u-teacher2", "before": 1, "after": 3, "limit": 19, "over": False}
    assert c["params"]["to_teacher_id"] == "u-teacher2" and c["source_text"] == TEXT
    assert c["reason"] is None


async def test_clash_with_the_new_teachers_timetable_blocks_apply(client, auth, timetable):
    timetable([("u-teacher2", "6C", "Toán", 3, 2)])  # trùng thứ Tư tiết 2 của 6A
    c = await propose(client, auth)
    assert c["checks"]["can_apply"] is False
    assert [(x["weekday"], x["period"], x["class_id"]) for x in c["checks"]["clashes"]] == [(3, 2, "6C")]
    r = await client.post(f"{DC}/{c['id']}/apply", headers=auth("u-admin"))
    assert r.status_code == 409 and "trùng giờ" in r.json()["error"]["message"]


async def test_going_over_the_weekly_quota_is_only_a_warning(client, auth, timetable):
    # u-teacher2 đã có 1 tiết; thêm 17 tiết lớp 7A không trùng giờ -> 18, nhận thêm 2 -> 20 > 19
    free = [(wd, p) for wd in (2, 4, 5, 6) for p in range(1, 6)][:17]
    timetable([("u-teacher2", "7A", "Toán", wd, p) for wd, p in free])
    c = await propose(client, auth)
    assert c["checks"]["workload"]["after"] == 20 and c["checks"]["workload"]["over"] is True
    assert any("vượt 19" in w for w in c["checks"]["warnings"])
    assert c["checks"]["can_apply"] is True
    r = await client.post(f"{DC}/{c['id']}/apply", headers=auth("u-admin"))
    assert r.status_code == 200, r.text


def test_weekly_limit_comes_from_the_pack_with_19_as_default():
    assert svc.weekly_limit(get_pack()) == 19
    assert svc.weekly_limit(object()) == svc.DEFAULT_WEEKLY_LIMIT == 19


# ---------- áp dụng, báo giáo viên, hoàn tác ----------


async def test_apply_changes_the_timetable_from_the_effective_date_and_notifies(client, auth, engine):
    reason = "Cập nhật phân công chuyên môn"
    c = await propose(client, auth, {"text": TEXT, "reason": f" {reason} "})
    assert c["reason"] == reason
    assert "reason" not in c["params"]
    r = await client.post(f"{DC}/{c['id']}/apply", headers=auth("u-admin"))
    assert r.status_code == 200, r.text
    applied = r.json()
    assert applied["status"] == "applied" and applied["can_revert"] is True
    assert applied["reason"] == reason
    history = await client.get(DC, headers=auth("u-admin"))
    assert history.status_code == 200 and history.json()[0]["reason"] == reason
    assert set(applied["notified"]) == {"u-teacher", "u-teacher2"}
    assert slots_on(engine, date(2026, 12, 13)) == [("u-teacher", 1, 1), ("u-teacher", 3, 2)]
    assert slots_on(engine, date(2026, 12, 14)) == [("u-teacher2", 1, 1), ("u-teacher2", 3, 2)]
    # giáo viên liên quan thấy thông báo; người không liên quan thì không
    mine = (await client.get(f"{DC}/notices", headers=auth("u-teacher2"))).json()
    assert [n["id"] for n in mine] == [c["id"]]
    assert mine[0]["reason"] is None and "reason" not in mine[0]["params"]
    private_record = await client.get(f"{DC}/{c['id']}", headers=auth("u-teacher2"))
    assert private_record.status_code == 403
    assert (await client.get(f"{DC}/notices", headers=auth("u-teacher3"))).json() == []
    actions = [i["action"] for i in (await client.get(f"{API}/audit", headers=auth("u-admin"))).json()["items"]]
    assert actions[:2] == ["datachange.apply", "datachange.propose"]


async def test_second_apply_is_refused(client, auth):
    c = await propose(client, auth)
    assert (await client.post(f"{DC}/{c['id']}/apply", headers=auth("u-admin"))).status_code == 200
    assert (await client.post(f"{DC}/{c['id']}/apply", headers=auth("u-admin"))).status_code == 409


async def test_revert_before_the_effective_date_restores_the_old_timetable(client, auth, engine):
    c = await propose(client, auth)
    await client.post(f"{DC}/{c['id']}/apply", headers=auth("u-admin"))
    r = await client.post(f"{DC}/{c['id']}/revert", headers=auth("u-admin"))
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "reverted"
    with Session(engine) as s:
        rows = list(s.scalars(select(TimetableSlot).where(TimetableSlot.class_id == "6A")))
    assert sorted((x.teacher_id, x.valid_to) for x in rows) == [("u-teacher", None), ("u-teacher", None)]
    # giáo viên đã được báo vẫn thấy thay đổi, đánh dấu đã hoàn tác, để biết lịch trở lại như cũ
    seen = (await client.get(f"{DC}/notices", headers=auth("u-teacher2"))).json()
    assert [(n["id"], n["status"]) for n in seen] == [(c["id"], "reverted")]


async def test_revert_is_refused_once_the_change_is_in_effect(client, auth, set_today):
    c = await propose(client, auth)
    await client.post(f"{DC}/{c['id']}/apply", headers=auth("u-admin"))
    set_today(date(2026, 12, 14))
    r = await client.post(f"{DC}/{c['id']}/revert", headers=auth("u-admin"))
    assert r.status_code == 409 and "đã có hiệu lực" in r.json()["error"]["message"]


async def test_discarded_proposal_cannot_be_applied(client, auth):
    c = await propose(client, auth)
    assert (await client.post(f"{DC}/{c['id']}/discard", headers=auth("u-admin"))).json()["status"] == "discarded"
    assert (await client.post(f"{DC}/{c['id']}/apply", headers=auth("u-admin"))).status_code == 409


async def test_lessons_already_in_an_approved_leave_block_apply(client, auth, flow):
    # u-teacher nghỉ thứ Hai 14/12 (đã duyệt): tiết 6A hôm đó đã sinh tiết cần dạy thay theo lịch cũ
    await flow.to_awaiting_substitute(date_from=EFF, date_to=EFF)
    c = await propose(client, auth)
    assert c["checks"]["can_apply"] is False
    assert any("đơn nghỉ đã duyệt" in p for p in c["checks"]["problems"])


async def test_move_period_checks_the_class_and_moves_from_the_effective_date(client, auth, engine, timetable):
    body = {
        "kind": "move_period",
        "effective_from": EFF,
        "class_id": "6A",
        "subject": "Toán",
        "weekday": 1,
        "period": 1,
    }
    timetable([("u-teacher3", "6A", "Văn", 2, 3)])
    busy = await propose(client, auth, {**body, "new_weekday": 2, "new_period": 3})
    assert busy["checks"]["can_apply"] is False  # lớp 6A đã có tiết Văn thứ Ba tiết 3
    ok = await propose(client, auth, {**body, "new_weekday": 2, "new_period": 4})
    assert ok["diff"][0]["before"] == "Toán lớp 6A: Thứ Hai tiết 1"
    assert (await client.post(f"{DC}/{ok['id']}/apply", headers=auth("u-admin"))).status_code == 200
    assert ("u-teacher", 2, 4) in slots_on(engine, date(2026, 12, 14))
    assert ("u-teacher", 1, 1) in slots_on(engine, date(2026, 12, 13))


async def test_add_teacher_creates_an_account_and_revert_removes_it(client, auth, engine):
    c = await propose(
        client, auth, {"kind": "add_teacher", "name": "Đinh Thị Hoa", "department": "Toán", "effective_from": EFF}
    )
    applied = (await client.post(f"{DC}/{c['id']}/apply", headers=auth("u-admin"))).json()
    with Session(engine) as s:
        assert s.scalar(select(User).where(User.name == "Đinh Thị Hoa")).role == "teacher"
    assert applied["status"] == "applied"
    assert (await client.post(f"{DC}/{c['id']}/revert", headers=auth("u-admin"))).status_code == 200
    with Session(engine) as s:
        assert s.scalar(select(User).where(User.name == "Đinh Thị Hoa")) is None


# ---------- quyền ----------


@pytest.mark.parametrize("who", ["u-teacher", "u-head", "u-principal", "u-bgh-a"])
async def test_only_the_data_admin_proposes_applies_and_reverts(client, auth, who):
    assert (await client.post(DC, json={"text": TEXT}, headers=auth(who))).status_code == 403
    c = await propose(client, auth)
    for action in ("apply", "revert", "discard"):
        r = await client.post(f"{DC}/{c['id']}/{action}", headers=auth(who))
        assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden"


async def test_leadership_can_read_changes_but_teachers_cannot(client, auth):
    await propose(client, auth)
    for who in ("u-principal", "u-bgh-a", "u-admin"):
        assert len((await client.get(DC, headers=auth(who))).json()) == 1
    assert (await client.get(DC, headers=auth("u-teacher"))).status_code == 403
    assert (await client.get(DC, headers=auth("u-principal-t2"))).json() == []  # tenant khác không thấy


# ---------- Trợ lý: tool chỉ xem trước ----------


def ctx_for(engine, uid):
    from src.agents.tools.context import ToolContext

    with Session(engine) as s:
        u = s.get(User, uid)
        user = CurrentUser(id=u.id, tenant_id=u.tenant_id, email=u.email, name=u.name, role=u.role, teacher_id=None)
    return ToolContext(
        user=user, cfg=get_approval_config(), pack=get_pack(), session_factory=lambda: Session(bind=engine)
    )


def test_tool_previews_without_saving(engine):
    out = TOOL_REGISTRY["propose_data_change"].run(ctx_for(engine, "u-admin"), {"text": TEXT})
    assert out.ok, out.text
    assert "Trước: Toán lớp 6A: Phạm Văn Hùng" in out.text and "Sau: Toán lớp 6A: Vũ Thị Lan" in out.text
    assert "CHƯA lưu" in out.text
    with Session(engine) as s:
        assert s.scalar(select(DataChange)) is None


def test_tool_refuses_non_admins(engine):
    out = TOOL_REGISTRY["propose_data_change"].run(ctx_for(engine, "u-head"), {"text": TEXT})
    assert not out.ok and "quản trị" in out.text


# ---------- Nhật ký: xuất CSV ----------


async def test_audit_csv_has_bom_header_and_follows_filters(client, auth, flow):
    await flow.to_awaiting_substitute()
    r = await client.get(f"{API}/audit/export", params={"action": "case.approve"}, headers=auth("u-bgh-a"))
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    assert r.content.startswith(b"\xef\xbb\xbf")
    lines = r.content.decode("utf-8-sig").strip().split("\r\n")
    assert lines[0] == "Ngày,Giờ,Người làm,Hành động,Mã thao tác,Mã ca,Người xin nghỉ,Chi tiết"
    assert len(lines) == 2 and ",Duyệt đơn,case.approve," in lines[1]


def test_csv_cells_that_look_like_formulas_are_neutralised():
    from src.services.audit_feed import _csv_cell

    assert _csv_cell("=HYPERLINK(1)") == "'=HYPERLINK(1)"
    assert _csv_cell("Bình thường") == "Bình thường"


@pytest.mark.parametrize("who", ["u-teacher", "u-head"])
async def test_audit_export_is_for_leadership_and_admin_only(client, auth, who):
    r = await client.get(f"{API}/audit/export", headers=auth(who))
    assert r.status_code == 403 and "Ban Giám hiệu" in r.json()["error"]["message"]


async def test_audit_has_no_write_routes(client, auth):
    for method in ("post", "put", "patch", "delete"):
        r = await getattr(client, method)(f"{API}/audit", headers=auth("u-admin"))
        assert r.status_code == 405


async def test_audit_scope_matches_case_scope_for_every_vice_principal(client, auth, flow):
    """Một cơ sở, không ủy quyền: phó hiệu trưởng nào xem được ca thì cũng xem được nhật ký của ca, và ngược lại."""
    case = await flow.to_awaiting_substitute()
    assert (await client.get(f"{API}/cases/{case['id']}", headers=auth("u-bgh-b"))).status_code == 200
    items = (await client.get(f"{API}/audit", params={"case_id": case["id"]}, headers=auth("u-bgh-b"))).json()["items"]
    assert items and all(i["case_id"] == case["id"] for i in items)


# ---------- sửa lỗi review ----------


async def apply_ok(client, auth, change):
    r = await client.post(f"{DC}/{change['id']}/apply", headers=auth("u-admin"))
    assert r.status_code == 200, r.text
    return r.json()


MOVE = {"kind": "move_period", "class_id": "6A", "subject": "Toán", "weekday": 1, "period": 1, "new_weekday": 2,
        "new_period": 4}  # fmt: skip


async def test_revert_is_refused_while_a_later_change_builds_on_its_rows(client, auth, engine):
    """A chuyển Toán 6A cho Lan từ 14/12; B đổi tiết thứ Hai tiết 1 sang thứ Ba tiết 4 từ 21/12 (đóng dòng A tạo ra).
    Hoàn tác A lúc này sẽ mở lại dòng gốc chồng lên dòng của B (3 tiết, hai giáo viên): phải 409, lịch giữ nguyên."""
    a = await apply_ok(client, auth, await propose(client, auth))
    b = await apply_ok(client, auth, await propose(client, auth, {**MOVE, "effective_from": "2026-12-21"}))
    after_b = slots_on(engine, date(2026, 12, 21))
    assert after_b == [("u-teacher2", 2, 4), ("u-teacher2", 3, 2)]
    r = await client.post(f"{DC}/{a['id']}/revert", headers=auth("u-admin"))
    assert r.status_code == 409 and "hoàn tác các thay đổi đó trước" in r.json()["error"]["message"]
    assert slots_on(engine, date(2026, 12, 21)) == after_b
    # thứ tự ngược thì được, và lịch trở về đúng ban đầu
    assert (await client.post(f"{DC}/{b['id']}/revert", headers=auth("u-admin"))).status_code == 200
    assert (await client.post(f"{DC}/{a['id']}/revert", headers=auth("u-admin"))).status_code == 200
    assert slots_on(engine, date(2026, 12, 21)) == [("u-teacher", 1, 1), ("u-teacher", 3, 2)]


async def test_revert_is_refused_when_a_later_change_edited_its_rows_in_place(client, auth, engine):
    a = await apply_ok(client, auth, await propose(client, auth))
    await apply_ok(client, auth, await propose(client, auth, {**MOVE, "effective_from": EFF}))  # sửa tại chỗ dòng A tạo
    assert (await client.post(f"{DC}/{a['id']}/revert", headers=auth("u-admin"))).status_code == 409
    assert slots_on(engine, date(2026, 12, 14)) == [("u-teacher2", 2, 4), ("u-teacher2", 3, 2)]


async def test_two_different_proposals_cannot_both_give_one_teacher_the_same_period(
    client, auth, engine, timetable, monkeypatch
):
    """Hai quản trị áp dụng cùng lúc hai đề xuất khác nhau: bên sau đọc preview cũ (thấy Nam rảnh). Kiểm lại sau khi ghi
    trong cùng giao dịch phải chặn, Nam không dạy hai lớp cùng tiết."""
    timetable([("u-teacher-van", "6C", "Văn", 1, 1)])
    p1 = await propose(client, auth, {"text": "Từ 14/12, Toán lớp 6A chuyển cho Nam"})
    p2 = await propose(client, auth, {"text": "Từ 14/12, Văn lớp 6C chuyển cho Nam"})
    assert p1["checks"]["can_apply"] and p2["checks"]["can_apply"], p2["checks"]
    admin = ctx_for(engine, "u-admin").user
    with Session(engine) as s:  # preview của bên thứ hai, đọc TRƯỚC khi bên thứ nhất ghi
        stale = svc.preview(s, admin, get_pack(), svc._from_json(s.get(DataChange, p2["id"]).params))
    await apply_ok(client, auth, p1)
    monkeypatch.setattr(svc, "preview", lambda *a, **k: stale)
    r = await client.post(f"{DC}/{p2['id']}/apply", headers=auth("u-admin"))
    assert r.status_code == 409 and "trùng giờ" in r.json()["error"]["message"]
    with Session(engine) as s:
        rows = s.scalars(select(TimetableSlot).where(TimetableSlot.teacher_id == "u-teacher3"))
        busy = [(x.weekday, x.period) for x in rows if x.valid_to is None or x.valid_to >= date(2026, 12, 14)]
        assert busy.count((1, 1)) == 1
        assert s.get(DataChange, p2["id"]).status == "proposed"


def test_apply_takes_a_tenant_lock_on_postgres():
    seen = []

    class FakeSession:
        def get_bind(self):
            return type("B", (), {"dialect": type("D", (), {"name": "postgresql"})()})()

        def execute(self, stmt, params):
            seen.append((str(stmt), params))

    lock_timetable(FakeSession(), "t1")
    lock_timetable(FakeSession(), "t1")
    assert seen[0][0] == "SELECT pg_advisory_xact_lock(:k)" and seen[0] == seen[1]


async def test_a_past_day_month_without_year_is_refused_not_pushed_a_year(client, auth):
    r = await client.post(DC, json={"text": "Từ 01/12, Toán lớp 6A chuyển cho Lan"}, headers=auth("u-admin"))
    assert r.status_code == 400, r.text
    assert r.json()["error"]["fields"] == ["effective_from"] and "đã qua" in r.json()["error"]["message"]
    with pytest.raises(svc.ValidationFailed):
        svc.parse_text("Từ 15/02, Toán lớp 6A chuyển cho Lan", today=date(2027, 3, 1))  # học kỳ 2, gõ nhầm ngày đã qua


async def test_reassign_cannot_take_effect_today(client, auth):
    body = {"kind": "reassign", "effective_from": "2026-12-02", "class_id": "6A", "subject": "Toán",
            "to_teacher_id": "u-teacher2"}  # fmt: skip
    r = await client.post(DC, json=body, headers=auth("u-admin"))
    assert r.status_code == 400 and r.json()["error"]["fields"] == ["effective_from"]


async def test_add_teacher_without_a_date_can_be_reverted_while_unused(client, auth, engine):
    c = await propose(client, auth, {"kind": "add_teacher", "name": "Lục Thị Mơ"})
    assert c["effective_from"] == "2026-12-02"
    applied = await apply_ok(client, auth, c)
    assert applied["can_revert"] is True
    r = await client.post(f"{DC}/{c['id']}/revert", headers=auth("u-admin"))
    assert r.status_code == 200, r.text
    with Session(engine) as s:
        assert s.scalar(select(User).where(User.name == "Lục Thị Mơ")) is None


async def test_add_teacher_email_is_trimmed_and_checked(client, auth):
    c = await propose(client, auth, {"kind": "add_teacher", "name": "Lục Thị Mơ", "email": " U-Admin@x.vn "})
    assert c["checks"]["can_apply"] is False and "Email đã có tài khoản" in c["checks"]["problems"]
    body = {"kind": "add_teacher", "name": "Lục Thị Mơ", "email": "khong-phai-email"}
    r = await client.post(DC, json=body, headers=auth("u-admin"))
    assert r.status_code == 400 and r.json()["error"]["fields"] == ["email"]


async def test_to_teacher_id_must_be_a_teacher(client, auth):
    body = {"kind": "reassign", "effective_from": EFF, "class_id": "6A", "subject": "Toán", "to_teacher_id": "u-admin"}
    r = await client.post(DC, json=body, headers=auth("u-admin"))
    assert r.status_code == 400 and r.json()["error"]["fields"] == ["to_teacher_id"]


async def test_a_name_is_not_matched_by_substring(client, auth, engine):
    with Session(engine) as s:
        s.get(User, "u-teacher3").name = "Trần Văn Hải"
        s.commit()
    r = await client.post(DC, json={"text": "Từ 14/12, Toán lớp 6A chuyển cho cô Hà"}, headers=auth("u-admin"))
    assert r.status_code == 400 and "Không tìm thấy" in r.json()["error"]["message"]


async def test_an_approximate_name_match_is_flagged(client, auth):
    c = await propose(client, auth, {"text": "Từ 14/12, Toán lớp 6A chuyển cho Vũ Lan"})
    assert c["params"]["to_teacher_id"] == "u-teacher2"
    assert any(w.startswith("Khớp gần đúng: Vũ Thị Lan") for w in c["checks"]["warnings"])
    exact = await propose(client, auth)
    assert not any("Khớp gần đúng" in w for w in exact["checks"]["warnings"])


async def test_from_teacher_id_picks_one_of_two_co_teachers(client, auth, engine, timetable):
    timetable([("u-teacher3", "6A", "Toán", 5, 3)])
    both = await propose(client, auth)
    assert both["checks"]["can_apply"] is False and "2 giáo viên" in both["checks"]["problems"][0]
    body = {"kind": "reassign", "effective_from": EFF, "class_id": "6A", "subject": "Toán",
            "to_teacher_id": "u-teacher2", "from_teacher_id": "u-teacher3"}  # fmt: skip
    await apply_ok(client, auth, await propose(client, auth, body))
    assert slots_on(engine, date(2026, 12, 14)) == [("u-teacher", 1, 1), ("u-teacher", 3, 2), ("u-teacher2", 5, 3)]


async def test_move_period_can_be_reverted(client, auth, engine):
    m = await apply_ok(client, auth, await propose(client, auth, {**MOVE, "effective_from": EFF}))
    assert (await client.post(f"{DC}/{m['id']}/revert", headers=auth("u-admin"))).status_code == 200
    assert slots_on(engine, date(2026, 12, 14)) == [("u-teacher", 1, 1), ("u-teacher", 3, 2)]


async def test_recipients_own_leave_on_the_new_periods_is_a_warning(client, auth, flow):
    await flow.to_awaiting_substitute(owner="u-teacher2", date_from=EFF, date_to=EFF)  # Lan nghỉ thứ Hai 14/12
    c = await propose(client, auth)
    assert c["checks"]["can_apply"] is True
    assert any("Vũ Thị Lan có 1 đơn nghỉ" in w for w in c["checks"]["warnings"])


# ---------- sửa lỗi review vòng 2 ----------


def reassign(to, subject="Toán", class_id="6A", eff=EFF, **extra):
    return {"kind": "reassign", "effective_from": eff, "class_id": class_id, "subject": subject, "to_teacher_id": to,
            **extra}  # fmt: skip


async def test_revert_is_refused_when_it_would_give_a_teacher_two_classes_at_once(client, auth, engine, timetable):
    """A chuyển Toán 6A (T2t1, T4t2) từ u-teacher sang Lan; u-teacher rảnh T2t1 nên B chuyển Văn 6C (T2t1) cho u-teacher.
    Hoàn tác A sẽ trả T2t1 của 6A về u-teacher, trùng với 6C: phải 409, lịch giữ nguyên."""
    timetable([("u-teacher-van", "6C", "Văn", 1, 1)])
    a = await apply_ok(client, auth, await propose(client, auth))
    b = await apply_ok(client, auth, await propose(client, auth, reassign("u-teacher", "Văn", "6C")))
    before = slots_on(engine, date(2026, 12, 14)), slots_on(engine, date(2026, 12, 14), "6C")
    r = await client.post(f"{DC}/{a['id']}/revert", headers=auth("u-admin"))
    assert r.status_code == 409 and "trùng giờ" in r.json()["error"]["message"], r.text
    assert (slots_on(engine, date(2026, 12, 14)), slots_on(engine, date(2026, 12, 14), "6C")) == before
    # hoàn tác B trước thì được
    assert (await client.post(f"{DC}/{b['id']}/revert", headers=auth("u-admin"))).status_code == 200
    assert (await client.post(f"{DC}/{a['id']}/revert", headers=auth("u-admin"))).status_code == 200


async def test_revert_is_refused_when_it_would_give_a_class_two_lessons_at_once(client, auth, engine, timetable):
    """A đổi Toán 6A từ T2t1 sang T3t4; B đổi Văn 6A từ T3t3 vào ô T2t1 vừa trống. Hoàn tác A: 6A có hai tiết T2t1."""
    timetable([("u-teacher-van", "6A", "Văn", 2, 3)])
    a = await apply_ok(client, auth, await propose(client, auth, {**MOVE, "effective_from": EFF}))
    van = {**MOVE, "subject": "Văn", "weekday": 2, "period": 3, "new_weekday": 1, "new_period": 1}
    await apply_ok(client, auth, await propose(client, auth, {**van, "effective_from": EFF}))
    before = slots_on(engine, date(2026, 12, 14))
    r = await client.post(f"{DC}/{a['id']}/revert", headers=auth("u-admin"))
    assert r.status_code == 409 and "trùng giờ" in r.json()["error"]["message"], r.text
    assert slots_on(engine, date(2026, 12, 14)) == before


async def test_revert_of_a_move_out_of_a_shared_cell_is_allowed(client, auth, engine, timetable):
    """Ô T2t1 của 6A vốn có hai giáo viên (Toán và Tin học, lớp chia nhóm): đổi Toán đi rồi hoàn tác thì không phải trùng."""
    timetable([("u-teacher3", "6A", "Tin học", 1, 1)])
    a = await apply_ok(client, auth, await propose(client, auth, {**MOVE, "effective_from": EFF}))
    r = await client.post(f"{DC}/{a['id']}/revert", headers=auth("u-admin"))
    assert r.status_code == 200, r.text
    assert slots_on(engine, date(2026, 12, 14)) == [("u-teacher", 1, 1), ("u-teacher", 3, 2), ("u-teacher3", 1, 1)]


async def test_reassign_in_a_cell_shared_by_two_teachers_can_be_applied(client, auth, engine, timetable):
    """6A có Toán (u-teacher) và Tin học (u-teacher3) cùng T2t1: chuyển Toán cho Lan không phải trùng giờ."""
    timetable([("u-teacher3", "6A", "Tin học", 1, 1)])
    c = await propose(client, auth)
    assert c["checks"]["can_apply"] is True
    await apply_ok(client, auth, c)
    assert slots_on(engine, date(2026, 12, 14)) == [("u-teacher2", 1, 1), ("u-teacher2", 3, 2), ("u-teacher3", 1, 1)]


async def test_from_teacher_id_in_a_cell_both_co_teachers_share(client, auth, engine, timetable):
    timetable([("u-teacher3", "6A", "Toán", 1, 1)])  # hai giáo viên cùng dạy Toán 6A thứ Hai tiết 1
    await apply_ok(client, auth, await propose(client, auth, reassign("u-teacher2", from_teacher_id="u-teacher3")))
    assert slots_on(engine, date(2026, 12, 14)) == [("u-teacher", 1, 1), ("u-teacher", 3, 2), ("u-teacher2", 1, 1)]


async def test_added_teacher_named_in_a_pending_proposal_cannot_be_reverted(client, auth, engine):
    add = await apply_ok(client, auth, await propose(client, auth, {"kind": "add_teacher", "name": "Lục Thị Mơ"}))
    with Session(engine) as s:
        uid = s.scalar(select(User.id).where(User.name == "Lục Thị Mơ"))
    await propose(client, auth, reassign(uid))
    r = await client.post(f"{DC}/{add['id']}/revert", headers=auth("u-admin"))
    assert r.status_code == 409 and "đề xuất" in r.json()["error"]["message"], r.text
    with Session(engine) as s:
        assert s.get(User, uid) is not None


async def test_apply_rechecks_that_the_recipient_is_still_a_teacher(client, auth, engine):
    c = await propose(client, auth, reassign("u-teacher3"))
    with Session(engine) as s:
        s.get(User, "u-teacher3").role = "admin"
        s.commit()
    r = await client.post(f"{DC}/{c['id']}/apply", headers=auth("u-admin"))
    assert r.status_code == 409 and "không còn là giáo viên" in r.json()["error"]["message"], r.text


def test_july_is_not_rolled_to_next_year_in_august():
    with pytest.raises(svc.ValidationFailed):
        svc.parse_text("Từ 01/07, Toán lớp 6A chuyển cho Lan", today=date(2027, 8, 10))
    jan = svc.parse_text("Từ 05/01, Toán lớp 6A chuyển cho Lan", today=date(2027, 8, 10))
    assert jan["effective_from"] == date(2028, 1, 5)


async def test_a_leave_awaiting_approval_blocks_with_an_accurate_message(client, auth, flow, new_case):
    """Tiết sinh lúc gửi đơn: đơn chờ duyệt cũng gắn vào lịch cũ, nên chặn, nhưng không được nói là đơn đã duyệt."""
    await flow.submit(await new_case(date_from=EFF, date_to=EFF))
    c = await propose(client, auth)
    assert c["checks"]["can_apply"] is False
    assert any("chờ duyệt" in p for p in c["checks"]["problems"]), c["checks"]["problems"]
    assert not any("đã duyệt" in p for p in c["checks"]["problems"])


async def test_a_completed_leave_does_not_block_apply(client, auth, engine, flow):
    from src.db.models import Case

    case = await flow.to_awaiting_substitute(date_from=EFF, date_to=EFF)
    with Session(engine) as s:
        s.get(Case, case["id"]).state = "completed"
        s.commit()
    c = await propose(client, auth)
    assert c["checks"]["can_apply"] is True, c["checks"]


async def test_a_rejected_leave_on_the_new_rows_does_not_block_revert(client, auth, engine, flow, new_case):
    from src.db.models import CasePeriod

    a = await apply_ok(client, auth, await propose(client, auth))
    case = await flow.submit(await new_case(owner="u-teacher2", date_from=EFF, date_to=EFF), "u-teacher2")
    await flow.decide(case, "u-principal", "reject", note="Trùng kỳ thi")
    r = await client.post(f"{DC}/{a['id']}/revert", headers=auth("u-admin"))
    assert r.status_code == 200, r.text
    with Session(engine) as s:  # đơn bị từ chối đã bỏ tiết (src/services/cases.py), không còn tiết trỏ tới dòng đã xóa
        ids = [p.slot_id for p in s.scalars(select(CasePeriod).where(CasePeriod.case_id == case["id"]))]
        assert all(i is None or s.get(TimetableSlot, i) is not None for i in ids)


async def test_leave_periods_take_the_same_timetable_lock(monkeypatch, client, auth, new_case, flow):
    from src.services import periods, timetable_lock

    seen = []
    monkeypatch.setattr(periods, "lock_timetable", lambda s, t: seen.append(t))
    await flow.submit(await new_case(date_from=EFF, date_to=EFF))
    assert seen == ["t1"]
    assert svc.lock_timetable is timetable_lock.lock_timetable
