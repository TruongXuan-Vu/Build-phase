"""Fixture cho test API (Quy trình v2): app thật + SQLite trong bộ nhớ + người dùng hai tenant, hai cơ sở, hai tổ."""

from datetime import date, timedelta

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from src.core import clock
from src.core.security import create_access_token, hash_password
from src.db.base import Base, get_session
from src.db.models import Campus, Delegation, TimetableSlot, User

_HASH = hash_password("mat-khau-test")

# id -> (tenant, role, department, campus_id)
USERS = {
    # tenant t1: cơ sở A có tổ Toán và Văn; cơ sở B có một giáo viên tổ Toán
    "u-teacher": ("t1", "teacher", "Toán", "campus-a"),
    "u-teacher2": ("t1", "teacher", "Toán", "campus-a"),
    "u-teacher-van": ("t1", "teacher", "Văn", "campus-a"),
    "u-teacher-b": ("t1", "teacher", "Toán", "campus-b"),
    "u-teacher3": ("t1", "teacher", "Toán", "campus-a"),  # người thứ ba cùng tổ, cùng cơ sở A
    "u-head": ("t1", "dept_head", "Toán", "campus-a"),
    "u-head-van": ("t1", "dept_head", "Văn", "campus-a"),
    "u-head-nodept": ("t1", "dept_head", None, "campus-a"),
    "u-principal": ("t1", "principal", None, None),
    "u-bgh-a": ("t1", "bgh", None, "campus-a"),
    "u-bgh-a2": ("t1", "bgh", None, "campus-a"),
    "u-bgh-b": ("t1", "bgh", None, "campus-b"),
    "u-admin": ("t1", "admin", None, None),
    # tenant t2
    "u-teacher-t2": ("t2", "teacher", "Toán", "campus-t2"),
    "u-head-t2": ("t2", "dept_head", "Toán", "campus-t2"),
    "u-principal-t2": ("t2", "principal", None, None),
    "u-bgh-t2": ("t2", "bgh", None, "campus-t2"),
}

CAMPUSES = [("campus-a", "t1", "Cơ sở A"), ("campus-b", "t1", "Cơ sở B"), ("campus-t2", "t2", "Cơ sở t2")]

MON, TUE, FRI = "2026-11-23", "2026-11-24", "2026-11-27"  # T2, T3, T6


@pytest.fixture(autouse=True)
def set_today(monkeypatch):
    """Cố định "hôm nay" (giờ Việt Nam) SAU mọi ngày dùng trong test, để người thay báo xong được các tiết mẫu. Trả hàm
    `set_today(ngày)` để đổi trong test (kiểm tra báo hoàn thành sớm hơn ngày dạy)."""
    state = {"today": date(2026, 12, 31)}
    monkeypatch.setattr(clock, "today", lambda: state["today"])

    def _set(day):
        state["today"] = day if isinstance(day, date) else date.fromisoformat(day)

    return _set


@pytest.fixture
def engine():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        s.add_all(Campus(id=cid, tenant_id=t, name=name) for cid, t, name in CAMPUSES)
        s.flush()
        s.add_all(
            User(
                id=uid,
                tenant_id=t,
                email=f"{uid}@x.vn",
                name=uid,
                role=r,
                department=d,
                campus_id=c,
                password_hash=_HASH,
            )
            for uid, (t, r, d, c) in USERS.items()
        )
        s.commit()
    return engine


@pytest.fixture
def app(engine):
    from src.main import app

    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def _session():
        with factory() as s:
            yield s

    app.dependency_overrides[get_session] = _session
    yield app
    app.dependency_overrides.clear()


@pytest.fixture
def auth():
    def _headers(user_id: str) -> dict:
        tenant, role = USERS[user_id][:2]
        token = create_access_token(user_id=user_id, tenant_id=tenant, role=role)
        return {"Authorization": f"Bearer {token}"}

    return _headers


@pytest_asyncio.fixture
async def client(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture
def grant(engine):
    """Cấp ủy quyền trực tiếp vào DB (để dựng cả trường hợp đã hết hạn hoặc bị thu hồi). Trả về id."""

    def _grant(
        delegate="u-bgh-a", campus="campus-a", start=-1, end=30, revoked=False, tenant="t1", principal="u-principal"
    ):
        today = clock.today()
        with Session(engine) as s:
            d = Delegation(
                id=f"d-{delegate}-{campus}-{start}-{end}-{int(revoked)}",
                tenant_id=tenant,
                principal_id=principal,
                delegate_id=delegate,
                campus_id=campus,
                valid_from=today + timedelta(days=start),
                valid_to=today + timedelta(days=end),
                revoked_at=clock.now() if revoked else None,
            )
            s.add(d)
            s.commit()
            return d.id

    return _grant


@pytest.fixture
def timetable(engine):
    """Thêm tiết vào thời khóa biểu: timetable([(teacher_id, class_id, subject, weekday, period), ...]) (tenant t1)."""

    def _add(rows):
        with Session(engine) as s:
            s.add_all(
                TimetableSlot(
                    id=f"slot-{teacher}-{weekday}-{period}-{class_id}",
                    tenant_id="t1",
                    teacher_id=teacher,
                    class_id=class_id,
                    subject=subject,
                    weekday=weekday,
                    period=period,
                )
                for teacher, class_id, subject, weekday, period in rows
            )
            s.commit()

    return _add


@pytest.fixture
def new_case(client, auth):
    """Tạo một draft qua API, trả về JSON của ca."""

    async def _create(owner="u-teacher", date_from=MON, date_to=TUE, urgent=False, **extra):
        body = {"leave_type": "annual", "date_from": date_from, "date_to": date_to, "reason": "Việc gia đình",
                "urgent": urgent, **extra}  # fmt: skip
        r = await client.post("/api/v1/cases", json=body, headers=auth(owner))
        assert r.status_code == 201, r.text
        return r.json()

    return _create


OFF_TOP_NOTE = "Người này phù hợp hơn theo thực tế của tổ"  # chọn lệch gợi ý đứng đầu thì bắt buộc có lý do


class Flow:
    """Gói các lời gọi API để test đọc như kịch bản. Mọi hàm nhận `case` (dict có id, version) và trả JSON mới."""

    API = "/api/v1/cases"

    def __init__(self, client, auth):
        self.c, self.auth = client, auth

    async def _post(self, case, path, who, body, expect, version=None):
        r = await self.c.post(
            f"{self.API}/{case['id']}{path}",
            json={**body, "version": version or case["version"]},
            headers=self.auth(who),
        )
        assert r.status_code == expect, f"{path} by {who}: {r.status_code} {r.text}"
        return r.json()

    async def get(self, case, who="u-principal", expect=200):
        r = await self.c.get(f"{self.API}/{case['id']}", headers=self.auth(who))
        assert r.status_code == expect, r.text
        return r.json()

    async def submit(self, case, who="u-teacher", expect=200, version=None):
        return await self._post(case, "/submit", who, {}, expect, version)

    async def decide(self, case, who, action="approve", note=None, expect=200, version=None):
        return await self._post(case, "/decision", who, {"action": action, "note": note}, expect, version)

    async def assign(self, case, teacher="u-teacher2", who="u-head", expect=200, version=None, note=OFF_TOP_NOTE):
        """`note` mặc định là một lý do chọn lệch để test không phụ thuộc người đứng đầu gợi ý; `note=None` để thử thiếu lý do."""
        return await self._post(case, "/assignment", who, {"teacher_id": teacher, "note": note}, expect, version)

    async def assign_periods(self, case, assignments, who="u-head", expect=200, version=None):
        """Bố trí theo tiết: assignments = [{period_id, teacher_id} | {period_id, makeup_date?, note?}].

        Mục có người thay mà chưa có `note` được thêm lý do mặc định (xem `assign`); đưa `note: None` để giữ thiếu lý do."""
        items = [
            {"note": OFF_TOP_NOTE, **a} if a.get("teacher_id") and "note" not in a else a for a in assignments
        ]
        return await self._post(case, "/assignment", who, {"assignments": items}, expect, version)

    async def done(self, case, who, expect=200, version=None, period_ids=None, makeup_date=None):
        body = {} if period_ids is None else {"period_ids": period_ids}
        if makeup_date is not None:  # bắt buộc khi người điều phối xác nhận tiết dạy bù (nếu tiết chưa có ngày)
            body["makeup_date"] = makeup_date
        return await self._post(case, "/report-done", who, body, expect, version)

    async def exempt(self, case, who, reason="Có việc gia đình đột xuất", expect=200, version=None, period_ids=None):
        body = {"reason": reason, **({} if period_ids is None else {"period_ids": period_ids})}
        return await self._post(case, "/exemption", who, body, expect, version)

    async def resolve(
        self, case, who, option, teacher=None, note=None, expect=200, version=None, period_ids=None, makeup_date=None
    ):
        if option == "replace" and note is None:
            note = OFF_TOP_NOTE
        body = {"option": option, "teacher_id": teacher, "note": note, "makeup_date": makeup_date}
        if period_ids is not None:
            body["period_ids"] = period_ids
        return await self._post(case, "/exemption/resolve", who, body, expect, version)

    async def makeup(self, case, who="u-head", note=None, expect=200, version=None, makeup_date=None):
        return await self._post(case, "/makeup", who, {"note": note, "makeup_date": makeup_date}, expect, version)

    async def patch(self, case, who="u-teacher", expect=200, **fields):
        r = await self.c.patch(
            f"{self.API}/{case['id']}", json={"version": case["version"], **fields}, headers=self.auth(who)
        )
        assert r.status_code == expect, r.text
        return r.json()

    async def cancel(self, case, who="u-teacher", expect=200):
        r = await self.c.delete(
            f"{self.API}/{case['id']}", headers={**self.auth(who), "If-Match": str(case["version"])}
        )
        assert r.status_code == expect, r.text
        return r.json()

    async def audit(self, case, who="u-principal"):
        r = await self.c.get(f"{self.API}/{case['id']}/audit", headers=self.auth(who))
        assert r.status_code == 200, r.text
        return r.json()

    async def to_awaiting_substitute(self, owner="u-teacher", approver="u-principal", **create):
        """Dựng nhanh: tạo -> gửi -> duyệt, trả ca đang awaiting_substitute."""
        case = await self._create(owner, **create)
        case = await self.submit(case, owner)
        return await self.decide(case, approver)

    async def to_substitute_assigned(self, owner="u-teacher", substitute="u-teacher2", coordinator="u-head", **create):
        case = await self.to_awaiting_substitute(owner, **create)
        return await self.assign(case, substitute, coordinator)

    async def _create(self, owner, date_from=MON, date_to=TUE, urgent=False):
        body = {
            "leave_type": "annual",
            "date_from": date_from,
            "date_to": date_to,
            "reason": "Việc gia đình",
            "urgent": urgent,
        }
        r = await self.c.post(self.API, json=body, headers=self.auth(owner))
        assert r.status_code == 201, r.text
        return r.json()


@pytest.fixture
def flow(client, auth):
    return Flow(client, auth)
