"""Seed trường MẪU đầy đủ cho giao diện v2 trên máy cá nhân: `python scripts/seed_local_demo.py` (scripts/dev.sh gọi sẵn).

Cần đã `alembic upgrade head` trên một DB riêng (dev.sh dùng `p069_v2`). Từ chối chạy khi APP_ENV=production. Chạy lặp lại
an toàn: tài khoản và tiết đã có thì bỏ qua; trường đã có đơn nghỉ bất kỳ thì không thêm đơn mẫu.

Nguồn là scripts/data/demo_school.json: 42 giáo viên và 16 lớp, tên đều bịa. Mật khẩu chung `dev-only-password` (công khai
trong repo). Tài khoản có tên: teacher@ và dept_head@ (cùng tổ Ngữ văn), bgh@, principal@, admin@ (đuôi demo.vn); các giáo
viên còn lại là gvNN@demo.vn. gv07@ là tổ trưởng Toán; tổ khác chưa có tổ trưởng nên Ban Giám hiệu điều phối thay.
Ô không có giáo viên đứng lớp (chào cờ, tự học, ôn học sinh giỏi) không vào thời khóa biểu.

Đơn mẫu đi qua service thật, ngày tính từ hôm nay của máy chủ:
1. teacher@ đã nghỉ một ngày gần đây, mọi tiết có người dạy thay và đã xong.
2. Một giáo viên Ngữ văn đã được duyệt nghỉ, còn một tiết chưa có người.
3. Một giáo viên Ngữ văn đang chờ duyệt, dept_head@ đã chuẩn bị phương án.
4. Một giáo viên Ngữ văn nghỉ, teacher@ được bố trí dạy thay một tiết, còn hạn trả lời, có ghi chú bàn giao.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable, Iterable
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from scripts.seed_dev_users import DEV_CAMPUSES, DEV_PASSWORD, DEV_TENANT_ID  # noqa: E402
from scripts.seed_timetable import seed_timetable  # noqa: E402
from src.config import get_settings  # noqa: E402
from src.core import clock  # noqa: E402
from src.core import period_fsm as pf  # noqa: E402
from src.core.approval_config import from_pack  # noqa: E402
from src.core.auth import CurrentUser  # noqa: E402
from src.core.fsm import COMPLETED  # noqa: E402
from src.core.security import hash_password  # noqa: E402
from src.db.base import get_engine  # noqa: E402
from src.db.models import Campus, Case, CasePeriod, User  # noqa: E402
from src.packs.loader import get_pack  # noqa: E402
from src.services import cases as svc  # noqa: E402
from src.services import cover, handover, periods, suggestions  # noqa: E402
from src.services.calendar import teaching_days  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "data" / "demo_school.json"
VALID_FROM = date(2026, 11, 30)
CAMPUS = DEV_CAMPUSES[0]

SUBJECTS = {
    "toan": "Toán",
    "van": "Ngữ văn",
    "anh": "Tiếng Anh",
    "khtn": "Khoa học tự nhiên",
    "sudia": "Lịch sử và Địa lí",
    "gdcd": "Giáo dục công dân",
    "gdtc": "Giáo dục thể chất",
    "nt": "Nghệ thuật",
    "cn": "Công nghệ",
    "tin": "Tin học",
    "hdtn": "Hoạt động trải nghiệm, hướng nghiệp",
    "ndgd": "Nội dung giáo dục địa phương",
}

TEACHER, DEPT_HEAD = "gv21", "gv18"
NAMED_LOGINS = {TEACHER: "teacher", DEPT_HEAD: "dept_head"}
DEPT_HEADS = {DEPT_HEAD, "gv07"}
OFFICE = [
    ("principal", "Tạ Minh Khuê"),
    ("bgh", "Lục Bảo Quân"),
    ("admin", "Khuất Kỳ Phụng"),
]


def load_fixture() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def seed_accounts(s: Session, data: dict) -> int:
    campus_id, campus_name = CAMPUS
    if s.get(Campus, campus_id) is None:
        s.add(Campus(id=campus_id, tenant_id=DEV_TENANT_ID, name=campus_name))
        s.flush()
    people = [
        {
            "id": f"u-{t['id']}",
            "email": f"{NAMED_LOGINS.get(t['id'], t['id'])}@demo.vn",
            "name": t["name"],
            "role": "dept_head" if t["id"] in DEPT_HEADS else "teacher",
            "teacher_id": t["id"],
            "department": t["dept"],
            "campus_id": campus_id,
        }
        for t in data["teachers"]
    ] + [{"id": f"u-{role}", "email": f"{role}@demo.vn", "name": name, "role": role} for role, name in OFFICE]
    owner = {
        email: user_id
        for email, user_id in s.execute(select(User.email, User.id).where(User.email.in_([p["email"] for p in people])))
    }
    if taken := sorted(p["email"] for p in people if owner.get(p["email"], p["id"]) != p["id"]):
        raise SystemExit(
            f"DB này đã có {', '.join(taken)} của bộ dữ liệu mẫu khác. Hãy seed vào một DB riêng (scripts/dev.sh dùng p069_v2)."
        )
    password_hash = hash_password(DEV_PASSWORD)
    new = [p for p in people if p["email"] not in owner]
    s.add_all(User(tenant_id=DEV_TENANT_ID, password_hash=password_hash, **p) for p in new)
    s.flush()
    return len(new)


def timetable_rows(data: dict) -> dict:
    return {
        "format_version": 1,
        "valid_from": VALID_FROM.isoformat(),
        "valid_to": None,
        "teachers": [],
        "slots": [
            {
                "teacher_id": teacher,
                "class_id": c["class"],
                "subject": SUBJECTS[c["subject"]],
                "weekday": c["day"],
                "period": c["period"],
            }
            for c in data["cells"]
            for teacher in c["teachers"]
        ],
    }


class _Demo:
    def __init__(self, s: Session):
        self.s = s
        self.pack = get_pack()
        self.cfg = from_pack(self.pack.model_dump())
        self.today = clock.local_now().date()
        self.leave_days: set[date] = set()
        self.teacher = self.user(f"u-{TEACHER}")
        self.head = self.user(f"u-{DEPT_HEAD}")
        self.principal = self.user("u-principal")
        self.bgh = self.user("u-bgh")
        teachers = s.scalars(
            select(User)
            .where(User.tenant_id == DEV_TENANT_ID, User.role == "teacher", User.id != self.teacher.id)
            .order_by(User.id)
        ).all()
        self.staff = [u.id for u in sorted(teachers, key=lambda u: u.department != self.head.department)]
        self.colleagues = [self.user(u.id) for u in teachers if u.department == self.head.department]

    def user(self, user_id: str) -> CurrentUser:
        u = self.s.get(User, user_id)
        return CurrentUser(
            id=u.id, tenant_id=u.tenant_id, email=u.email, name=u.name, role=u.role, teacher_id=u.teacher_id,
            department=u.department, campus_id=u.campus_id,
        )  # fmt: skip

    def lessons(self, who: CurrentUser, day: date) -> list:
        return [
            x
            for x in periods.teacher_slots(self.s, DEV_TENANT_ID, who.id)
            if x.weekday == day.isoweekday() and periods.slot_valid_on(x, day)
        ]

    def first(
        self, people: list[CurrentUser], days: Iterable[date], suits: Callable[[CurrentUser, date], bool]
    ) -> tuple[CurrentUser, date]:
        for day in days:
            for who in people:
                if day not in self.leave_days and suits(who, day):
                    people.remove(who)
                    self.leave_days.add(day)
                    return who, day
        raise SystemExit("Không tìm được ngày phù hợp cho đơn mẫu: kiểm tra lịch nghỉ lễ và ngày của máy")

    def submit(self, who: CurrentUser, leave_type: str, day: date, reason: str, *, urgent: bool = False) -> Case:
        case = svc.create_draft(
            self.s, who, leave_type=leave_type, date_from=day, date_to=day, reason=reason, urgent=urgent, config=self.cfg
        )
        return svc.submit(self.s, who, case.id, case.version, self.cfg)

    def approve(self, case: Case, approver: CurrentUser) -> list[CasePeriod]:
        svc.decide(self.s, approver, case.id, action="approve", version=case.version, config=self.cfg)
        return periods.list_periods(self.s, case)

    def picks(self, case: Case, rows: list[CasePeriod]) -> list[svc.Assignment]:
        """Người đứng đầu gợi ý cho từng tiết; không có gợi ý (hoặc gợi ý là teacher@) thì người khác đang trống tiết."""
        tops = suggestions.suggest_for_periods(self.s, case, rows, self.cfg, self.pack).suggestions
        out = []
        for p in rows:
            top = tops[p.id].teacher
            if top is not None and top.id != self.teacher.id:
                out.append(svc.Assignment(p.id, top.id))
                continue
            free = next(i for i in self.staff if i != case.requester_id and periods.find_conflict(self.s, p, i) is None)
            out.append(svc.Assignment(p.id, free, note="Không có người cùng môn trống tiết, nhờ trông lớp"))
        return out

    def assign(self, case: Case, items: list[svc.Assignment]) -> None:
        svc.assign_substitute(self.s, self.head, case.id, version=case.version, assignments=items, config=self.cfg)

    def coming(self, days_ahead: int) -> list[date]:
        return teaching_days(self.today + timedelta(days=days_ahead), self.today + timedelta(days=days_ahead + 30))

    def finished(self) -> str:
        past = reversed(teaching_days(VALID_FROM, self.today - timedelta(days=1)))
        _, day = self.first([self.teacher], past, lambda who, d: bool(self.lessons(who, d)))
        case = self.submit(self.teacher, "sick", day, "Sốt cao phải đi khám, gửi đơn bổ sung", urgent=True)
        rows = self.approve(case, self.principal)
        self.assign(case, self.picks(case, rows))
        cover.sweep(self.s, DEV_TENANT_ID, config=self.cfg)
        if case.state != COMPLETED:
            raise SystemExit(f"Đơn mẫu ngày {day:%d/%m} chưa hoàn tất (đang ở {case.state})")
        return f"teacher@ đã nghỉ ốm {day:%d/%m}: {len(rows)} tiết đều có người dạy thay, ĐÃ XONG"

    def short_one(self) -> str:
        who, day = self.first(self.colleagues, self.coming(2), lambda w, d: len(self.lessons(w, d)) >= 2)
        case = self.submit(who, "sick", day, "Khám sức khỏe theo lịch hẹn")
        rows = self.approve(case, self.bgh)
        self.assign(case, self.picks(case, rows)[:-1])
        left = [p for p in periods.list_periods(self.s, case) if p.status == pf.OPEN]
        return (
            f"{who.name} nghỉ {day:%d/%m}: ĐÃ DUYỆT, còn {len(left)} tiết CHƯA CÓ NGƯỜI "
            f"(lớp {left[0].class_id} tiết {left[0].period}; dept_head@ bố trí)"
        )

    def waiting(self) -> str:
        who, day = self.first(self.colleagues, self.coming(4), lambda w, d: len(self.lessons(w, d)) >= 2)
        case = self.submit(who, "personal", day, "Việc gia đình")
        rows = periods.list_periods(self.s, case)
        items = self.picks(case, rows)
        svc.plan(self.s, self.head, case.id, version=case.version, assignments=items, config=self.cfg)
        return f"{who.name} xin nghỉ {day:%d/%m}: CHỜ DUYỆT, đã có phương án cho {len(rows)} tiết (bgh@, principal@ duyệt)"

    def covered_by_teacher(self) -> str:
        busy = {d: {x.period for x in self.lessons(self.teacher, d)} for d in self.coming(6)}

        def fits(lesson, day: date) -> bool:
            return lesson.subject == SUBJECTS["van"] and lesson.period not in busy[day]

        who, day = self.first(self.colleagues, busy, lambda w, d: any(fits(x, d) for x in self.lessons(w, d)))
        case = self.submit(who, "personal", day, "Dự lễ tốt nghiệp của con")
        rows = self.approve(case, self.bgh)
        mine = next(p for p in rows if fits(p, day))
        hers = svc.Assignment(mine.id, self.teacher.id, note="Cùng dạy Ngữ văn và trống tiết này")
        self.assign(case, [hers if x.period_id == mine.id else x for x in self.picks(case, rows)])
        note = handover.NoteInput(
            period_id=mine.id,
            lesson_title="Luyện tập viết đoạn văn",
            content="Chữa bài tập trong sách giáo khoa, gọi hai em đọc đoạn văn của mình",
            homework="Hoàn thiện đoạn văn vào vở",
            remarks="Thu vở cuối tiết, để trên bàn giáo viên",
        )
        handover.save_notes(self.s, who, case.id, [note], self.cfg)
        return (
            f"{who.name} nghỉ {day:%d/%m}: teacher@ DẠY THAY lớp {mine.class_id} tiết {mine.period}, còn hạn trả lời, "
            "có ghi chú bàn giao"
        )


def seed_cases(s: Session) -> list[str]:
    if s.scalars(select(Case.id).where(Case.tenant_id == DEV_TENANT_ID)).first():
        return []
    demo = _Demo(s)
    return [demo.finished(), demo.short_one(), demo.waiting(), demo.covered_by_teacher()]


def seed_local_demo(s: Session) -> tuple[int, int, list[str]]:
    """Trả (số tài khoản thêm, số tiết thêm, mô tả từng đơn đã tạo). Không tự commit."""
    data = load_fixture()
    users = seed_accounts(s, data)
    slots = seed_timetable(s, timetable_rows(data), tenant_id=DEV_TENANT_ID, campus=CAMPUS)["slots"]
    return users, slots, seed_cases(s)


def main() -> int:
    if get_settings().app_env == "production":
        print("Từ chối: seed dữ liệu mẫu không được chạy khi APP_ENV=production.", file=sys.stderr)
        return 1
    with Session(get_engine()) as session:
        users, slots, cases = seed_local_demo(session)
        session.commit()
    print(f"Trường mẫu: thêm {users} tài khoản, {slots} dòng thời khóa biểu.")
    if not cases:
        print("Đã có đơn nghỉ: không thêm đơn mẫu.")
    for line in cases:
        print("-", line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
