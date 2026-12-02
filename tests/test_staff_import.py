"""Dữ liệu trường cho production: đọc bảng phân công, chức vụ, gắn tên tắt của thời khóa biểu vào người, nạp vào DB.

Dùng file TỔNG HỢP với tên giả (dựng bằng xlwt và zipfile), KHÔNG dùng file thật. Cần requirements-dev.txt (xlrd, xlwt).
"""

import csv
import json
import zipfile
from datetime import date
from pathlib import Path

import pytest

xlwt = pytest.importorskip("xlwt")
pytest.importorskip("xlrd")

from sqlalchemy import func, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from scripts import import_school, seed_school  # noqa: E402
from src.core.security import verify_password  # noqa: E402
from src.db.models import TimetableSlot, User  # noqa: E402
from src.services import staff_import as si  # noqa: E402
from src.services import timetable_import as ti  # noqa: E402
from tests.test_cases.conftest import engine  # noqa: E402, F401  (fixture dùng lại)

# (họ tên, [(môn như trong bảng phân công, {lớp: số tiết})], chủ nhiệm)
PEOPLE = [
    ("Trần Văn An", [("NDGDDP", {"6A": 1})], None),
    ("Lê Thị Bình", [("HĐTN,HN", {"6B": 3})], None),
    ("Nguyễn Thị Lan A", [("Lịch sử", {"6A": 1.5})], "6A"),
    ("Nguyễn Thị Lan B", [("Địa lí", {"6A": 1.5, "6B": 1.5})], None),
    ("Phạm Văn Cường", [("Toán", {"6A": 4, "6B": 4}), ("Tin học", {"6A": 1})], "6B"),
    ("Hoàng Thu Oanh", [("Tiếng Anh", {"6A": 3})], None),
    ("Trịnh Thị Oanh", [("Tiếng Anh", {"6B": 3}), ("AI", {"6B": 1})], None),
    ("Đỗ Thị Dung", [("Vật lí", {"6A": 1}), ("Sinh học", {"6A": 1})], None),
    ("Vũ Văn Em", [("Sinh học", {"6B": 2})], None),
]
# Bảng chức vụ ghi sai tên một người (Oanh -> Yến): phải báo lệch tên, không gán nhầm
POSITIONS = [
    ("Trần Văn An", "HT"), ("Lê Thị Bình", "PHT"), ("Nguyễn Thị Lan A", "GV"), ("Nguyễn Thị Lan B", "GV"),
    ("Phạm Văn Cường", "GV\nTT KHTN"), ("Hoàng Thu Yến", "GV"), ("Trịnh Thị Oanh", "GV TT KHXH"),
    ("Đỗ Thị Dung", "GV TP KHTN"), ("Vũ Văn Em", "GV"),
]  # fmt: skip
SIGNATURE = "Nguyễn Văn Chữ Ký"


def build_assignment(path: Path) -> Path:
    wb = xlwt.Workbook()
    ws = wb.add_sheet("Kì 1 lần 2")
    ws.write(0, 0, "TRƯỜNG GIẢ ĐỊNH")
    for c, text in enumerate(["TT", "Họ và tên", "Dạy môn", "6A", "6B", "CN lớp", "Ghi chú"]):
        ws.write(2, c, text)
    r = 3
    for i, (name, subjects, homeroom) in enumerate(PEOPLE, start=1):
        for j, (subject, load) in enumerate(subjects):
            if j == 0:
                ws.write(r, 0, float(i))
                ws.write(r, 1, name)
                if homeroom:
                    ws.write(r, 5, homeroom)
            ws.write(r, 2, subject)
            for cls, n in load.items():
                ws.write(r, 3 + ["6A", "6B"].index(cls), float(n))
            r += 1
    ws.write(r, 0, "Cộng")
    ws.write(r, 3, 99.0)
    ws.write(r + 2, 1, SIGNATURE)  # chữ ký dưới dòng Cộng: không phải một giáo viên
    wb.add_sheet("Kì 1 lần 1").write(0, 0, "bản cũ")
    wb.save(str(path))
    return path


def build_timetable(path: Path) -> Path:
    """Một sheet, hai khối: sáng 5 tiết, chiều đánh số lại từ 1."""
    wb = xlwt.Workbook()
    ws = wb.add_sheet("TKB")
    for c, text in enumerate(["Thứ", "Tiết", "6A", None, "6B", None]):
        if text:
            ws.write(1, c, text)
    for c, text in enumerate(["Môn", "GV", "Môn", "GV"], start=2):
        ws.write(2, c, text)
    morning = [
        (2, 1, "Toán", "Cường", "T Anh", "Tr Oanh"),
        (None, 2, "T Anh", "H Oanh", "Toán", "Cường"),
        (None, 3, "LS&ĐL", "Lan A\nLanB", "LS&ĐL", "Lan  B"),  # hai người một ô; chữ phân biệt viết liền, thừa dấu cách
        (None, 4, "KHTN", "Dung-Em", "KHTN", "Em"),  # hai người nối bằng gạch; "Em" không được phân công KHTN lớp 6A
        (None, 5, "NDGD ĐP", "An", "HĐTNHN", "Bình"),
    ]
    afternoon = [
        (2, 1, "Tin học", "Cường", "T Anh", "Oanh"),  # "Oanh" trùng hai người: chỉ một người được phân công Tiếng Anh 6B
        (None, 2, "Toán", "Khoa", "Ôn Toán", "Cường"),  # "Khoa" không có trong danh sách
    ]
    r = 3
    for block in (morning, afternoon):
        if block is afternoon:
            ws.write(r, 0, "THỜI KHÓA BIỂU BUỔI CHIỀU")
            ws.write(r + 1, 2, "6A")
            ws.write(r + 1, 4, "6B")
            r += 2
        for day, period, m1, g1, m2, g2 in block:
            if day:
                ws.write(r, 0, float(day))
            ws.write(r, 1, float(period))
            for c, value in zip((2, 3, 4, 5), (m1, g1, m2, g2), strict=True):
                ws.write(r, c, value)
            r += 1
    wb.save(str(path))
    return path


def build_positions(path: Path) -> Path:
    """File Word tối thiểu: bảng quốc hiệu (không phải bảng người), bảng đang áp dụng, rồi bảng của lần phân công trước."""

    def cell(value):
        return "<w:tc>" + "".join(f"<w:p><w:r><w:t>{line}</w:t></w:r></w:p>" for line in str(value).split("\n")) + "</w:tc>"

    def table(rows):
        return "<w:tbl>" + "".join("<w:tr>" + "".join(cell(v) for v in row) + "</w:tr>" for row in rows) + "</w:tbl>"

    head = ["TT", "Họ và tên", "Chức vụ", "Nhiệm vụ giảng dạy"]
    current = [head, *[[i, name, pos, "..."] for i, (name, pos) in enumerate(POSITIONS, start=1)]]
    old = [head, [1, "Vũ Văn Em", "Hiệu trưởng", "..."], [2, "Trần Văn An", "Giáo viên", "..."]]
    body = table([["TRƯỜNG GIẢ ĐỊNH", "CỘNG HÒA"]]) + table(current) + table(old)
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body}</w:body></w:document>"
    )
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", xml)
    return path


@pytest.fixture
def files(tmp_path):
    return build_assignment(tmp_path / "pc.xls"), build_timetable(tmp_path / "tkb.xls"), build_positions(tmp_path / "pc.docx")


@pytest.fixture
def school(files, tmp_path, capsys):
    assignment, timetable, positions = files
    out = tmp_path / "school.json"
    code = import_school.main(
        [str(assignment), str(timetable), "--positions", str(positions), "--valid-from", "2026-11-30", "--output", str(out)]
    )
    assert code == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    data["_stdout"] = capsys.readouterr().out
    return data


def staff_of(data, name):
    return next(s for s in data["staff"] if s["name"] == name)


def who(data, class_id, weekday, period):
    by_id = {s["id"]: s["name"] for s in data["staff"]}
    return sorted(by_id[s["staff"]] for s in data["slots"] if (s["class_id"], s["weekday"], s["period"]) == (class_id, weekday, period))


def test_roster_comes_from_the_assignment_sheet_with_real_names_and_logins(school):
    assert [s["name"] for s in school["staff"]] == [p[0] for p in PEOPLE]  # dòng Cộng và chữ ký không thành người
    cuong = staff_of(school, "Phạm Văn Cường")
    assert cuong["email"] == "phamvancuong@demo.vn" and cuong["id"] == "phamvancuong" and cuong["homeroom"] == "6B"
    assert staff_of(school, "Nguyễn Thị Lan A")["email"] == "nguyenthilana@demo.vn"  # chữ phân biệt giữ trong tên đăng nhập
    assert len({s["email"] for s in school["staff"]}) == len(PEOPLE)


def test_positions_give_roles_and_departments_and_the_rest_is_inferred_from_the_main_subject(school):
    roles = {s["name"]: (s["role"], s["department"]) for s in school["staff"]}
    assert roles["Trần Văn An"] == ("principal", None)  # ban giám hiệu không thuộc tổ
    assert roles["Lê Thị Bình"] == ("bgh", None)
    assert roles["Phạm Văn Cường"] == ("dept_head", "KHTN")  # "GV⏎TT KHTN"
    assert roles["Trịnh Thị Oanh"] == ("dept_head", "KHXH")
    assert roles["Đỗ Thị Dung"] == ("teacher", "KHTN")  # tổ phó: tổ lấy từ chức vụ, quyền như giáo viên
    assert roles["Vũ Văn Em"] == ("teacher", "KHTN")  # suy theo môn dạy chính (Sinh học thuộc KHTN)
    assert roles["Nguyễn Thị Lan B"] == ("teacher", "KHXH")
    assert school["report"]["roles"] == {"principal": 1, "bgh": 1, "dept_head": 2, "teacher": 5}
    # bảng của lần phân công trước (Em là hiệu trưởng) nằm sau trong file Word: không được dùng
    assert staff_of(school, "Vũ Văn Em")["position"] == "GV"


def test_a_name_that_differs_between_the_two_files_is_reported_not_guessed(school):
    assert school["report"]["name_mismatch"] == {
        "only_in_assignment": ["Hoàng Thu Oanh"],
        "only_in_positions": ["hoang thu yen"],
    }
    assert staff_of(school, "Hoàng Thu Oanh")["role"] == "teacher"


def test_short_names_in_the_timetable_resolve_to_one_real_person_each(school):
    assert who(school, "6A", 1, 1) == ["Phạm Văn Cường"]
    assert who(school, "6B", 1, 1) == ["Trịnh Thị Oanh"]  # "Tr Oanh": gợi ý họ
    assert who(school, "6A", 1, 2) == ["Hoàng Thu Oanh"]  # "H Oanh"
    assert who(school, "6A", 1, 3) == ["Nguyễn Thị Lan A", "Nguyễn Thị Lan B"]  # "Lan A⏎LanB"
    assert who(school, "6B", 1, 3) == ["Nguyễn Thị Lan B"]
    assert who(school, "6A", 1, 4) == ["Vũ Văn Em", "Đỗ Thị Dung"]  # "Dung-Em": hai người trong một ô
    assert who(school, "6A", 1, 5) == ["Trần Văn An"] and who(school, "6B", 1, 5) == ["Lê Thị Bình"]


def test_an_ambiguous_given_name_is_settled_by_who_is_assigned_that_subject_and_class(school):
    assert who(school, "6B", 1, 6) == ["Trịnh Thị Oanh"]  # ô chỉ ghi "Oanh": hai người tên Oanh, một người dạy Tiếng Anh 6B


def test_the_afternoon_block_gets_periods_after_the_morning_ones(school):
    assert who(school, "6A", 1, 6) == ["Phạm Văn Cường"] and who(school, "6B", 1, 7) == ["Phạm Văn Cường"]
    assert school["report"]["max_period"] == 7
    assert school["report"]["bell_warnings"] == [] and "CẢNH BÁO" not in school["_stdout"]
    # tiết 1 sáng và tiết 1 chiều không còn bị coi là cùng lúc: người dạy cả hai không bị báo đứng hai lớp
    assert "phamvancuong" not in {c["staff"] for c in school["report"]["conflicts"]}


def test_periods_that_do_not_fit_the_bell_are_warned(files, tmp_path, capsys, monkeypatch):
    """Cùng cảnh báo giờ chuông như đường demo (timetable_import.bell_warnings): sáng 5 tiết > BELL_MORNING_PERIODS=4,
    tiết 7 vượt giờ chuông 6 tiết."""
    monkeypatch.setattr(ti, "_morning_periods", lambda: 4)
    monkeypatch.setattr(ti, "_bell_max_period", lambda: 6)
    assignment, timetable, _ = files
    out = tmp_path / "school.json"
    assert import_school.main([str(assignment), str(timetable), "--valid-from", "2026-11-30", "--output", str(out)]) == 0
    shown = capsys.readouterr().out
    assert "CẢNH BÁO: sheet #1 buổi sáng có 5 tiết" in shown and "CẢNH BÁO: tiết 7 nằm ngoài giờ chuông" in shown
    assert len(json.loads(out.read_text(encoding="utf-8"))["report"]["bell_warnings"]) == 2


def test_one_person_in_two_classes_at_the_same_period_is_flagged_for_review(school):
    """Ô hai giáo viên (dạy luân phiên) làm một người có mặt ở hai lớp cùng tiết: vẫn nạp cả hai, nhưng báo để trường soát."""
    assert school["report"]["conflicts"] == [
        {"staff": "nguyenthilanb", "weekday": 1, "period": 3, "classes": ["6A", "6B"]},
        {"staff": "vuvanem", "weekday": 1, "period": 4, "classes": ["6A", "6B"]},
    ]


def test_a_cell_nobody_matches_is_left_out_and_reported(school):
    assert who(school, "6A", 1, 7) == []
    (cell,) = school["report"]["unresolved"]
    assert (cell["class_id"], cell["subject"], cell["teacher"], cell["unmatched"]) == ("6A", "Toán", "khoa", ["khoa"])


def test_teaching_outside_the_assignment_is_kept_but_flagged(school):
    flagged = {(x["staff"], x["class_id"], x["subject"], x["tier"]) for x in school["report"]["not_in_assignment"]}
    assert ("vuvanem", "6A", "Khoa học tự nhiên", "subject") in flagged
    assert school["report"]["cells_by_tier"]["assigned"] >= 10


def test_the_screen_shows_counts_only(school):
    out = school["_stdout"]
    for name, _, _ in PEOPLE:
        assert name not in out
    assert "khoa" not in out.lower() and "Cường" not in out  # tên tắt trong ô chưa gắn được cũng không in ra
    assert SIGNATURE not in json.dumps(school, ensure_ascii=False)
    assert "9 người" in out and "CẦN SOÁT: 1 ô chưa gắn được người" in out


def test_a_sheet_that_is_not_an_assignment_table_is_refused_with_a_reason(files, tmp_path, capsys):
    _, timetable, _ = files
    code = import_school.main([str(timetable), str(timetable), "--valid-from", "2026-11-30", "--output", str(tmp_path / "x.json")])
    assert code == 1 and "Họ và tên" in capsys.readouterr().err and not (tmp_path / "x.json").exists()


def test_two_people_with_the_same_full_name_must_be_told_apart_in_the_file():
    a, b = si.Staff("Lê Văn Nam"), si.Staff("Lê Vân Nam")  # khác dấu nhưng cùng tên đăng nhập "levannam"
    with pytest.raises(ValueError, match="trùng"):
        si.build_school([a, b], [], [], valid_from=date(2026, 1, 1), valid_to=None, email_domain="demo.vn")


# ---------- nạp vào DB ----------


@pytest.fixture
def session(engine):  # noqa: F811
    with Session(engine) as s:
        yield s


def seed(session, data):
    return seed_school.seed_school(session, data, tenant_id="truong", campus=("co-so-chinh", "Cơ sở chính"))


def test_seeding_creates_real_accounts_with_private_random_passwords(session, school):
    counts, credentials = seed(session, school)
    session.commit()
    assert counts == {"users_added": 9, "users_updated": 0, "slots_added": len(school["slots"]), "old_slots_closed": 0}
    users = {u.email: u for u in session.scalars(select(User).where(User.tenant_id == "truong"))}
    assert len(users) == 9 and len(credentials) == 9
    cuong = users["phamvancuong@demo.vn"]
    assert (cuong.id, cuong.name, cuong.role, cuong.department, cuong.campus_id) == (
        "u-phamvancuong", "Phạm Văn Cường", "dept_head", "KHTN", "co-so-chinh",
    )  # fmt: skip
    assert users["tranvanan@demo.vn"].role == "principal" and users["tranvanan@demo.vn"].campus_id is None
    passwords = {email: pw for email, _, pw in credentials}
    assert len(set(passwords.values())) == 9 and all(len(pw) == 12 for pw in passwords.values())
    assert verify_password(cuong.password_hash, passwords[cuong.email])
    assert not verify_password(cuong.password_hash, "dev-only-password")  # không dùng mật khẩu dev công khai
    slot = session.scalars(select(TimetableSlot).where(TimetableSlot.teacher_id == "u-phamvancuong", TimetableSlot.period == 6)).one()
    assert (slot.class_id, slot.subject, slot.weekday, str(slot.valid_from), slot.valid_to) == ("6A", "Tin học", 1, "2026-11-30", None)


def test_seeding_again_changes_nothing_and_issues_no_new_passwords(session, school):
    seed(session, school)
    session.commit()
    before = {u.id: u.password_hash for u in session.scalars(select(User))}
    counts, credentials = seed(session, school)
    assert counts == {"users_added": 0, "users_updated": 0, "slots_added": 0, "old_slots_closed": 0} and credentials == []
    assert {u.id: u.password_hash for u in session.scalars(select(User))} == before


def test_a_changed_role_updates_the_account_but_keeps_its_password(session, school):
    seed(session, school)
    session.commit()
    old_hash = session.get(User, "u-vuvanem").password_hash
    staff_of(school, "Vũ Văn Em").update(role="dept_head", department="KHXH")
    counts, credentials = seed(session, school)
    em = session.get(User, "u-vuvanem")
    assert counts["users_updated"] == 1 and credentials == []
    assert (em.role, em.department, em.password_hash) == ("dept_head", "KHXH", old_hash)


def test_a_new_timetable_version_closes_the_previous_one_the_day_before(session, school):
    seed(session, school)
    newer = json.loads(json.dumps(school)) | {"valid_from": "2026-12-14"}
    newer["slots"] = newer["slots"][:3]
    counts, _ = seed(session, newer)
    assert counts["slots_added"] == 3 and counts["old_slots_closed"] == len(school["slots"])
    old = session.scalars(select(TimetableSlot).where(TimetableSlot.valid_from == date(2026, 11, 30))).all()
    assert {str(s.valid_to) for s in old} == {"2026-12-13"}  # một ngày không có hai bản cùng hiệu lực


def test_a_corrected_file_for_the_same_start_date_is_refused_instead_of_deleting_rows(session, school):
    seed(session, school)
    session.commit()
    total = session.scalar(select(func.count()).select_from(TimetableSlot))
    fixed = json.loads(json.dumps(school))
    fixed["slots"] = fixed["slots"][1:]
    with pytest.raises(SystemExit, match="--valid-from"):
        seed(session, fixed)
    session.rollback()
    assert session.scalar(select(func.count()).select_from(TimetableSlot)) == total


def test_a_login_that_already_belongs_to_another_account_is_refused(session, school):
    session.add(User(id="u-khac", tenant_id="t-khac", email="phamvancuong@demo.vn", name="Người khác", role="teacher", password_hash="x"))
    session.commit()
    with pytest.raises(SystemExit, match="tên đăng nhập"):
        seed(session, school)


def test_seeding_takes_the_timetable_lock_before_writing_rows(session, school, monkeypatch):
    """Cùng khóa với áp dụng, hoàn tác thay đổi dữ liệu (src/services/timetable_lock.py): nạp không chen giữa hai luồng đó."""
    seen = []
    monkeypatch.setattr(
        seed_school, "lock_timetable", lambda s, t: seen.append((t, any(isinstance(o, TimetableSlot) for o in s.new)))
    )
    counts, _ = seed(session, school)
    assert counts["slots_added"] > 0 and seen == [("truong", False)]


def test_seeding_warns_on_periods_outside_this_servers_bell(engine, school, tmp_path, monkeypatch, capsys):  # noqa: F811
    """Giờ chuông của máy nạp (production) có thể khác máy tạo JSON: kiểm lại lúc nạp."""
    monkeypatch.setattr(seed_school, "get_engine", lambda: engine)
    monkeypatch.setattr(ti, "_bell_max_period", lambda: 6)
    path = tmp_path / "school.json"
    path.write_text(json.dumps(school, ensure_ascii=False), encoding="utf-8")
    assert seed_school.main([str(path), "--credentials", str(tmp_path / "cred.csv")]) == 0
    assert "CẢNH BÁO: tiết 7 nằm ngoài giờ chuông" in capsys.readouterr().err


def test_passwords_go_to_a_local_file_appended_never_to_the_screen(tmp_path):
    path = tmp_path / "cred.csv"
    seed_school.save_credentials(path, [("a@demo.vn", "Người A", "mk-mot")])
    seed_school.save_credentials(path, [("b@demo.vn", "Người B", "mk-hai")])  # lần chạy sau không ghi đè lần trước
    rows = list(csv.reader(path.open(encoding="utf-8-sig")))
    assert rows == [["Tên đăng nhập", "Họ và tên", "Mật khẩu"], ["a@demo.vn", "Người A", "mk-mot"], ["b@demo.vn", "Người B", "mk-hai"]]
