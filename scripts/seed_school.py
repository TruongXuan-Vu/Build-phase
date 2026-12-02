"""Nạp dữ liệu THẬT của một trường (JSON của scripts/import_school.py) vào DB, kể cả production.

    python scripts/seed_school.py data/school_2026-11-30.json [--tenant truong] [--campus-id co-so-chinh] \
        [--campus-name "Cơ sở chính"] [--credentials data/school_credentials.local.csv]

Cần đã `alembic upgrade head`. DB lấy từ DATABASE_URL như ứng dụng. Việc script làm, chạy lặp lại an toàn:
- Mỗi người một tài khoản (id `u-<tên đăng nhập>`). Người MỚI nhận mật khẩu ngẫu nhiên, ghi vào file `--credentials` (cục
  bộ, đã gitignore) để phát tận tay; file được ghi TRƯỚC khi commit DB nên không có tài khoản nào mất mật khẩu. Người ĐÃ
  CÓ được cập nhật họ tên, vai trò, tổ theo file; mật khẩu giữ nguyên. Không dùng mật khẩu dev công khai.
- Thời khóa biểu: thêm các dòng của bản này (`valid_from`), và đóng bản cũ còn mở của cùng trường vào ngày trước đó, để
  một ngày không có hai bản cùng hiệu lực. Cùng `valid_from` mà nội dung khác bản đã nạp thì TỪ CHỐI (không xóa dòng cũ vì
  ca nghỉ đã tham chiếu tới chúng): bản sửa phải mang ngày áp dụng mới.
Màn hình chỉ in số đếm, không in tên hay mật khẩu.

Giới hạn: ứng dụng chưa có chức năng đổi mật khẩu, nên mật khẩu trong file là mật khẩu dùng lâu dài cho tới khi có.
"""

from __future__ import annotations

import argparse
import csv
import json
import secrets
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import or_, select, update  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from scripts.seed_timetable import slot_id  # noqa: E402
from src.core.security import hash_password  # noqa: E402
from src.db.base import get_engine  # noqa: E402
from src.db.models import Campus, TimetableSlot, User  # noqa: E402
from src.services.staff_import import FORMAT, ROLE_PRINCIPAL  # noqa: E402
from src.services.timetable_import import bell_warnings  # noqa: E402
from src.services.timetable_lock import lock_timetable  # noqa: E402

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
# Bỏ các chữ dễ đọc nhầm khi chép tay (0/O, 1/l/I)
PASSWORD_ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def new_password() -> str:
    return "".join(secrets.choice(PASSWORD_ALPHABET) for _ in range(12))


def seed_school(
    session: Session, data: dict, *, tenant_id: str, campus: tuple[str, str]
) -> tuple[dict[str, int], list[tuple[str, str, str]]]:
    """Đưa tài khoản và thời khóa biểu của trường vào DB. Trả (số đếm, [(email, họ tên, mật khẩu)] của người MỚI).

    Không tự commit: người gọi lưu mật khẩu mới ra nơi an toàn rồi mới commit."""
    if data.get("format") != FORMAT:
        raise SystemExit(f"JSON có format={data.get('format')!r}, script chỉ hiểu {FORMAT!r} (tạo bằng import_school.py)")
    valid_from = date.fromisoformat(data["valid_from"])
    valid_to = date.fromisoformat(data["valid_to"]) if data.get("valid_to") else None
    campus_id, campus_name = campus
    if session.get(Campus, campus_id) is None:
        session.add(Campus(id=campus_id, tenant_id=tenant_id, name=campus_name))
        session.flush()

    user_id = {s["id"]: f"u-{s['id']}" for s in data["staff"]}
    taken = session.scalars(
        select(User.email).where(User.email.in_([s["email"] for s in data["staff"]]), User.id.not_in(user_id.values()))
    ).all()
    if taken:  # email là duy nhất toàn hệ thống: không ghi đè tài khoản của người khác
        raise SystemExit(f"{len(taken)} tên đăng nhập đã thuộc tài khoản khác trong DB; đổi --email-domain khi tạo JSON")

    counts = {"users_added": 0, "users_updated": 0, "slots_added": 0, "old_slots_closed": 0}
    credentials: list[tuple[str, str, str]] = []
    for s in data["staff"]:
        profile = {
            "name": s["name"],
            "role": s["role"],
            "department": s["department"],
            # Hiệu trưởng ở cấp trường (duyệt mọi cơ sở) nên không gắn cơ sở, như tài khoản mẫu
            "campus_id": None if s["role"] == ROLE_PRINCIPAL else campus_id,
        }
        user = session.get(User, user_id[s["id"]])
        if user is None:
            password = new_password()
            session.add(
                User(id=user_id[s["id"]], tenant_id=tenant_id, email=s["email"], teacher_id=s["id"],
                     password_hash=hash_password(password), **profile)  # fmt: skip
            )
            credentials.append((s["email"], s["name"], password))
            counts["users_added"] += 1
        elif user.tenant_id != tenant_id:
            raise SystemExit("Có tài khoản trùng id nhưng thuộc trường khác (tenant khác); kiểm tra --tenant")
        elif any(getattr(user, k) != v for k, v in profile.items()):
            for k, v in profile.items():
                setattr(user, k, v)
            counts["users_updated"] += 1
    session.flush()

    lock_timetable(session, tenant_id)  # cùng khóa với thay đổi dữ liệu và sinh tiết của đơn
    ids = {
        slot_id(valid_from, user_id[s["staff"]], s["class_id"], s["weekday"], s["period"]): s for s in data["slots"]
    }
    existing = set(
        session.scalars(
            select(TimetableSlot.id).where(TimetableSlot.tenant_id == tenant_id, TimetableSlot.valid_from == valid_from)
        )
    )
    if stale := existing - ids.keys():
        raise SystemExit(
            f"Bản thời khóa biểu áp dụng từ {valid_from} đã nạp với {len(stale)} dòng không còn trong file này. "
            "Không xóa dòng cũ (ca nghỉ có thể đã dùng): tạo lại JSON với --valid-from là ngày bản sửa bắt đầu áp dụng."
        )
    closed = session.execute(
        update(TimetableSlot)
        .where(
            TimetableSlot.tenant_id == tenant_id,
            TimetableSlot.valid_from < valid_from,
            or_(TimetableSlot.valid_to.is_(None), TimetableSlot.valid_to >= valid_from),
        )
        .values(valid_to=valid_from - timedelta(days=1))
    )
    counts["old_slots_closed"] = closed.rowcount
    for sid, s in ids.items():
        if sid in existing:
            continue
        session.add(
            TimetableSlot(
                id=sid, tenant_id=tenant_id, teacher_id=user_id[s["staff"]], class_id=s["class_id"],
                subject=s["subject"], weekday=s["weekday"], period=s["period"], valid_from=valid_from, valid_to=valid_to,
            )  # fmt: skip
        )
        counts["slots_added"] += 1
    session.flush()
    return counts, credentials


def save_credentials(path: Path, rows: list[tuple[str, str, str]]) -> None:
    """Ghi nối tiếp mật khẩu của tài khoản mới (lần chạy sau không ghi đè lần trước)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    is_new = not path.exists()
    with path.open("a", encoding="utf-8-sig", newline="") as f:  # utf-8-sig: mở bằng Excel không vỡ dấu
        writer = csv.writer(f)
        if is_new:
            writer.writerow(["Tên đăng nhập", "Họ và tên", "Mật khẩu"])
        writer.writerows(rows)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("json", type=Path, help="JSON từ scripts/import_school.py (chứa tên thật)")
    p.add_argument("--tenant", default="truong", help="mã trường trong DB (mọi dữ liệu của trường mang mã này)")
    p.add_argument("--campus-id", default="co-so-chinh")
    p.add_argument("--campus-name", default="Cơ sở chính")
    p.add_argument("--credentials", type=Path, default=DATA_DIR / "school_credentials.local.csv",
                   help="file CSV nhận mật khẩu của tài khoản mới (giữ cục bộ, phát tận tay rồi xóa)")  # fmt: skip
    args = p.parse_args(argv)
    data = json.loads(args.json.read_text(encoding="utf-8"))
    if unresolved := data.get("report", {}).get("unresolved"):
        print(f"LƯU Ý: {len(unresolved)} ô thời khóa biểu chưa gắn được người nên không có trong lần nạp này.", file=sys.stderr)
    for warning in bell_warnings(s["period"] for s in data["slots"]):  # theo BELL_* của máy nạp, có thể khác máy tạo JSON
        print(f"CẢNH BÁO: {warning}", file=sys.stderr)
    with Session(get_engine()) as session:
        counts, credentials = seed_school(session, data, tenant_id=args.tenant, campus=(args.campus_id, args.campus_name))
        if credentials:
            save_credentials(args.credentials, credentials)  # trước commit: commit lỗi thì chỉ thừa mật khẩu chưa dùng
        session.commit()
    print(
        f"Tài khoản: thêm {counts['users_added']}, cập nhật {counts['users_updated']}. Thời khóa biểu: thêm "
        f"{counts['slots_added']} dòng, đóng {counts['old_slots_closed']} dòng của bản cũ."
    )
    if credentials:
        print(f"Mật khẩu của {len(credentials)} tài khoản mới: {args.credentials} (giữ cục bộ, phát tận tay, không commit).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
