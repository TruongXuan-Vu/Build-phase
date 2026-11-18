"""Seed dữ liệu MẪU cho môi trường dev: `python scripts/seed_dev_users.py`.

CẢNH BÁO: mật khẩu bên dưới là dữ liệu dev công khai trong repo, KHÔNG dùng cho production.
Script từ chối chạy khi APP_ENV=production. Chạy lặp lại an toàn (bỏ qua dòng đã có).
Cần đã chạy `alembic upgrade head`.

Quy trình v2: 2 cơ sở (A, B); 1 hiệu trưởng (cấp trường); 2 thành viên BGH (bgh ở cơ sở A có ủy quyền duyệt
cho cơ sở A một năm; bgh_b ở cơ sở B CHƯA có ủy quyền); tổ trưởng; giáo viên ở hai tổ Toán/Văn và hai cơ sở.
Không còn tài khoản giáo vụ (registrar).
"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from src.config import get_settings  # noqa: E402
from src.core import clock  # noqa: E402
from src.core.security import hash_password  # noqa: E402
from src.db.base import get_engine  # noqa: E402
from src.db.models import Campus, Delegation, ExamSlot, TimetableSlot, User  # noqa: E402

DEV_TENANT_ID = "demo-school"
DEV_PASSWORD = "dev-only-password"  # dữ liệu dev, ai cũng đọc được trong repo

CAMPUS_A, CAMPUS_B = "campus-a", "campus-b"
DEV_CAMPUSES = [(CAMPUS_A, "Cơ sở A"), (CAMPUS_B, "Cơ sở B")]

# (id, email, name, role, teacher_id, department, campus_id). Vai trò theo docs/ontology.md §3 — chỉ là giá trị mẫu.
DEV_USERS = [
    ("u-principal", "principal@demo.vn", "Hiệu trưởng Mẫu", "principal", None, None, None),
    ("u-bgh", "bgh@demo.vn", "BGH Cơ sở A", "bgh", None, None, CAMPUS_A),
    ("u-bgh-b", "bgh_b@demo.vn", "BGH Cơ sở B (chưa ủy quyền)", "bgh", None, None, CAMPUS_B),
    ("u-dept-head", "dept_head@demo.vn", "Tổ trưởng Toán", "dept_head", "t-010", "Toán", CAMPUS_A),
    ("u-dept-head-van", "dept_head_van@demo.vn", "Tổ trưởng Văn", "dept_head", "t-011", "Văn", CAMPUS_A),
    ("u-teacher", "teacher@demo.vn", "Giáo viên Mẫu (Toán, A)", "teacher", "t-001", "Toán", CAMPUS_A),
    ("u-teacher2", "teacher2@demo.vn", "Giáo viên Toán 2 (A)", "teacher", "t-002", "Toán", CAMPUS_A),
    ("u-teacher-van", "teacher_van@demo.vn", "Giáo viên Văn (A)", "teacher", "t-003", "Văn", CAMPUS_A),
    ("u-teacher-b", "teacher_b@demo.vn", "Giáo viên Toán (B)", "teacher", "t-004", "Toán", CAMPUS_B),
    ("u-admin", "admin@demo.vn", "Điều phối viên Mẫu", "admin", None, None, None),
]

# Vai trò phụ (màn S0 chọn vai trò): thành viên BGH cơ sở A vẫn đứng lớp, nên có thêm vai trò giáo viên.
DEV_EXTRA_ROLES = {"u-bgh": ["teacher"]}

DEV_DELEGATION_ID = "dlg-dev-bgh-a"

# Thời khóa biểu MẪU cho dev (bảng timetable_slots): (user_id, class_id, subject, weekday 1=T2..6=T7, period, room).
# Dữ liệu thật do T-025 nạp sau. Thiết kế để thử bố trí theo tiết: u-teacher (Toán, nghỉ) dạy T2 tiết 1 và 3, T4 tiết 2,
# T6 tiết 4; u-teacher2 bận T2 tiết 1 (trùng lịch, thử bố trí sẽ bị chặn) nhưng rảnh các tiết còn lại; u-teacher-van
# (Văn) rảnh cả bốn tiết trên.
DEV_TIMETABLE = [
    ("u-teacher", "6A", "Toán", 1, 1, "P101"),
    ("u-teacher", "7A", "Toán", 1, 3, "P203"),
    ("u-teacher", "6A", "Toán", 3, 2, "P101"),
    ("u-teacher", "7A", "Toán", 5, 4, "P203"),
    ("u-teacher2", "8A", "Toán", 1, 1, "P305"),
    ("u-teacher2", "8B", "Toán", 2, 2, "P306"),
    ("u-teacher-van", "6A", "Văn", 1, 2, "P101"),
    ("u-teacher-van", "7A", "Văn", 4, 1, "P203"),
    ("u-teacher-b", "6C", "Toán", 1, 1, "B101"),
]


def seed_dev_users(session: Session, today: date | None = None) -> list[str]:
    """Thêm cơ sở, tài khoản và ủy quyền mẫu chưa có; trả về email vừa tạo. Không tự commit."""
    for campus_id, name in DEV_CAMPUSES:
        if session.get(Campus, campus_id) is None:
            session.add(Campus(id=campus_id, tenant_id=DEV_TENANT_ID, name=name))
    session.flush()

    existing = set(session.scalars(select(User.email).where(User.email.in_([u[1] for u in DEV_USERS]))))
    created = []
    for user_id, email, name, role, teacher_id, department, campus_id in DEV_USERS:
        if email in existing:
            continue
        session.add(
            User(
                id=user_id,
                tenant_id=DEV_TENANT_ID,
                email=email,
                name=name,
                role=role,
                teacher_id=teacher_id,
                department=department,
                campus_id=campus_id,
                password_hash=hash_password(DEV_PASSWORD),
            )
        )
        created.append(email)
    session.flush()

    if session.get(Delegation, DEV_DELEGATION_ID) is None:
        start = today or clock.today()
        session.add(
            Delegation(
                id=DEV_DELEGATION_ID,
                tenant_id=DEV_TENANT_ID,
                principal_id="u-principal",
                delegate_id="u-bgh",
                campus_id=CAMPUS_A,
                valid_from=start,
                valid_to=start + timedelta(days=365),
            )
        )
        session.flush()
    seed_dev_timetable(session)
    seed_dev_exams(session)
    return created


# Lịch kiểm tra TỔNG HỢP cho dev (bảng exam_slots): (lớp, ngày, tiết, môn). TKB thật không có lịch kiểm tra.
DEV_EXAMS = [
    ("7A", date(2026, 11, 26), 3, "Toán"),
    ("7B", date(2026, 11, 27), 2, "Văn"),
    ("8A", date(2026, 12, 3), 1, "Toán"),
]


def seed_dev_exams(session: Session) -> int:
    """Thêm lịch kiểm tra mẫu chưa có; chạy lặp lại an toàn. Không tự commit."""
    added = 0
    for class_id, day, period, subject in DEV_EXAMS:
        exam_id = f"exam-{class_id}-{day.isoformat()}-{period}"
        if session.get(ExamSlot, exam_id) is None:
            session.add(
                ExamSlot(
                    id=exam_id, tenant_id=DEV_TENANT_ID, class_id=class_id, date=day, period=period, subject=subject
                )
            )
            added += 1
    session.flush()
    return added


def seed_dev_timetable(session: Session) -> int:
    """Thêm thời khóa biểu mẫu chưa có; trả về số tiết vừa thêm. Chạy lặp lại an toàn. Không tự commit."""
    added = 0
    for user_id, class_id, subject, weekday, period, room in DEV_TIMETABLE:
        slot_id = f"slot-{user_id}-{weekday}-{period}"
        if session.get(TimetableSlot, slot_id) is None:
            session.add(
                TimetableSlot(
                    id=slot_id,
                    tenant_id=DEV_TENANT_ID,
                    teacher_id=user_id,
                    class_id=class_id,
                    subject=subject,
                    weekday=weekday,
                    period=period,
                    room=room,
                )
            )
            added += 1
    session.flush()
    return added


def main() -> int:
    if get_settings().app_env == "production":
        print("Từ chối: seed tài khoản mẫu không được chạy khi APP_ENV=production.", file=sys.stderr)
        return 1
    with Session(get_engine()) as session:
        created = seed_dev_users(session)
        session.commit()
    print(f"Tenant {DEV_TENANT_ID}: tạo {len(created)} tài khoản mới, bỏ qua {len(DEV_USERS) - len(created)} đã có.")
    print(f"Mật khẩu dev chung cho mọi tài khoản mẫu: {DEV_PASSWORD}  (CHỈ DÙNG Ở DEV)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
