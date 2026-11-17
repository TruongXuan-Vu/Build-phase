"""Seed dữ liệu MẪU cho môi trường dev: `python scripts/seed_dev_users.py`.

CẢNH BÁO: mật khẩu bên dưới là dữ liệu dev công khai trong repo, KHÔNG dùng cho production.
Script từ chối chạy khi APP_ENV=production. Chạy lặp lại an toàn (bỏ qua dòng đã có).
Cần đã chạy `alembic upgrade head`.

Quy trình v2: 1 hiệu trưởng (cấp trường); 2 thành viên BGH (cơ sở A và B); tổ trưởng; giáo viên ở hai tổ Toán/Văn
và hai cơ sở. Không còn tài khoản giáo vụ (registrar). Bảng cơ sở và ủy quyền mẫu thêm ở nhánh campuses-delegations.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from src.config import get_settings  # noqa: E402
from src.core.security import hash_password  # noqa: E402
from src.db.base import get_engine  # noqa: E402
from src.db.models import User  # noqa: E402

DEV_TENANT_ID = "demo-school"
DEV_PASSWORD = "dev-only-password"  # dữ liệu dev, ai cũng đọc được trong repo

CAMPUS_A, CAMPUS_B = "campus-a", "campus-b"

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


def seed_dev_users(session: Session) -> list[str]:
    """Thêm tài khoản mẫu chưa có; trả về email vừa tạo. Không tự commit."""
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
    return created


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
