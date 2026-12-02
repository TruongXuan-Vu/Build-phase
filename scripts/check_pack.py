"""Kiểm tra một domain pack trước khi dùng (XD-01, đo K9 ở T-026). Không ghi gì, không cần DB hay API key.

    python scripts/check_pack.py packs/truong-thcs.yaml [packs/bo07.yaml ...]

In cho từng pack: lỗi schema (đường dẫn khóa + lý do, như lúc app khởi động), lịch lễ (số ngày, ngày lễ đầu và cuối),
văn bản quy chế (file nào có, file nào thiếu), các khối tùy chọn có hay không, và thời gian kiểm tra. Mã thoát 1 nếu có
pack sai hoặc lịch lễ sai định dạng; thiếu file quy chế chỉ là cảnh báo (Trợ lý vẫn trích được quy chế dựng từ pack).
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.packs.loader import PROJECT_ROOT, PackError, load_pack  # noqa: E402
from src.services import calendar  # noqa: E402


def check(path: str) -> tuple[bool, list[str]]:
    lines: list[str] = []
    started = time.perf_counter()
    try:
        pack = load_pack(path)
    except PackError as exc:
        return False, [str(exc)]
    ok = True
    lines.append(f"{path}: {pack.name} (pack_id={pack.pack_id}, version={pack.version})")
    lines.append(f"  vai trò: {', '.join(f'{k}={v}' for k, v in pack.roles.items())}")
    lines.append(f"  loại nghỉ: {', '.join(f'{t.code} ({t.yearly_quota_days:g} ngày/năm)' for t in pack.leave_types)}")
    a = pack.approval
    lines.append(
        f"  duyệt: {a.approver_role}"
        + (f", cùng duyệt: {a.co_approver_role}" if a.co_approver_role else "")
        + f"; người tạo đơn: {', '.join(a.requester_roles)}"
    )
    if pack.substitute is None:
        lines.append("  bố trí người thay: không có (pack doanh nghiệp)")
    else:
        hc = pack.substitute.hard_constraints
        caps = [f"{k}={v}" for k, v in hc.model_dump().items() if v not in (None, False, [])]
        backup = " (lãnh đạo chỉ dự phòng)" if a.leadership_backup_only else ""
        lines.append(
            f"  bố trí người thay: điều phối {', '.join(a.coordinator_roles)}{backup}; "
            f"điều kiện cứng: {', '.join(caps) or '(chỉ trùng lịch)'}"
        )
        lines.append(f"  xếp hạng (lần lượt): {', '.join(pack.substitute.soft_preferences)}")
        if (std := pack.substitute.workload_standard) is not None:
            lines.append(
                f"  định mức (chỉ thống kê): {std.periods_per_week} tiết/tuần x {std.weeks_per_year} tuần = {std.periods_per_year}"
            )
    if pack.holidays is None:
        lines.append("  lịch lễ: không khai báo (đếm ngày chỉ trừ cuối tuần)")
    else:
        try:
            days = calendar.holiday_list(pack)
        except calendar.HolidayFileError as exc:
            ok = False
            lines.append(f"  LỖI lịch lễ: {exc}")
        else:
            if not (PROJECT_ROOT / pack.holidays.source).is_file() and not Path(pack.holidays.source).is_file():
                lines.append(f"  CẢNH BÁO: không thấy file lịch lễ {pack.holidays.source}")
            elif days:
                lines.append(f"  lịch lễ: {len(days)} ngày, {days[0].day} đến {days[-1].day} ({pack.holidays.source})")
            else:
                lines.append(f"  CẢNH BÁO: file lịch lễ {pack.holidays.source} không có ngày nào")
    for doc in pack.policy_corpus:
        p = Path(doc.path) if Path(doc.path).is_absolute() else PROJECT_ROOT / doc.path
        state = "có" if p.is_file() else "CHƯA CÓ FILE (chỉ dùng quy chế dựng từ pack)"
        lines.append(f"  quy chế {doc.doc_id}: {doc.title}: {state}")
    lines.append(f"  kiểm tra xong trong {(time.perf_counter() - started) * 1000:.0f} ms")
    return ok, lines


def main(argv: list[str]) -> int:
    paths = argv or ["packs/truong-thcs.yaml"]
    all_ok = True
    for path in paths:
        ok, lines = check(path)
        all_ok &= ok
        print("\n".join(lines))
        print("OK" if ok else "CÓ LỖI")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
