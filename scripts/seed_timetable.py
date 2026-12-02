"""Nạp thời khóa biểu ẨN DANH (JSON của scripts/import_timetable_xls.py) vào DB để demo: `python scripts/seed_timetable.py data/timetable_2026-01-12.json`.

KHÔNG chạy tự động (không có trong seed_dev_users.py, không chạy khi khởi động). Cần đã `alembic upgrade head` (có `timetable_slots.valid_from`).
Mỗi mã giáo viên (GV01...) thành một tài khoản mẫu `gv01@demo.vn` (vai trò teacher, tổ theo môn dạy chính, cùng cơ sở), mật khẩu dev
CÔNG KHAI như seed_dev_users.py: chỉ dùng cho dev, script từ chối chạy khi APP_ENV=production. Chạy lặp lại an toàn: người dùng và dòng
thời khóa biểu đã có thì bỏ qua (id dòng suy ra từ nội dung). Hai học kỳ nạp hai lần với `--valid-from` khác nhau trong JSON.
Dữ liệu là THẬT (đã ẩn danh): không đưa DB này lên chỗ công khai.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from src.config import get_settings  # noqa: E402
from src.core.security import hash_password  # noqa: E402
from src.db.base import get_engine  # noqa: E402
from src.db.models import Campus, TimetableSlot, User  # noqa: E402
from src.services.timetable_import import bell_warnings  # noqa: E402
from src.services.timetable_lock import lock_timetable  # noqa: E402

DEFAULT_TENANT = "demo-school"
DEFAULT_CAMPUS = ("campus-a", "Cơ sở A")
DEV_PASSWORD = "dev-only-password"  # dữ liệu dev, ai cũng đọc được trong repo


def slot_id(valid_from: date, teacher: str, class_id: str, weekday: int, period: int) -> str:
    """Id xác định theo nội dung, để nạp lại không tạo dòng trùng (khớp ràng buộc duy nhất của bảng)."""
    return f"ts-{valid_from.isoformat()}-{teacher}-{class_id}-{weekday}-{period}"


def seed_timetable(
    session: Session, data: dict, *, tenant_id: str = DEFAULT_TENANT, campus: tuple[str, str] = DEFAULT_CAMPUS
) -> dict[str, int]:
    """Thêm cơ sở, giáo viên mẫu và dòng thời khóa biểu từ JSON ẩn danh; trả số lượng đã thêm. Không tự commit."""
    if data.get("format_version") != 1:
        raise SystemExit(f"JSON có format_version={data.get('format_version')!r}, script chỉ hiểu 1")
    valid_from = date.fromisoformat(data["valid_from"])
    valid_to = date.fromisoformat(data["valid_to"]) if data.get("valid_to") else None
    campus_id, campus_name = campus
    if session.get(Campus, campus_id) is None:
        session.add(Campus(id=campus_id, tenant_id=tenant_id, name=campus_name))
        session.flush()

    existing_users = set(session.scalars(select(User.id).where(User.tenant_id == tenant_id)))
    password_hash = hash_password(DEV_PASSWORD)
    added_users = 0
    for t in data["teachers"]:
        user_id = f"u-{t['id'].lower()}"
        if user_id in existing_users:
            continue
        session.add(
            User(
                id=user_id,
                tenant_id=tenant_id,
                email=f"{t['id'].lower()}@demo.vn",
                name=f"Giáo viên {t['id']}",
                role="teacher",
                teacher_id=t["id"],
                department=t.get("department"),
                campus_id=campus_id,
                password_hash=password_hash,
            )
        )
        added_users += 1
    session.flush()

    lock_timetable(session, tenant_id)  # cùng khóa với thay đổi dữ liệu và sinh tiết của đơn
    existing_slots = set(session.scalars(select(TimetableSlot.id).where(TimetableSlot.tenant_id == tenant_id)))
    added_slots = 0
    for s in data["slots"]:
        sid = slot_id(valid_from, s["teacher_id"], s["class_id"], s["weekday"], s["period"])
        if sid in existing_slots:
            continue
        session.add(
            TimetableSlot(
                id=sid,
                tenant_id=tenant_id,
                teacher_id=f"u-{s['teacher_id'].lower()}",
                class_id=s["class_id"],
                subject=s["subject"],
                weekday=s["weekday"],
                period=s["period"],
                valid_from=valid_from,
                valid_to=valid_to,
            )
        )
        existing_slots.add(sid)
        added_slots += 1
    session.flush()
    return {"users": added_users, "slots": added_slots}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("json", type=Path, help="JSON ẩn danh từ scripts/import_timetable_xls.py")
    p.add_argument("--tenant", default=DEFAULT_TENANT)
    p.add_argument("--campus-id", default=DEFAULT_CAMPUS[0])
    args = p.parse_args(argv)
    if get_settings().app_env == "production":
        print("Từ chối chạy: APP_ENV=production (tài khoản mẫu có mật khẩu dev công khai).", file=sys.stderr)
        return 1
    data = json.loads(args.json.read_text(encoding="utf-8"))
    for warning in bell_warnings(s["period"] for s in data["slots"]):  # theo BELL_* của máy nạp, có thể khác máy tạo JSON
        print(f"CẢNH BÁO: {warning}", file=sys.stderr)
    with Session(get_engine()) as session:
        added = seed_timetable(session, data, tenant_id=args.tenant, campus=(args.campus_id, DEFAULT_CAMPUS[1]))
        session.commit()
    print(f"Đã thêm {added['users']} tài khoản giáo viên mẫu và {added['slots']} dòng thời khóa biểu (bỏ qua dòng đã có).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
