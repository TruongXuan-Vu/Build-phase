"""Thêm tài khoản Quản trị cho một trường đã nạp: `python scripts/add_admin.py --email quantri@demo.vn --name "Quản trị"`.

DB lấy từ DATABASE_URL (bản trên máy ảo: chạy qua deploy/with_school_db.sh). Mật khẩu ngẫu nhiên ghi vào file `--credentials`
(cục bộ, đã gitignore), không in ra màn hình. Tài khoản đã có thì không đổi gì.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from scripts.seed_school import DATA_DIR, save_credentials  # noqa: E402
from src.core.security import hash_password, new_password  # noqa: E402
from src.db.base import get_engine  # noqa: E402
from src.db.models import User  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--email", required=True, help="tên đăng nhập")
    p.add_argument("--name", required=True, help="tên hiển thị")
    p.add_argument("--tenant", default="truong", help="mã trường trong DB")
    p.add_argument("--credentials", type=Path, default=DATA_DIR / "school_credentials.local.csv")
    args = p.parse_args(argv)
    email = args.email.strip().lower()
    with Session(get_engine()) as session:
        if session.scalar(select(User).where(User.tenant_id == args.tenant)) is None:
            print(f"Chưa có trường {args.tenant!r} trong DB: nạp bằng scripts/seed_school.py trước.", file=sys.stderr)
            return 1
        if session.scalar(select(User).where(User.email == email)):
            print("Tài khoản đã có, không đổi gì.")
            return 0
        password = new_password()
        session.add(
            User(id=f"u-{email.split('@')[0]}", tenant_id=args.tenant, email=email, name=args.name, role="admin",
                 password_hash=hash_password(password))  # fmt: skip
        )
        session.flush()
        save_credentials(args.credentials, [(email, args.name, password)])
        session.commit()
    print(f"Đã thêm tài khoản Quản trị {email}. Mật khẩu ở {args.credentials}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
