"""Khóa thời khóa biểu trên Postgres THẬT (nhóm datachange): hai giao dịch bị tuần tự hóa.

Chỉ chạy khi có P069_TEST_PG_URL (vd postgresql+psycopg://p069:p069@127.0.0.1:55454/p069); không thì bỏ qua. Test tạo
bảng bằng metadata rồi xóa đi, nên chỉ trỏ vào DB thử."""

import os
import threading
import time
from datetime import date

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from src.db.base import Base
from src.db.models import Case, CasePeriod, TimetableSlot, User
from src.services import datachange, periods
from src.services.timetable_lock import lock_key

PG_URL = os.environ.get("P069_TEST_PG_URL")
pytestmark = pytest.mark.skipif(not PG_URL, reason="cần P069_TEST_PG_URL trỏ tới Postgres thử")


@pytest.fixture
def pg():
    engine = create_engine(PG_URL)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_a_second_transaction_waits_for_the_first_one(pg):
    with Session(pg) as first, Session(pg) as other:
        datachange._lock_tenant(first, "t1")
        assert other.scalar(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": lock_key("t1")}) is False
        assert other.scalar(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": lock_key("t2")}) is True  # trường khác
        other.rollback()
        first.rollback()
        assert other.scalar(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": lock_key("t1")}) is True


def test_leave_periods_wait_for_a_revert_and_never_point_at_a_deleted_row(pg):
    """Quản trị hoàn tác (xóa dòng lịch) đúng lúc đơn nghỉ được gửi: sinh tiết phải chờ hoàn tác commit, rồi đọc lịch
    mới, nên không có CasePeriod trỏ tới dòng đã xóa."""
    with Session(pg) as s:
        s.add(User(id="u1", tenant_id="t1", email="u1@x.vn", name="Giáo viên Một", role="teacher", password_hash="x"))
        s.flush()
        s.add_all(
            [
                TimetableSlot(
                    id="old",
                    tenant_id="t1",
                    teacher_id="u1",
                    class_id="6A",
                    subject="Toán",
                    weekday=1,
                    period=1,
                    valid_from=date(2026, 9, 1),
                    valid_to=date(2026, 12, 13),
                ),
                TimetableSlot(
                    id="new",
                    tenant_id="t1",
                    teacher_id="u1",
                    class_id="6A",
                    subject="Toán",
                    weekday=1,
                    period=1,
                    valid_from=date(2026, 12, 14),
                ),
            ]
        )
        s.add(Case(id="c1", tenant_id="t1", requester_id="u1", leave_type="annual", state="submitted",
                   date_from=date(2026, 12, 14), date_to=date(2026, 12, 14), reason="x"))  # fmt: skip
        s.commit()

    done = threading.Event()

    def submit():
        with Session(pg) as s:
            periods.generate_for_case(s, s.get(Case, "c1"))
            s.commit()
        done.set()

    with Session(pg) as admin:  # "hoàn tác": lấy khóa, xóa dòng mới, mở lại dòng cũ
        datachange._lock_tenant(admin, "t1")
        worker = threading.Thread(target=submit)
        worker.start()
        time.sleep(0.5)
        assert not done.is_set()  # sinh tiết đang chờ khóa
        admin.delete(admin.get(TimetableSlot, "new"))
        admin.flush()
        admin.get(TimetableSlot, "old").valid_to = None
        admin.commit()
    worker.join(10)
    assert done.is_set()
    with Session(pg) as s:
        ids = [p.slot_id for p in s.query(CasePeriod).filter(CasePeriod.case_id == "c1")]
    assert ids == ["old"], ids
