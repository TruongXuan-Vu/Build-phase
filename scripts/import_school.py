"""Dữ liệu THẬT của một trường cho production: bảng phân công + thời khóa biểu -> JSON trong data/ (đã gitignore).

    python scripts/import_school.py "phan-cong.xls" "tkb.xls" --valid-from 2026-11-30 [--positions "phan-cong.docx"] \
        [--valid-to 2027-01-17] [--email-domain demo.vn] [--output data/school_2026-11-30.json]

Khác scripts/import_timetable_xls.py (đường demo, ẩn danh thành GV01...): JSON ở đây CHỨA HỌ TÊN THẬT, mỗi người một tài
khoản `<họ tên viết liền không dấu>@<email-domain>`. Không commit file gốc lẫn JSON. Màn hình chỉ in số đếm; chi tiết
(ô chưa gắn được người, người chưa xếp tổ, tên lệch giữa hai file) nằm trong `report` của JSON để soát và sửa file gốc.

Soát JSON xong thì nạp vào DB bằng scripts/seed_school.py. Cần `pip install -r requirements-dev.txt` (xlrd).
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.services import staff_import as si  # noqa: E402
from src.services import timetable_import as ti  # noqa: E402

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def build(args: argparse.Namespace) -> dict:
    aliases = ti.Aliases.load(args.aliases)
    book = ti.open_workbook(args.assignment)
    sheet = book.sheet_by_name(args.assignment_sheet) if args.assignment_sheet else book.sheet_by_index(0)
    staff = si.read_assignment(sheet, aliases)
    mismatch = si.apply_positions(staff, si.read_positions(args.positions)) if args.positions else {}
    no_department = si.infer_departments(staff)
    sheets = ti.read_workbook(ti.open_workbook(args.timetable), aliases, args.sheet)
    slots = [s for r in sheets for s in r.slots]
    resolved, unresolved = si.resolve(slots, staff)
    data = si.build_school(
        staff, resolved, unresolved, valid_from=args.valid_from, valid_to=args.valid_to,
        email_domain=args.email_domain, name_mismatch=mismatch,
    )  # fmt: skip
    data["report"]["without_department"] = sorted(si.account_slug(n) for n in no_department)
    data["report"]["timetable_cells"] = len(slots)
    data["report"]["bell_warnings"] = ti.bell_warnings((s["period"] for s in data["slots"]), sheets)
    return data


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("assignment", type=Path, help="file .xls phân công chuyên môn (KHÔNG nằm trong repo)")
    p.add_argument("timetable", type=Path, help="file .xls thời khóa biểu (KHÔNG nằm trong repo)")
    p.add_argument("--positions", type=Path, default=None, help="file .docx phân công có cột Chức vụ (HT, PHT, TT tổ)")
    p.add_argument("--valid-from", required=True, type=date.fromisoformat, help="ngày thời khóa biểu bắt đầu áp dụng")
    p.add_argument("--valid-to", type=date.fromisoformat, default=None, help="ngày hết áp dụng (bỏ trống = chưa kết thúc)")
    p.add_argument("--assignment-sheet", default=None, help="sheet phân công (mặc định: sheet đầu, bản mới nhất)")
    p.add_argument("--sheet", default=None, help="sheet thời khóa biểu (mặc định: sheet giảng dạy đầu tiên)")
    p.add_argument("--email-domain", default="demo.vn", help="phần sau @ của tên đăng nhập")
    p.add_argument("--aliases", type=Path, default=ti.DEFAULT_ALIASES, help="bảng chuẩn hóa tên môn")
    p.add_argument("--output", type=Path, default=None, help="JSON (mặc định data/school_<valid-from>.json)")
    args = p.parse_args(argv)
    if args.valid_to and args.valid_to < args.valid_from:
        p.error("--valid-to không được trước --valid-from")

    try:
        data = build(args)
    except ValueError as exc:  # file sai bố cục, họ tên lặp: nói rõ để sửa file, không in nội dung ô
        print(f"Không đọc được: {exc}", file=sys.stderr)
        return 1
    output = args.output or DATA_DIR / f"school_{args.valid_from.isoformat()}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    r = data["report"]
    print(f"Đã ghi {output} (CHỨA TÊN THẬT, giữ cục bộ): {r['staff']} người, {r['slots']} dòng thời khóa biểu, {r['classes']} lớp.")
    print(f"  vai trò: {r['roles']} | tổ: {r['departments']}")
    tiers = r["cells_by_tier"]
    print(
        f"  ô có giáo viên: {r['timetable_cells']}, chưa gắn được người: {len(r['unresolved'])} | lượt người đứng lớp gắn theo "
        f"đúng môn và lớp được phân công: {tiers.get('assigned', 0)}, theo môn: {tiers.get('subject', 0)}, chỉ theo tên: {tiers.get('roster', 0)}"
    )
    notes = {
        "ô chưa gắn được người (không nạp)": len(r["unresolved"]),
        "người đứng hai lớp cùng tiết": len(r["conflicts"]),
        "người chưa xếp được tổ": len(r["without_department"]),
        "người không có tiết nào trong thời khóa biểu": len(r["without_timetable"]),
        "tên lệch giữa file phân công và file chức vụ": sum(len(v) for v in r["name_mismatch"].values()),
    }
    for warning in r["bell_warnings"]:
        print(f"  CẢNH BÁO: {warning}")
    for label, n in notes.items():
        if n:
            print(f"  CẦN SOÁT: {n} {label} (xem `report` trong JSON)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
