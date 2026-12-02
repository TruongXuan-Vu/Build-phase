"""Postgres: pg_advisory_xact_lock (tự nhả khi commit hay rollback); câu đọc sau khi có khóa thấy mọi thay đổi đã commit
trước đó (READ COMMITTED). SQLite (test) đã tuần tự hóa việc ghi ở mức file nên bỏ qua.
"""

from __future__ import annotations

import hashlib

from sqlalchemy import text
from sqlalchemy.orm import Session


def lock_key(tenant_id: str) -> int:
    return int.from_bytes(hashlib.sha256(f"timetable:{tenant_id}".encode()).digest()[:8], "big", signed=True)


def lock_timetable(session: Session, tenant_id: str) -> None:
    if session.get_bind().dialect.name != "postgresql":
        return
    session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": lock_key(tenant_id)})
