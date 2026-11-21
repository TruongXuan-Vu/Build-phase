"""Seed ca demo trên THỜI KHÓA BIỂU THẬT (đã ẩn danh) để test tay theo vai trò: `python scripts/seed_real_demo.py`.

Cần: `alembic upgrade head`, `scripts/seed_dev_users.py`, và TKB thật đã nạp bằng `scripts/seed_timetable.py` (tài khoản
`gvNN@demo.vn`). Từ chối chạy khi APP_ENV=production. Chạy lặp lại an toàn: đã có ca mang DEMO_TAG thì bỏ qua.
Mọi ca đi qua service thật (tạo, gửi, duyệt, bố trí, xin miễn, dạy bù, bàn giao) nên có nhật ký và trạng thái như dùng thật.
Màn hình chỉ in mã giáo viên ẩn danh (gvNN), không in tên.

Ca tạo ra (M = thứ 2 tuần tới), giáo viên Toán thật ở cơ sở A (tổ Toán: dept_head@demo.vn điều phối):
1. Chờ duyệt: một GV Toán xin nghỉ việc riêng M+3 (principal@ hoặc bgh@ duyệt; bgh_b@ chưa ủy quyền nên không thấy).
2. Đã duyệt, chưa bố trí: một GV Toán nghỉ ốm M+1 (dept_head@ thấy thẻ phương án có gợi ý).
3. teacher@demo.vn nghỉ ốm M, đã bố trí theo gợi ý, CÓ ghi chú bàn giao bài dạy (teacher@ thấy đơn của mình và ghi chú).
4. Một GV Toán nghỉ M+2: một tiết bố trí cho teacher@ (lệch gợi ý, có lý do) -> teacher@ có thẻ "Bạn được bố trí".
5. Một GV Toán nghỉ M+4: người thay xin miễn -> dept_head@ có thẻ lập lại phương án.
6. Một GV Toán nghỉ M+1: các tiết xếp dạy bù tuần sau -> trạng thái chờ dạy bù.
"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import or_, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from src.config import get_settings  # noqa: E402
from src.core import clock  # noqa: E402
from src.core.approval_config import from_pack  # noqa: E402
from src.core.auth import CurrentUser  # noqa: E402
from src.db.base import get_engine  # noqa: E402
from src.db.models import Case, TimetableSlot, User  # noqa: E402
from src.packs.loader import get_pack  # noqa: E402
from src.services import cases as svc  # noqa: E402
from src.services import handover, suggestions  # noqa: E402

DEMO_TAG = "(demo TKB thật)"
TENANT = "demo-school"


def _cu(u: User) -> CurrentUser:
    return CurrentUser(id=u.id, tenant_id=u.tenant_id, email=u.email, name=u.name, role=u.role, teacher_id=u.teacher_id,
                       department=u.department, campus_id=u.campus_id)  # fmt: skip


def _slots_on(s: Session, user_id: str, day: date) -> int:
    q = select(TimetableSlot.id).where(
        TimetableSlot.tenant_id == TENANT,
        TimetableSlot.teacher_id == user_id,
        TimetableSlot.weekday == day.isoweekday(),
        TimetableSlot.valid_from <= day,
        or_(TimetableSlot.valid_to.is_(None), TimetableSlot.valid_to >= day),
    )
    return len(list(s.scalars(q)))


def seed_real_demo(s: Session, today: date | None = None) -> list[str]:
    if s.scalars(select(Case.id).where(Case.tenant_id == TENANT, Case.reason.like(f"%{DEMO_TAG}"))).first():
        return []
    pack = get_pack()
    cfg = from_pack(pack.model_dump())
    today = today or clock.today()
    monday = today + timedelta(days=(7 - today.weekday()) % 7 or 7)
    role = {k: _cu(s.get(User, k)) for k in ("u-teacher", "u-principal", "u-bgh", "u-dept-head")}
    toan = list(s.scalars(select(User).where(User.tenant_id == TENANT, User.department == "Toán",
                                             User.email.like("gv%@demo.vn")).order_by(User.email)))  # fmt: skip
    if not toan:
        raise SystemExit("Chưa có giáo viên Toán từ TKB thật: chạy scripts/seed_timetable.py data/timetable_hk1.json trước")
    used: set[str] = set()
    out: list[str] = []

    def requester(day: date) -> CurrentUser:
        """GV Toán chưa dùng, có ít nhất 2 tiết trong TKB vào ngày nghỉ (để có tiết cần người thay)."""
        for u in toan:
            if u.id not in used and _slots_on(s, u.id, day) >= 2:
                used.add(u.id)
                return _cu(u)
        raise SystemExit(f"Không tìm được GV Toán có từ 2 tiết vào {day:%d/%m}")

    def submitted(who: CurrentUser, leave: str, day: date, reason: str) -> Case:
        c = svc.create_draft(s, who, leave_type=leave, date_from=day, date_to=day, reason=f"{reason} {DEMO_TAG}", config=cfg)
        return svc.submit(s, who, c.id, c.version, cfg)

    def approved(who: CurrentUser, leave: str, day: date, reason: str, approver: str = "u-principal") -> Case:
        c = submitted(who, leave, day, reason)
        return svc.decide(s, role[approver], c.id, action="approve", version=c.version, config=cfg)

    def open_rows(c: Case) -> list:
        return [p for p, _ in svc.period_views(s, c) if p.status == "open"]

    def top(c: Case, rows: list) -> dict[str, str | None]:
        plan = suggestions.suggest_for_periods(s, c, rows, cfg, pack)
        return {p.id: (plan.suggestions[p.id].teacher.id if plan.suggestions.get(p.id) and plan.suggestions[p.id].teacher
                       else None) for p in rows}  # fmt: skip

    def code(u: CurrentUser | str) -> str:
        email = u.email if isinstance(u, CurrentUser) else s.get(User, u).email
        return email.split("@")[0]

    # 1. Chờ duyệt
    d = monday + timedelta(days=3)
    who = requester(d)
    submitted(who, "personal", d, "Việc gia đình")
    out.append(f"1. {code(who)} xin nghỉ việc riêng {d:%d/%m}: CHỜ DUYỆT (principal@, bgh@)")

    # 2. Đã duyệt, chưa bố trí
    d = monday + timedelta(days=1)
    who = requester(d)
    c = approved(who, "sick", d, "Sốt")
    out.append(f"2. {code(who)} nghỉ ốm {d:%d/%m}: ĐÃ DUYỆT, {len(open_rows(c))} tiết CHƯA BỐ TRÍ (dept_head@)")

    # 3. teacher@ nghỉ, bố trí theo gợi ý, có ghi chú bàn giao
    d = monday
    c = approved(role["u-teacher"], "sick", d, "Khám bệnh", approver="u-bgh")
    rows = open_rows(c)
    notes = [handover.NoteInput(period_id=p.id, lesson_title=f"Bài ôn tập chương {i + 1}", content="Chữa bài tập SGK, "
             "gọi 3 học sinh lên bảng", homework="Làm bài 1-5 trang 45", remarks="Nhắc lớp tuần sau kiểm tra 15 phút")
             for i, p in enumerate(rows)]  # fmt: skip
    if notes:
        handover.save_notes(s, role["u-teacher"], c.id, notes, cfg)
    picks = top(c, rows)
    items = [svc.Assignment(pid, tid, None if tid else d + timedelta(days=7), None) for pid, tid in picks.items()]
    if items:
        c = svc.assign_substitute(s, role["u-dept-head"], c.id, version=c.version, assignments=items, config=cfg)
    out.append(f"3. teacher@ nghỉ ốm {d:%d/%m}: {len(rows)} tiết đã bố trí theo gợi ý, CÓ GHI CHÚ BÀN GIAO")

    # 4. Bố trí lệch gợi ý cho teacher@ (có lý do)
    d = monday + timedelta(days=2)
    who = requester(d)
    c = approved(who, "personal", d, "Đi họp phụ huynh của con")
    rows = open_rows(c)
    picks = top(c, rows)
    busy_teacher = {sl.period for sl in s.scalars(select(TimetableSlot).where(
        TimetableSlot.teacher_id == "u-teacher", TimetableSlot.weekday == d.isoweekday()))}  # fmt: skip
    mine = next((p for p in rows if p.period not in busy_teacher), None)
    items = []
    for p in rows:
        if p is mine:
            items.append(svc.Assignment(p.id, "u-teacher", None, "Quen lớp, đã dạy lớp này năm ngoái"))
        else:
            items.append(svc.Assignment(p.id, picks[p.id], None if picks[p.id] else d + timedelta(days=7), None))
    c = svc.assign_substitute(s, role["u-dept-head"], c.id, version=c.version, assignments=items, config=cfg)
    out.append(f"4. {code(who)} nghỉ {d:%d/%m}: tiết {mine.period if mine else '?'} lớp {mine.class_id if mine else '?'} bố "
               "trí cho teacher@ (LỆCH GỢI Ý, có lý do)")  # fmt: skip

    # 5. Người thay xin miễn
    d = monday + timedelta(days=4)
    who = requester(d)
    c = approved(who, "sick", d, "Ốm")
    rows = open_rows(c)
    picks = top(c, rows)
    first = next((p for p in rows if picks[p.id]), None)
    if first is None:
        raise SystemExit(f"Không có gợi ý người thay nào cho ca ngày {d:%d/%m}")
    items = [svc.Assignment(p.id, picks[p.id], None if picks[p.id] else d + timedelta(days=7), None) for p in rows]
    c = svc.assign_substitute(s, role["u-dept-head"], c.id, version=c.version, assignments=items, config=cfg)
    sub = _cu(s.get(User, picks[first.id]))
    c = svc.request_exemption(s, sub, c.id, reason="Trùng lịch đi tập huấn của Sở", version=c.version,
                              period_ids=[first.id], config=cfg)  # fmt: skip
    out.append(f"5. {code(who)} nghỉ ốm {d:%d/%m}: người thay {code(sub)} XIN MIỄN tiết {first.period} (dept_head@ lập lại "
               "phương án)")  # fmt: skip

    # 6. Dạy bù
    d = monday + timedelta(days=1)
    who = requester(d)
    c = approved(who, "personal", d, "Việc riêng")
    rows = open_rows(c)
    items = [svc.Assignment(p.id, None, d + timedelta(days=7), None) for p in rows]
    c = svc.assign_substitute(s, role["u-dept-head"], c.id, version=c.version, assignments=items, config=cfg)
    out.append(f"6. {code(who)} nghỉ {d:%d/%m}: {len(rows)} tiết XẾP DẠY BÙ ngày {d + timedelta(days=7):%d/%m}")
    s.flush()
    return out


def main() -> int:
    if get_settings().app_env == "production":
        print("Từ chối: seed dữ liệu demo không được chạy khi APP_ENV=production.", file=sys.stderr)
        return 1
    with Session(get_engine()) as session:
        done = seed_real_demo(session)
        session.commit()
    print("Đã có ca demo trên TKB thật: bỏ qua." if not done else "Đã tạo ca demo trên TKB thật:")
    for line in done:
        print(" ", line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
