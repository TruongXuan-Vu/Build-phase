"""Đọc file thời khóa biểu .xls của trường, xuất JSON ẨN DANH vào data/ (đã gitignore).

    python scripts/import_timetable_xls.py "duong/dan/TKB.xls" --valid-from 2026-01-12 [--valid-to 2026-05-31] \
        [--sheet "TKB sáng"] [--output data/timetable_hk2.json] [--teacher-map data/teacher_map.local.json]

Dữ liệu THẬT: không commit file gốc; tên giáo viên thật chỉ nằm trong file đối chiếu cục bộ (`--teacher-map`, mặc định
data/teacher_map.local.json), JSON xuất ra chỉ có mã GV01, GV02...; lớp (6A...) giữ nguyên. Màn hình chỉ in số đếm: không in
tên người hay nội dung ô lạ (chân trang file có chữ ký). Chi tiết ô lạ có vị trí và mã băm trong JSON (`report`).

Dùng chung một `--teacher-map` cho các học kỳ để cùng một người có cùng một mã. Nạp vào DB bằng scripts/seed_timetable.py.
Cần `pip install -r requirements-dev.txt` (xlrd).
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.services import timetable_import as ti  # noqa: E402

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("xls", type=Path, help="file .xls thời khóa biểu (KHÔNG nằm trong repo)")
    p.add_argument("--valid-from", required=True, type=date.fromisoformat, help="ngày bắt đầu áp dụng (YYYY-MM-DD)")
    p.add_argument("--valid-to", type=date.fromisoformat, default=None, help="ngày hết áp dụng (bỏ trống = chưa kết thúc)")
    p.add_argument("--sheet", default=None, help="tên sheet (mặc định: sheet giảng dạy đầu tiên có cột GV)")
    p.add_argument("--output", type=Path, default=None, help="JSON ẩn danh (mặc định data/timetable_<valid-from>.json)")
    p.add_argument("--teacher-map", type=Path, default=DATA_DIR / "teacher_map.local.json", help="đối chiếu tên thật -> mã (cục bộ)")
    p.add_argument("--aliases", type=Path, default=ti.DEFAULT_ALIASES, help="bảng chuẩn hóa tên môn")
    args = p.parse_args(argv)

    if args.valid_to and args.valid_to < args.valid_from:
        p.error("--valid-to không được trước --valid-from")
    if args.xls.resolve().is_relative_to(Path(__file__).resolve().parents[1]) and "data" not in args.xls.resolve().parts:
        print("CẢNH BÁO: file gốc nằm trong thư mục repo; đừng commit nó (data/ đã gitignore).", file=sys.stderr)

    aliases = ti.Aliases.load(args.aliases)
    results = ti.read_workbook(ti.open_workbook(args.xls), aliases, args.sheet)
    teacher_map = ti.TeacherMap.load(args.teacher_map)
    data = ti.anonymize(results, aliases, teacher_map, valid_from=args.valid_from, valid_to=args.valid_to)

    output = args.output or DATA_DIR / f"timetable_{args.valid_from.isoformat()}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    teacher_map.save(args.teacher_map)

    totals = data["report"]["totals"]
    print(f"Đã ghi {output}: {totals['slots']} dòng, {totals['classes']} lớp, {totals['teachers']} giáo viên (mã ẩn danh).")
    for i, sheet in enumerate(data["report"]["sheets"], start=1):
        if not sheet["used"]:
            print(f"  sheet #{i}: bỏ qua ({sheet['skipped_reason']})")
            continue
        print(
            f"  sheet #{i}: {sheet['slots']} dòng, {sheet['multi_teacher_cells']} ô nhiều giáo viên, "
            f"{sum(sheet['non_lesson_rows'].values())} ô không có giáo viên (không phải tiết dạy), "
            f"{len(sheet['unknown_subjects'])} ô môn chưa có trong bảng, "
            f"{sheet['rows_without_period_ignored']} dòng không có số tiết bị bỏ qua"
        )
        if sheet.get("morning_periods_over_bell"):
            print(
                f"  CẢNH BÁO: sheet #{i} buổi sáng có {sheet['morning_periods_over_bell']} tiết, nhiều hơn "
                "BELL_MORNING_PERIODS: tiết buổi chiều sẽ lệch giờ chuông; sửa BELL_MORNING_PERIODS rồi nạp lại."
            )
    if totals["has_saturday"]:
        print("  Có tiết thứ Bảy (weekday 6).")
    split = data["report"]["homonym_splits"]
    if split["names_split"]:
        print(
            f"  LƯU Ý: {split['names_split']} tên tắt đứng hai lớp cùng thứ và tiết nên bị tách thành "
            f"{split['extra_identities']} người thêm (đoán là trùng tên); cần người nạp kiểm lại."
        )
    if data["report"]["teacher_conflicts"]:
        print(f"  CẢNH BÁO: {len(data['report']['teacher_conflicts'])} chỗ một giáo viên đứng hai lớp cùng thứ và tiết.")
    print(f"Đối chiếu tên thật -> mã (CHỨA TÊN THẬT, giữ cục bộ): {args.teacher_map}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
