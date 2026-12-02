"""Nạp thời khóa biểu .xls: đọc cấu trúc, chuẩn hóa môn, tách ô nhiều giáo viên, ẩn danh, báo cáo không lộ nội dung.

Dùng file .xls TỔNG HỢP (tên giả "Giáo viên Một"...) dựng bằng xlwt, KHÔNG dùng file thật. Cần requirements-dev.txt (xlrd, xlwt).
"""

import json
import subprocess
from pathlib import Path

import pytest

xlwt = pytest.importorskip("xlwt")
pytest.importorskip("xlrd")

from datetime import date  # noqa: E402

from scripts import import_timetable_xls as cli  # noqa: E402
from src.services import timetable_import as ti  # noqa: E402

FAKE_NAMES = ["Giáo viên Một", "Giáo viên Hai", "Giáo viên Ba", "Giáo viên Bốn", "Giáo viên Năm", "Giáo viên Sáu"]
FOOTER = ["Ấp Mẫu, ngày 01 tháng 01 năm 2026", "Nguyễn Văn Chữ Ký"]


def build(path: Path, *, saturday: bool = False, homonym: bool = False, afternoon: bool = False) -> Path:
    """Sheet "TKB sáng" (hai lớp 6A, 6B) + sheet "TKB chiều" (hoạt động, không có cột GV)."""
    wb = xlwt.Workbook()
    ws = wb.add_sheet("TKB sáng")
    ws.write(0, 0, "SỞ GIÁO DỤC GIẢ ĐỊNH")  # tiêu đề không đáng tin, không được đọc
    ws.write(1, 0, "THỜI KHÓA BIỂU HỌC KỲ 9")
    for c, text in enumerate(["Thứ", "Tiết", "6A", None, "6B", None]):
        if text:
            ws.write(4, c, text)
    for c, text in enumerate(["Môn", "GV", "Môn", "GV"], start=2):
        ws.write(5, c, text)
    rows = [
        # (thứ, tiết, môn 6A, GV 6A, môn 6B, GV 6B)
        (2, 1, "SHDC", FAKE_NAMES[0], "SHDC", FAKE_NAMES[1]),
        (None, 2, "Toán", FAKE_NAMES[0], "KHTN", f"{FAKE_NAMES[1]}\n{FAKE_NAMES[2]}"),
        (None, 3, "LS&ĐL", f"{FAKE_NAMES[3]}/{FAKE_NAMES[4]}", "T Anh", FAKE_NAMES[5]),
        (None, 4, "GIAO BAN CHUYÊN MÔN TUẦN", None, "ÔN HỌC SINH GIỎI", None),  # không có GV: không phải tiết dạy
        (3, 1, "NDGD ĐP", FAKE_NAMES[1], "Tin", FAKE_NAMES[2]),
        (None, 2, "Tin học", FAKE_NAMES[2], "HĐTN,HN", FAKE_NAMES[3]),
    ]
    if saturday:
        rows.append((7, 1, "Toán", FAKE_NAMES[0], "Ngữ văn", FAKE_NAMES[5]))
    if homonym:  # cùng một "người" đứng hai lớp cùng tiết (thứ 4 tiết 1)
        rows.append((4, 1, "Toán", FAKE_NAMES[4], "Toán", FAKE_NAMES[4]))
    for r, (day, period, m1, g1, m2, g2) in enumerate(rows, start=6):
        if day:
            ws.write(r, 0, float(day))
        ws.write(r, 1, float(period))
        for c, value in zip((2, 3, 4, 5), (m1, g1, m2, g2), strict=True):
            if value:
                ws.write(r, c, value)
    footer_row = 6 + len(rows) + 1
    if afternoon:  # khối buổi chiều trong CÙNG sheet: tiêu đề, hàng tên lớp lặp lại (không có "Thứ"), tiết đánh số lại từ 1
        ws.write(footer_row, 0, "THỜI KHÓA BIỂU BUỔI CHIỀU")
        ws.write(footer_row + 1, 2, "6A")
        ws.write(footer_row + 1, 4, "6B")
        # người dạy 6A tiết 1 sáng thứ 2 (FAKE_NAMES[0]) dạy 6B tiết 1 chiều thứ 2: cùng số tiết nhưng khác buổi
        pm_rows = [(2, 1, "Tin", FAKE_NAMES[2], "Toán", FAKE_NAMES[0]), (None, 2, "Toán", FAKE_NAMES[0], "Tin", FAKE_NAMES[2])]
        for r, (day, period, m1, g1, m2, g2) in enumerate(pm_rows, start=footer_row + 2):
            if day:
                ws.write(r, 0, float(day))
            ws.write(r, 1, float(period))
            for c, value in zip((2, 3, 4, 5), (m1, g1, m2, g2), strict=True):
                ws.write(r, c, value)
        footer_row += 2 + len(pm_rows) + 1
    ws.write(footer_row, 2, FOOTER[0])  # chân trang có chữ ký: không được đọc, không được in
    ws.write(footer_row + 1, 2, FOOTER[1])
    pm = wb.add_sheet("TKB chiều")
    for c, text in enumerate(["Thứ", "6A", "6B"]):
        pm.write(3, c, text)
    pm.write(4, 1, "Môn")
    pm.write(4, 2, "Môn")
    pm.write(5, 0, 2.0)
    pm.write(5, 1, "Hoạt động tự do buổi chiều")
    wb.save(str(path))
    return path


@pytest.fixture
def aliases():
    return ti.Aliases.load()


def run(path, aliases, **kw):
    book = ti.open_workbook(path)
    results = ti.read_workbook(book, aliases)
    data = ti.anonymize(results, aliases, kw.pop("map", ti.TeacherMap()), valid_from=date(2026, 1, 12), valid_to=None)
    return results, data


def by_class(data, class_id, weekday, period):
    return sorted((s["teacher_id"], s["subject"]) for s in data["slots"] if (s["class_id"], s["weekday"], s["period"]) == (class_id, weekday, period))


def test_reads_layout_weekdays_periods_and_ignores_title_and_footer(tmp_path, aliases):
    results, data = run(build(tmp_path / "tkb.xls"), aliases)
    assert [(r.sheet, r.skipped_reason is None) for r in results] == [("TKB sáng", True), ("TKB chiều", False)]
    assert data["classes"] == ["6A", "6B"]
    weekdays = {s["weekday"] for s in data["slots"]}
    assert weekdays == {1, 2}  # Thứ 2 -> 1, Thứ 3 -> 2; "Thứ" chỉ ghi ở dòng đầu mỗi ngày nhưng áp cho cả ngày
    assert {s["period"] for s in data["slots"] if s["weekday"] == 1} == {1, 2, 3}
    assert data["report"]["sheets"][0]["rows_without_period_ignored"] == 2  # hai dòng chân trang
    assert data["report"]["sheets"][1]["skipped_reason"].startswith("không có cột GV")


def test_an_afternoon_block_in_the_same_sheet_continues_the_period_numbers(tmp_path, aliases):
    """Sáng và chiều chung một sheet, tiết chiều đánh số lại từ 1: tiết chiều đánh số SAU số tiết buổi sáng của giờ chuông
    (sáng 5 tiết thì tiết 1 chiều là tiết 6) dù sheet buổi sáng chỉ dùng tới tiết 4. Nếu nối tiếp tiết 4 thì tiết 1 chiều
    thành tiết 5 và bị giờ chuông coi là tiết 5 buổi sáng. Người dạy tiết 1 sáng và tiết 1 chiều không bị coi là hai
    người trùng tên đứng hai lớp cùng lúc."""
    results, data = run(build(tmp_path / "tkb.xls", afternoon=True), aliases)
    morning_only = run(build(tmp_path / "tkb2.xls"), aliases)[1]
    assert results[0].blocks == 2 and data["report"]["sheets"][0]["blocks"] == 2
    assert {s["period"] for s in data["slots"] if s["weekday"] == 1} == {1, 2, 3, 6, 7}  # tiết 4 sáng không có giáo viên
    assert sorted(subject for _, subject in by_class(data, "6B", 1, 6)) == ["Toán"]
    assert data["report"]["totals"]["periods_outside_bell"] == []
    assert len(data["slots"]) == len(morning_only["slots"]) + 4
    assert data["report"]["totals"]["teachers"] == morning_only["report"]["totals"]["teachers"]  # không sinh người ảo
    assert data["report"]["homonym_splits"] == {"names_split": 0, "extra_identities": 0}
    assert data["report"]["teacher_conflicts"] == []


def test_a_morning_block_longer_than_the_bell_is_reported(tmp_path, aliases, monkeypatch):
    """Review: sáng dùng nhiều tiết hơn giờ chuông buổi sáng (sheet 4 tiết, BELL_MORNING_PERIODS=3) thì tiết 1 chiều
    thành tiết 5 trong khi giờ chuông nói tiết 4 = 14:00: lệch một tiết mà không ai được báo."""
    monkeypatch.setattr(ti, "_morning_periods", lambda: 3)
    data = run(build(tmp_path / "tkb.xls", afternoon=True), aliases)[1]
    assert data["report"]["sheets"][0]["morning_periods_over_bell"] == 4
    monkeypatch.setattr(ti, "_morning_periods", lambda: 5)
    data = run(build(tmp_path / "tkb2.xls", afternoon=True), aliases)[1]
    assert data["report"]["sheets"][0]["morning_periods_over_bell"] is None


def test_saturday_is_weekday_6_and_flagged(tmp_path, aliases):
    _, data = run(build(tmp_path / "tkb.xls", saturday=True), aliases)
    assert data["report"]["totals"]["has_saturday"] is True
    assert {(s["weekday"], s["class_id"]) for s in data["slots"] if s["weekday"] == 6} == {(6, "6A"), (6, "6B")}
    _, no_sat = run(build(tmp_path / "tkb2.xls"), aliases)
    assert no_sat["report"]["totals"]["has_saturday"] is False


def test_cells_with_two_teachers_split_by_newline_and_slash(tmp_path, aliases):
    _, data = run(build(tmp_path / "tkb.xls"), aliases)
    khtn = by_class(data, "6B", 1, 2)
    assert len(khtn) == 2 and {subject for _, subject in khtn} == {"Khoa học tự nhiên"}
    lsdl = by_class(data, "6A", 1, 3)
    assert len(lsdl) == 2 and {subject for _, subject in lsdl} == {"Lịch sử và Địa lí"}
    assert data["report"]["sheets"][0]["multi_teacher_cells"] == 2


def test_rows_without_a_teacher_are_not_lessons_but_shdc_with_a_teacher_is(tmp_path, aliases):
    _, data = run(build(tmp_path / "tkb.xls"), aliases)
    sheet = data["report"]["sheets"][0]
    assert sheet["non_lesson_rows"] == {"giao_ban": 1, "on_tap": 1}
    assert not [s for s in data["slots"] if (s["weekday"], s["period"]) == (1, 4)]
    assert {s["subject"] for s in data["slots"] if (s["weekday"], s["period"]) == (1, 1)} == {"Sinh hoạt dưới cờ"}


def test_subject_variants_are_normalized(tmp_path, aliases):
    _, data = run(build(tmp_path / "tkb.xls"), aliases)
    subjects = {s["subject"] for s in data["slots"]}
    assert subjects == {
        "Sinh hoạt dưới cờ", "Toán", "Khoa học tự nhiên", "Lịch sử và Địa lí", "Tiếng Anh",
        "Nội dung giáo dục địa phương", "Tin học", "Hoạt động trải nghiệm, hướng nghiệp",
    }  # fmt: skip
    assert data["report"]["sheets"][0]["unknown_subjects"] == []


@pytest.mark.parametrize(
    "variants, canonical",
    [
        (["NDGDĐP", "NDGDP", "NDGD ĐP", "NDGDDP", "GDDP", "ND ĐP", "NDNDGDĐP"], "Nội dung giáo dục địa phương"),
        (["Tin", "Tin học", "TIN HỌC"], "Tin học"),
        (["HĐTNHN", "HDTNHN", "HĐTN,HN"], "Hoạt động trải nghiệm, hướng nghiệp"),
        (["T Anh", "T  anh", "t.anh"], "Tiếng Anh"),
        (["LS&ĐL", "Đia"], "Lịch sử và Địa lí"),
    ],
)
def test_alias_table_covers_the_variants_seen_in_real_files(aliases, variants, canonical):
    for v in variants:
        assert aliases.canonical[ti.fold(v)] == canonical, v


def test_unknown_subject_is_kept_but_reported_without_its_text(tmp_path, aliases):
    wb = xlwt.Workbook()
    ws = wb.add_sheet("TKB sáng")
    for c, t in enumerate(["Thứ", "Tiết", "6A"]):
        ws.write(0, c, t)
    ws.write(1, 2, "Môn")
    ws.write(1, 3, "GV")
    ws.write(2, 0, 2.0)
    ws.write(2, 1, 1.0)
    ws.write(2, 2, "Môn lạ hoắc")
    ws.write(2, 3, "Giáo viên Một")
    path = tmp_path / "x.xls"
    wb.save(str(path))
    _, data = run(path, aliases)
    report = data["report"]["sheets"][0]["unknown_subjects"]
    assert [(u["cell"], u["length"]) for u in report] == [("r3c3", len("Môn lạ hoắc"))]
    assert "Môn lạ hoắc" not in json.dumps(data["report"], ensure_ascii=False)  # báo cáo không in nội dung ô
    assert data["slots"][0]["subject"] == "Môn lạ hoắc"  # vẫn nạp, người nạp bổ sung bảng map sau


def test_output_is_anonymous_and_report_never_echoes_cell_text(tmp_path, aliases):
    _, data = run(build(tmp_path / "tkb.xls", saturday=True), aliases)
    text = json.dumps(data, ensure_ascii=False)
    for secret in [*FAKE_NAMES, *FOOTER, "SỞ GIÁO DỤC", "Hoạt động tự do buổi chiều", "HỌC KỲ 9"]:
        assert secret not in text, secret
    assert {t["id"] for t in data["teachers"]} == {f"GV{i:02d}" for i in range(1, 7)}
    teacher = max(data["teachers"], key=lambda t: t["periods_per_week"])
    assert teacher["periods_per_week"] >= 3 and teacher["main_subject"] and teacher["department"]


def test_codes_are_stable_across_files_through_the_teacher_map(tmp_path, aliases):
    map_path = tmp_path / "map.local.json"
    first = ti.TeacherMap.load(map_path)
    _, one = run(build(tmp_path / "a.xls"), aliases, map=first)
    first.save(map_path)
    second = ti.TeacherMap.load(map_path)
    _, two = run(build(tmp_path / "b.xls", saturday=True), aliases, map=second)
    mapping = lambda d: {(s["class_id"], s["weekday"], s["period"], s["subject"]): s["teacher_id"] for s in d["slots"]}  # noqa: E731
    one_map, two_map = mapping(one), mapping(two)
    assert all(two_map[k] == v for k, v in one_map.items())
    saved = json.loads(map_path.read_text(encoding="utf-8"))
    assert "CHỨA TÊN THẬT" in saved["note"] and len(saved["codes"]) == 6  # bảng đối chiếu nằm riêng, ngoài JSON ẩn danh


def test_homonyms_are_split_so_nobody_teaches_two_classes_at_once(tmp_path, aliases):
    results, data = run(build(tmp_path / "tkb.xls", homonym=True), aliases)
    assert data["report"]["teacher_conflicts"] == []
    assert data["report"]["homonym_splits"] == {"names_split": 1, "extra_identities": 1}
    thu4 = [s for s in data["slots"] if s["weekday"] == 3]
    assert len({s["teacher_id"] for s in thu4}) == 2
    assert results
    _, clean = run(build(tmp_path / "sach.xls"), aliases)
    assert clean["report"]["homonym_splits"] == {"names_split": 0, "extra_identities": 0}  # không xung đột thì không tách


def test_validity_is_what_the_caller_passes_not_what_the_title_says(tmp_path, aliases):
    _, data = run(build(tmp_path / "tkb.xls"), aliases)
    assert (data["valid_from"], data["valid_to"], data["format_version"]) == ("2026-01-12", None, 1)


def test_cli_prints_only_counts_and_writes_files(tmp_path, aliases, capsys):
    xls = build(tmp_path / "tkb.xls", homonym=True)
    out, tmap = tmp_path / "out.json", tmp_path / "map.json"
    assert cli.main([str(xls), "--valid-from", "2026-01-12", "--output", str(out), "--teacher-map", str(tmap)]) == 0
    printed = capsys.readouterr()
    shown = printed.out + printed.err
    for secret in [*FAKE_NAMES, *FOOTER, "Hoạt động tự do"]:
        assert secret not in shown, secret
    assert "dòng" in shown and "tách thành" in shown
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["report"]["totals"]["slots"] == len(data["slots"])
    assert tmap.exists() and not any(name in out.read_text(encoding="utf-8") for name in FAKE_NAMES)


def test_cli_warns_when_periods_do_not_fit_the_bell(tmp_path, monkeypatch, capsys):
    """Sáng 4 tiết > BELL_MORNING_PERIODS=3, chiều nối sau tiết 4 nên tiết 2 chiều thành tiết 6, vượt giờ chuông 5 tiết: in cả hai cảnh báo."""
    monkeypatch.setattr(ti, "_morning_periods", lambda: 3)
    monkeypatch.setattr(ti, "_bell_max_period", lambda: 5)
    xls = build(tmp_path / "tkb.xls", afternoon=True)
    out, tmap = tmp_path / "out.json", tmp_path / "map.json"
    assert cli.main([str(xls), "--valid-from", "2026-01-12", "--output", str(out), "--teacher-map", str(tmap)]) == 0
    shown = capsys.readouterr().out
    assert "CẢNH BÁO: sheet #1 buổi sáng có 4 tiết" in shown
    assert "CẢNH BÁO: tiết 6 nằm ngoài giờ chuông" in shown


def test_cli_rejects_a_valid_to_before_valid_from(tmp_path):
    xls = build(tmp_path / "tkb.xls")
    with pytest.raises(SystemExit):
        cli.main([str(xls), "--valid-from", "2026-02-01", "--valid-to", "2026-01-01", "--output", str(tmp_path / "o.json")])


def test_no_xls_file_is_tracked_by_git():
    root = Path(__file__).resolve().parents[1]
    try:
        out = subprocess.run(["git", "ls-files", "*.xls"], cwd=root, capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("không chạy được git")
    assert out.split() == [], "file thời khóa biểu thật không được nằm trong repo"
