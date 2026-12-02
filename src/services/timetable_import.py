"""Đọc file thời khóa biểu .xls của trường và xuất JSON ẨN DANH để nạp vào `timetable_slots` (T-025).

Dữ liệu thật: file gốc KHÔNG vào repo; tên giáo viên thật KHÔNG vào repo, test, log hay dịch vụ ngoài. Hàm ở đây chỉ trả
mã ẩn danh (GV01, GV02...) và BÁO CÁO CHỈ GỒM SỐ ĐẾM, VỊ TRÍ Ô VÀ MÃ BĂM, không bao giờ in nội dung ô lạ (chân trang
của file có chữ ký tên người). Bảng đối chiếu tên thật với mã nằm trong một file cục bộ do người chạy chỉ định (mặc định
trong `data/`, đã gitignore).

Cấu trúc file (đã khảo sát): mỗi sheet có hàng nhãn bắt đầu bằng "Thứ", rồi cột "Tiết" và các lớp 6A, 6B... mỗi lớp
chiếm 2 cột (Môn | GV); cột Thứ chỉ ghi ở dòng đầu của mỗi ngày; một ô GV có thể chứa 2 người (ngăn bằng xuống dòng hoặc
"/", vd KHTN, LS&ĐL); dòng không có GV (sinh hoạt dưới cờ, giao ban, ôn tập, chân trang) không phải tiết dạy. Sheet
không có cột GV (sheet chiều: hoạt động tự do) bị bỏ qua. Tiêu đề trong file không đáng tin nên không đọc; ngày áp dụng
do người nạp truyền (`valid_from`).

`xlrd` chỉ cần khi mở file .xls thật (requirements-dev.txt), nên chỉ import bên trong `open_workbook`.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Protocol

import yaml

DEFAULT_ALIASES = Path(__file__).resolve().parents[2] / "config" / "subject_aliases.yaml"
FORMAT_VERSION = 1
CLASS_RE = re.compile(r"^\s*([6-9][A-Za-z]\d?)\s*$")
TEACHER_SPLIT = re.compile(r"[\n/;]+")
LABEL_DAY = "thu"  # fold("Thứ")


class SheetLike(Protocol):
    name: str
    nrows: int
    ncols: int

    def row_values(self, rowx: int) -> list[Any]: ...


def fold(text: Any) -> str:
    """Khóa so khớp: bỏ dấu, đ -> d, chữ thường, mọi dấu câu thành một khoảng trắng, gộp khoảng trắng."""
    s = unicodedata.normalize("NFD", str(text)).replace("đ", "d").replace("Đ", "D")
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())


def text_of(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value == int(value):
        return str(int(value))
    return str(value).strip()


def short_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


@dataclass(frozen=True)
class Aliases:
    """Bảng chuẩn hóa tên môn (config/subject_aliases.yaml)."""

    canonical: Mapping[str, str]  # khóa đã fold -> tên môn chuẩn
    departments: Mapping[str, str]  # tên môn chuẩn -> tổ chuyên môn
    non_lesson: Mapping[str, str]  # khóa đã fold -> loại dòng không phải tiết dạy

    @classmethod
    def load(cls, path: Path = DEFAULT_ALIASES) -> Aliases:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        canonical: dict[str, str] = {}
        departments: dict[str, str] = {}
        for subject in data["subjects"]:
            departments[subject["name"]] = subject["department"]
            for alias in [subject["name"], *subject.get("aliases", [])]:
                key = fold(alias)
                if canonical.setdefault(key, subject["name"]) != subject["name"]:
                    raise ValueError(f"Kiểu gõ môn bị trùng giữa hai môn trong {path.name}")
        non_lesson = {fold(a): kind for kind, items in (data.get("non_lesson") or {}).items() for a in items}
        return cls(canonical, departments, non_lesson)


@dataclass
class RawSlot:
    teacher_key: str  # tên thật đã chuẩn hóa: CHỈ dùng trong bộ nhớ để ẩn danh, không bao giờ ghi ra
    class_id: str
    subject: str
    weekday: int  # 1 = thứ Hai ... 6 = thứ Bảy
    period: int
    cell: str  # vị trí ô, vd "r12c5", chỉ để báo cáo


@dataclass
class SheetResult:
    sheet: str
    slots: list[RawSlot] = field(default_factory=list)
    classes: list[str] = field(default_factory=list)
    skipped_reason: str | None = None
    non_lesson: Counter = field(default_factory=Counter)  # loại -> số dòng không có giáo viên
    unknown_subjects: list[dict[str, Any]] = field(default_factory=list)
    multi_teacher_cells: int = 0
    duplicate_slots: int = 0
    rows_without_period: int = 0
    odd_days: int = 0
    blocks: int = 1  # số khối buổi trong sheet (2 = sáng và chiều chung một sheet)
    # Khối sáng dùng nhiều tiết hơn giờ chuông buổi sáng (BELL_MORNING_PERIODS): tiết chiều bị lệch giờ, cần kiểm tra
    morning_periods_over_bell: int | None = None


def _morning_periods() -> int:
    from src.config import get_settings

    return get_settings().bell_morning_periods


def _bell_max_period() -> int:
    from src.config import get_settings

    s = get_settings()
    return s.bell_morning_periods + s.bell_afternoon_periods


def periods_outside_bell(periods: Iterable[int]) -> list[int]:
    """Số tiết không có trong giờ chuông (src/core/bell.py): không biết giờ vào/ra nên không tự ghi "đã dạy"."""
    limit = _bell_max_period()
    return sorted({p for p in periods if p > limit})


def bell_warnings(periods: Iterable[int], sheets: Iterable[SheetResult] = ()) -> list[str]:
    """Cảnh báo thời khóa biểu lệch giờ chuông, theo cấu hình BELL_* của máy đang chạy. Mọi đường nạp (xuất JSON lẫn
    nạp vào DB) dùng chung hàm này. `sheets` chỉ có khi đọc file .xls (biết khối sáng dùng bao nhiêu tiết)."""
    out = [
        f"sheet #{i} buổi sáng có {r.morning_periods_over_bell} tiết, nhiều hơn BELL_MORNING_PERIODS: tiết buổi chiều "
        "sẽ lệch giờ chuông; sửa BELL_MORNING_PERIODS rồi nạp lại."
        for i, r in enumerate(sheets, start=1)
        if r.morning_periods_over_bell
    ]
    if outside := periods_outside_bell(periods):
        out.append(
            f"tiết {', '.join(map(str, outside))} nằm ngoài giờ chuông (BELL_MORNING_PERIODS + BELL_AFTERNOON_PERIODS = "
            f"{_bell_max_period()}): không có giờ vào/ra nên không tự ghi \"đã dạy\"; kiểm tra file hoặc sửa BELL_*."
        )
    return out


def _find_header(sheet: SheetLike) -> int | None:
    for r in range(min(sheet.nrows, 25)):
        first = fold(text_of(sheet.row_values(r)[0] if sheet.ncols else ""))
        if first == LABEL_DAY:
            return r
    return None


def _class_columns(sheet: SheetLike, header: int) -> tuple[list[tuple[str, int]], int | None]:
    """[(lớp, cột Môn)] và hàng nhãn Môn/GV (None nếu sheet không có cột GV)."""
    labels = None
    if header + 1 < sheet.nrows:
        row = [fold(text_of(v)) for v in sheet.row_values(header + 1)]
        if "gv" in row:
            labels = header + 1
    if labels is None:
        return [], None
    label_row = [fold(text_of(v)) for v in sheet.row_values(labels)]
    out: list[tuple[str, int]] = []
    for c, value in enumerate(sheet.row_values(header)):
        m = CLASS_RE.match(text_of(value))
        if m and c + 1 < len(label_row) and label_row[c + 1] == "gv":
            out.append((m.group(1).upper(), c))
    return out, labels


def parse_sheet(sheet: SheetLike, aliases: Aliases) -> SheetResult:
    result = SheetResult(sheet=sheet.name)
    header = _find_header(sheet)
    if header is None:
        result.skipped_reason = "không có hàng nhãn 'Thứ'"
        return result
    columns, labels = _class_columns(sheet, header)
    if labels is None or not columns:
        result.skipped_reason = "không có cột GV (không phải thời khóa biểu giảng dạy)"
        return result
    result.classes = [c for c, _ in columns]
    weekday: int | None = None
    seen: set[tuple[str, str, int, int, str]] = set()
    offset = block_max = 0
    for r in range(labels + 1, sheet.nrows):
        row = sheet.row_values(r)
        if all(c < len(row) and text_of(row[c]).upper() == cls for cls, c in columns):
            # Hàng tên lớp lặp lại = khối buổi sau trong cùng sheet (sáng rồi chiều), tiết lại đánh số từ 1. Đánh số nối
            # tiếp tiết lớn nhất của khối trước (sáng 5 tiết thì chiều là 6, 7, 8): nếu không, một người dạy tiết 1 sáng
            # và tiết 1 chiều bị coi là đứng hai lớp cùng lúc.
            # Khối chiều (khối thứ hai) bắt đầu SAU số tiết buổi sáng của giờ chuông (src/core/bell.py, sáng 5 tiết thì
            # chiều là 6..10) dù sheet buổi sáng chỉ dùng 4 tiết: nếu không, tiết 1 chiều thành "tiết 5" và bị coi là
            # tiết 5 buổi sáng (tự ghi "đã dạy" trước khi lớp vào học).
            # shortcut: giao diện hiện "Tiết 6" cho tiết 1 buổi chiều; cần nhãn buổi thì thêm số tiết buổi sáng vào pack.
            used = block_max if result.blocks > 1 else max(block_max, _morning_periods())
            if result.blocks == 1 and block_max > _morning_periods():
                result.morning_periods_over_bell = block_max
            offset, block_max, weekday = offset + used, 0, None
            result.blocks += 1
            continue
        day_cell = text_of(row[0]) if row else ""
        if day_cell:
            digits = re.search(r"\d+", day_cell)
            n = int(digits.group()) if digits else 0
            if 2 <= n <= 7:
                weekday = n - 1
            else:
                result.odd_days += 1
                weekday = None
        period_cell = text_of(row[1]) if len(row) > 1 else ""
        if not period_cell.isdigit() or weekday is None:
            if any(text_of(v) for v in row[2:]):
                result.rows_without_period += 1  # chân trang, ghi chú: không đọc nội dung
            continue
        block_max = max(block_max, int(period_cell))
        period = offset + int(period_cell)
        for class_id, c in columns:
            subject_raw = text_of(row[c]) if c < len(row) else ""
            teacher_raw = text_of(row[c + 1]) if c + 1 < len(row) else ""
            if not subject_raw and not teacher_raw:
                continue
            key = fold(subject_raw)
            teachers = [" ".join(t.split()).casefold() for t in TEACHER_SPLIT.split(teacher_raw) if t.strip()]
            if not teachers:
                result.non_lesson[aliases.non_lesson.get(key, "khac")] += 1
                continue
            subjects = _subjects_for(subject_raw, len(teachers), aliases)
            if len(teachers) > 1:
                result.multi_teacher_cells += 1
            where = f"r{r + 1}c{c + 1}"
            for teacher, subject in zip(teachers, subjects, strict=True):
                canonical = aliases.canonical.get(fold(subject))
                if canonical is None:
                    result.unknown_subjects.append(
                        {"cell": where, "length": len(subject), "hash": short_hash(fold(subject))}
                    )
                    canonical = " ".join(subject.split())
                dedupe = (teacher, class_id, weekday, period, canonical)
                if dedupe in seen:
                    result.duplicate_slots += 1
                    continue
                seen.add(dedupe)
                result.slots.append(RawSlot(teacher, class_id, canonical, weekday, period, where))
    return result


def _subjects_for(subject_raw: str, n_teachers: int, aliases: Aliases) -> list[str]:
    """Môn cho từng giáo viên của một ô: ô môn có đúng n phần (ngăn bằng xuống dòng hoặc "/") thì ghép theo thứ tự, còn
    lại mọi giáo viên dùng cùng một môn của ô."""
    if n_teachers > 1:
        parts = [p.strip() for p in TEACHER_SPLIT.split(subject_raw) if p.strip()]
        if len(parts) == n_teachers:
            return parts
    return [subject_raw] * n_teachers


# ---------- tên tắt trùng người ----------


def split_homonyms(slots: list[RawSlot]) -> tuple[list[RawSlot], dict[str, int]]:
    """Tên tắt có thể trùng người (hai giáo viên cùng tên gọi): một "người" đứng hai lớp cùng thứ và tiết là điều không thể.

    Với mỗi tên có xung đột, gom các lớp mà tên đó dạy thành các nhóm sao cho trong mỗi nhóm không có hai lớp cùng thứ và
    tiết (tô màu đồ thị tham lam, lớp xét theo thứ tự khối rồi tên). Nhóm đầu giữ nguyên tên, nhóm sau thành "tên#2",
    "tên#3"... (mã riêng sau khi ẩn danh). Tất cả các dòng của một lớp luôn thuộc cùng một nhóm. Trả (dòng mới, {tên: số
    nhóm}); đây là suy đoán, nên báo cáo nêu số tên bị tách để người nạp kiểm lại. Không có xung đột thì không đổi gì."""
    by_name: dict[str, dict[str, set[tuple[int, int]]]] = defaultdict(lambda: defaultdict(set))
    for sl in slots:
        by_name[sl.teacher_key][sl.class_id].add((sl.weekday, sl.period))
    group_of: dict[tuple[str, str], int] = {}
    splits: dict[str, int] = {}
    for name, classes in by_name.items():
        order = sorted(classes, key=lambda c: (c[0], c))
        groups: list[set[tuple[int, int]]] = []
        for cls in order:
            for i, used in enumerate(groups):
                if not (used & classes[cls]):
                    used |= classes[cls]
                    group_of[(name, cls)] = i
                    break
            else:
                groups.append(set(classes[cls]))
                group_of[(name, cls)] = len(groups) - 1
        if len(groups) > 1:
            splits[name] = len(groups)
    if not splits:
        return slots, {}
    out = [
        RawSlot(
            sl.teacher_key if (i := group_of[(sl.teacher_key, sl.class_id)]) == 0 else f"{sl.teacher_key}#{i + 1}",
            sl.class_id,
            sl.subject,
            sl.weekday,
            sl.period,
            sl.cell,
        )
        for sl in slots
    ]
    return out, splits


# ---------- ẩn danh ----------


class TeacherMap:
    """Đối chiếu tên thật (đã chuẩn hóa) -> mã GVnn. Lưu cục bộ để hai lần nạp (hai học kỳ) cho cùng một mã."""

    def __init__(self, codes: dict[str, str] | None = None):
        self.codes: dict[str, str] = dict(codes or {})

    @classmethod
    def load(cls, path: Path | None) -> TeacherMap:
        if path is not None and path.exists():
            return cls(json.loads(path.read_text(encoding="utf-8"))["codes"])
        return cls()

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"version": 1, "note": "CHỨA TÊN THẬT: chỉ giữ cục bộ, không commit", "codes": self.codes}
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")

    def code_for(self, keys: Iterable[str]) -> dict[str, str]:
        """Gán mã cho tên chưa có (theo thứ tự chữ cái để kết quả xác định), giữ nguyên mã đã gán."""
        for key in sorted(set(keys) - set(self.codes)):
            self.codes[key] = f"GV{len(self.codes) + 1:02d}"
        return dict(self.codes)


def anonymize(
    results: list[SheetResult], aliases: Aliases, teacher_map: TeacherMap, *, valid_from: date, valid_to: date | None
) -> dict[str, Any]:
    """JSON ẩn danh từ kết quả đọc các sheet: không chứa tên giáo viên, không chứa nội dung ô lạ."""
    slots = [s for r in results for s in r.slots]
    slots, splits = split_homonyms(slots)
    codes = teacher_map.code_for(s.teacher_key for s in slots)
    out_slots = sorted(
        (
            {
                "teacher_id": codes[s.teacher_key],
                "class_id": s.class_id,
                "subject": s.subject,
                "weekday": s.weekday,
                "period": s.period,
            }
            for s in slots
        ),
        key=lambda d: (d["weekday"], d["period"], d["class_id"], d["teacher_id"]),
    )
    by_teacher: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for slot in out_slots:
        by_teacher[slot["teacher_id"]].append(slot)
    teachers = []
    for code in sorted(by_teacher):
        subjects = Counter(s["subject"] for s in by_teacher[code])
        main = subjects.most_common(1)[0][0]
        teachers.append(
            {
                "id": code,
                "subjects": sorted(subjects),
                "main_subject": main,
                "department": aliases.departments.get(main),
                "periods_per_week": len({(s["weekday"], s["period"], s["class_id"]) for s in by_teacher[code]}),
            }
        )
    conflicts = _teacher_conflicts(out_slots)
    return {
        "format_version": FORMAT_VERSION,
        "valid_from": valid_from.isoformat(),
        "valid_to": valid_to.isoformat() if valid_to else None,
        "classes": sorted({s["class_id"] for s in out_slots}),
        "teachers": teachers,
        "slots": out_slots,
        "report": _report(results, out_slots, conflicts, splits),
    }


def _teacher_conflicts(slots: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Một giáo viên đứng hai lớp khác nhau cùng thứ và tiết: có thể là dữ liệu sai (hoặc dạy ghép)."""
    where: dict[tuple[str, int, int], set[str]] = defaultdict(set)
    for s in slots:
        where[(s["teacher_id"], s["weekday"], s["period"])].add(s["class_id"])
    return [
        {"teacher_id": t, "weekday": d, "period": p, "classes": sorted(classes)}
        for (t, d, p), classes in sorted(where.items())
        if len(classes) > 1
    ]


def _report(
    results: list[SheetResult], slots: list[dict[str, Any]], conflicts: list[dict[str, Any]], splits: dict[str, int]
) -> dict[str, Any]:
    return {
        "sheets": [
            {
                "sheet": r.sheet,
                "used": r.skipped_reason is None,
                "skipped_reason": r.skipped_reason,
                "classes": len(r.classes),
                "blocks": r.blocks,
                # Sáng có số tiết lớn hơn giờ chuông buổi sáng: tiết chiều đánh số lệch giờ chuông (cảnh báo, cần sửa)
                "morning_periods_over_bell": r.morning_periods_over_bell,
                "slots": len(r.slots),
                "multi_teacher_cells": r.multi_teacher_cells,
                "duplicate_slots_removed": r.duplicate_slots,
                "non_lesson_rows": dict(r.non_lesson),
                "rows_without_period_ignored": r.rows_without_period,
                "odd_day_cells": r.odd_days,
                # Môn chưa có trong config/subject_aliases.yaml: chỉ vị trí, độ dài và mã băm, KHÔNG in nội dung ô
                "unknown_subjects": r.unknown_subjects,
            }
            for r in results
        ],
        "totals": {
            "slots": len(slots),
            "teachers": len({s["teacher_id"] for s in slots}),
            "classes": len({s["class_id"] for s in slots}),
            "has_saturday": any(s["weekday"] == 6 for s in slots),
            "max_period": max((s["period"] for s in slots), default=0),
            "periods_outside_bell": periods_outside_bell(s["period"] for s in slots),
        },
        "teacher_conflicts": conflicts,
        # Tên tắt bị tách thành nhiều người vì một tên đứng hai lớp cùng thứ và tiết (suy đoán, cần kiểm lại)
        "homonym_splits": {"names_split": len(splits), "extra_identities": sum(n - 1 for n in splits.values())},
    }


# ---------- đọc file ----------


def open_workbook(path: Path):  # pragma: no cover - cần xlrd và file thật
    try:
        import xlrd
    except ImportError as exc:
        raise SystemExit("Thiếu xlrd: pip install -r requirements-dev.txt") from exc
    return xlrd.open_workbook(str(path))


def read_workbook(
    book, aliases: Aliases, sheet: str | None = None
) -> list[SheetResult]:  # book: xlrd.Book hoặc đối tượng có .sheets() và .sheet_by_name()
    sheets = [book.sheet_by_name(sheet)] if sheet else book.sheets()
    results = [parse_sheet(s, aliases) for s in sheets]
    if sheet is None:
        used = [r for r in results if r.skipped_reason is None]
        if len(used) > 1:  # nhiều sheet giảng dạy (vd "TKB sáng" và "TH"): lấy sheet đầu, để người nạp chọn --sheet nếu khác
            for extra in used[1:]:
                extra.skipped_reason = "có nhiều sheet giảng dạy; chạy với --sheet để chọn sheet này"
                extra.slots = []
    return results
