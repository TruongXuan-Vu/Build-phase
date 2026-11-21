"""Seed vài ca nghỉ MẪU ở nhiều trạng thái để test tay theo vai trò: `python scripts/seed_demo_cases.py`.

Cần đã chạy `alembic upgrade head` và `python scripts/seed_dev_users.py`. Từ chối chạy khi APP_ENV=production. Chạy lặp
lại an toàn: đã có ca mẫu (lý do kết thúc bằng DEMO_TAG) thì bỏ qua. Ca đi qua service thật (tạo, gửi, duyệt, bố trí) nên
có nhật ký như dùng thật; riêng ca "hôm nay" chèn thẳng (hôm nay có thể là cuối tuần, không có tiết trong TKB mẫu).

Sau khi seed, với hôm nay = T, thứ 2 tuần tới = M:
- GV Văn xin nghỉ việc riêng M+1: CHỜ DUYỆT (hiệu trưởng hoặc BGH cơ sở A được ủy quyền duyệt được).
- GV Toán cơ sở B nghỉ ốm M: CHỜ DUYỆT (chỉ hiệu trưởng: BGH cơ sở B chưa được ủy quyền).
- GV Toán (A) nghỉ ốm M: ĐÃ DUYỆT, CHỜ BỐ TRÍ (6A tiết 1, 7A tiết 3; tổ trưởng Toán điều phối).
- GV Văn nghỉ việc riêng M+3: ĐÃ BỐ TRÍ 7A tiết 1 cho GV Toán 2 (tổ trưởng Văn bố trí).
- GV Toán (A) nghỉ ốm HÔM NAY: 6A tiết 2 chưa có người, 7A tiết 4 đã bố trí GV Toán 2.
- GV Toán 2 có một đơn NHÁP M+4 (chưa gửi).
"""

from __future__ import annotations

import sys
import uuid
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from src.config import get_settings  # noqa: E402
from src.core import clock  # noqa: E402
from src.core.approval_config import from_pack  # noqa: E402
from src.core.auth import CurrentUser  # noqa: E402
from src.db.base import get_engine  # noqa: E402
from src.db.models import Case, CasePeriod, SubstituteProposal, User  # noqa: E402
from src.packs.loader import get_pack  # noqa: E402
from src.services import cases as svc  # noqa: E402

DEMO_TAG = "(dữ liệu mẫu)"
TENANT = "demo-school"


def _user(s: Session, user_id: str) -> CurrentUser:
    u = s.get(User, user_id)
    if u is None:
        raise SystemExit(f"Thiếu tài khoản {user_id}: chạy scripts/seed_dev_users.py trước")
    return CurrentUser(id=u.id, tenant_id=u.tenant_id, email=u.email, name=u.name, role=u.role, teacher_id=u.teacher_id,
                       department=u.department, campus_id=u.campus_id)  # fmt: skip


def seed_demo_cases(s: Session, today: date | None = None) -> list[str]:
    """Tạo các ca mẫu; trả mô tả từng ca đã tạo (rỗng nếu đã có). Không tự commit."""
    if s.scalars(select(Case.id).where(Case.tenant_id == TENANT, Case.reason.like(f"%{DEMO_TAG}"))).first():
        return []
    cfg = from_pack(get_pack().model_dump())
    today = today or clock.today()
    monday = today + timedelta(days=(7 - today.weekday()) % 7 or 7)
    u = {k: _user(s, k) for k in ("u-teacher", "u-teacher2", "u-teacher-van", "u-teacher-b", "u-principal", "u-bgh",
                                  "u-dept-head-van")}  # fmt: skip
    done: list[str] = []

    def draft(who: str, leave: str, d1: date, reason: str) -> Case:
        return svc.create_draft(s, u[who], leave_type=leave, date_from=d1, date_to=d1, reason=f"{reason} {DEMO_TAG}",
                                config=cfg)  # fmt: skip

    def submitted(who: str, leave: str, d1: date, reason: str) -> Case:
        case = draft(who, leave, d1, reason)
        return svc.submit(s, u[who], case.id, case.version, cfg)

    c = submitted("u-teacher-van", "personal", monday + timedelta(days=1), "Việc gia đình")
    done.append(f"GV Văn nghỉ việc riêng {c.date_from:%d/%m}: chờ duyệt")
    c = submitted("u-teacher-b", "sick", monday, "Ốm")
    done.append(f"GV Toán cơ sở B nghỉ ốm {c.date_from:%d/%m}: chờ duyệt (chỉ hiệu trưởng)")

    c = submitted("u-teacher", "sick", monday, "Sốt")
    c = svc.decide(s, u["u-principal"], c.id, action="approve", version=c.version, config=cfg)
    done.append(f"GV Toán nghỉ ốm {c.date_from:%d/%m}: đã duyệt, chờ bố trí")

    c = submitted("u-teacher-van", "personal", monday + timedelta(days=3), "Đi đám cưới")
    c = svc.decide(s, u["u-bgh"], c.id, action="approve", version=c.version, config=cfg)
    open_rows = [p for p, _ in svc.period_views(s, c) if p.status == "open"]
    if open_rows:
        c = svc.assign_substitute(s, u["u-dept-head-van"], c.id, version=c.version, config=cfg,
                                  assignments=[svc.Assignment(open_rows[0].id, "u-teacher2", None, "Trống tiết, quen lớp")])  # fmt: skip
    done.append(f"GV Văn nghỉ việc riêng {c.date_from:%d/%m}: {'đã bố trí GV Toán 2' if open_rows else 'đã duyệt'}")

    # Ca HÔM NAY: chèn thẳng (hôm nay có thể là thứ 7/chủ nhật, TKB mẫu không có tiết để service sinh)
    cid = uuid.uuid4().hex
    s.add(Case(id=cid, tenant_id=TENANT, requester_id="u-teacher", campus_id="campus-a", leave_type="sick",
               date_from=today, date_to=today, reason=f"Ốm đột xuất {DEMO_TAG}", urgent=True,
               state="awaiting_substitute", version=3))  # fmt: skip
    s.flush()
    s.add(CasePeriod(id=f"{cid}-2", tenant_id=TENANT, case_id=cid, date=today, slot_id=None, class_id="6A",
                     subject="Toán", period=2, status="open"))  # fmt: skip
    s.add(CasePeriod(id=f"{cid}-4", tenant_id=TENANT, case_id=cid, date=today, slot_id=None, class_id="7A",
                     subject="Toán", period=4, status="assigned"))  # fmt: skip
    s.flush()
    s.add(SubstituteProposal(id=f"{cid}-sp4", tenant_id=TENANT, case_id=cid, case_period_id=f"{cid}-4",
                             teacher_id="u-teacher2", rank=1, status="assigned"))  # fmt: skip
    done.append(f"GV Toán nghỉ ốm hôm nay {today:%d/%m}: 6A tiết 2 chưa có người, 7A tiết 4 đã bố trí GV Toán 2")

    draft("u-teacher2", "personal", monday + timedelta(days=4), "Việc riêng")
    done.append(f"GV Toán 2: đơn nháp {monday + timedelta(days=4):%d/%m} (chưa gửi)")
    s.flush()
    return done


def main() -> int:
    if get_settings().app_env == "production":
        print("Từ chối: seed dữ liệu mẫu không được chạy khi APP_ENV=production.", file=sys.stderr)
        return 1
    with Session(get_engine()) as session:
        done = seed_demo_cases(session)
        session.commit()
    if not done:
        print("Đã có ca mẫu: bỏ qua.")
    for line in done:
        print("-", line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
