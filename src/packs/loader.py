"""Nạp domain pack từ file YAML, kiểm tra hợp lệ và cache.

Dùng: `from src.packs import get_pack` rồi `get_pack().approval.approver_role`. Pack chọn bằng biến môi trường
PACK_PATH (mặc định packs/truong-thcs.yaml); đổi pack không sửa code (XD-01).

Lỗi cấu hình ném `PackError` với thông điệp nêu đường dẫn file và đường dẫn khóa, ví dụ:

    Pack không hợp lệ (packs/x.yaml):
      - approval.approver_role: thiếu khóa bắt buộc
      - substitute.hard_constraints.max_periods_per_day: phải >= 1 (nhận -3)

Đã nối vào engine duyệt và router: `get_approval_config()` (src/core/approval_config.py) dựng từ `get_pack()`;
route đọc vai trò qua `require_config_roles` (src/core/auth.py). Pack sai thì app dừng ngay lúc khởi động.
"""

from __future__ import annotations

from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from src.config import get_settings
from src.packs.models import Pack

# Thư mục gốc repo (src/packs/loader.py -> parents[2]); PACK_PATH tương đối được tính từ đây
PROJECT_ROOT = Path(__file__).resolve().parents[2]
MAX_PACK_BYTES = 1_000_000  # pack là cấu hình nhỏ; từ chối file lớn bất thường (YAML lồng sâu, alias bomb)


class PackError(ValueError):
    """Pack không đọc được hoặc không hợp lệ. `errors` là danh sách "đường.dẫn.khóa: lý do"."""

    def __init__(self, source: str, errors: list[str]):
        self.source = source
        self.errors = errors
        body = "\n".join(f"  - {e}" for e in errors)
        super().__init__(f"Pack không hợp lệ ({source}):\n{body}")


def _loc(loc: tuple[Any, ...]) -> str:
    """('approval', 'requester_roles', 0) -> 'approval.requester_roles[0]'."""
    out = ""
    for part in loc:
        if isinstance(part, int):
            out += f"[{part}]"
        else:
            out += f".{part}" if out else str(part)
    return out or "(gốc)"


def _num(value: Any) -> Any:
    """0.0 -> 0 cho thông báo gọn (giới hạn khai báo dạng float vẫn hiện như số nguyên)."""
    return int(value) if isinstance(value, float) and value.is_integer() else value


def _describe(err: Mapping[str, Any]) -> str:
    kind, ctx = err["type"], err.get("ctx") or {}
    got = err.get("input")
    shown = repr(got) if not isinstance(got, (dict, list)) else type(got).__name__
    match kind:
        case "missing":
            return "thiếu khóa bắt buộc"
        case "extra_forbidden":
            return "khóa không được hỗ trợ (gõ sai tên hoặc khóa đã bỏ)"
        case "greater_than_equal":
            return f"phải >= {_num(ctx.get('ge'))} (nhận {shown})"
        case "greater_than":
            return f"phải > {_num(ctx.get('gt'))} (nhận {shown})"
        case "less_than_equal":
            return f"phải <= {_num(ctx.get('le'))} (nhận {shown})"
        case "less_than":
            return f"phải < {_num(ctx.get('lt'))} (nhận {shown})"
        case "literal_error":
            return f"phải là một trong {ctx.get('expected')} (nhận {shown})"
        case "too_short":
            return f"cần ít nhất {ctx.get('min_length')} phần tử hoặc ký tự (nhận {shown})"
        case "string_pattern_mismatch":
            return f"sai định dạng, cần khớp {ctx.get('pattern')} (nhận {shown})"
        case "int_type" | "float_type" | "bool_type" | "string_type" | "list_type" | "dict_type" | "model_type":
            wanted = {
                "int_type": "số nguyên",
                "float_type": "số",
                "bool_type": "true hoặc false",
                "string_type": "chuỗi",
                "list_type": "danh sách",
                "dict_type": "bảng khóa-giá trị",
                "model_type": "bảng khóa-giá trị",
            }[kind]
            return f"sai kiểu, cần {wanted} (nhận {shown})"
        case "value_error":
            # ValueError do model tự ném: msg có dạng "Value error, <lý do>"
            return str(err["msg"]).removeprefix("Value error, ")
        case _:
            return str(err["msg"])


def parse_pack(data: Any, source: str = "<bộ nhớ>") -> Pack:
    """Kiểm tra dữ liệu đã đọc từ YAML và trả về Pack bất biến."""
    if not isinstance(data, dict):
        raise PackError(source, ["(gốc): pack phải là một bảng khóa-giá trị"])
    try:
        return Pack.model_validate(data)
    except ValidationError as exc:
        raise PackError(source, [f"{_loc(e['loc'])}: {_describe(e)}" for e in exc.errors()]) from None


def load_pack(path: str | Path) -> Pack:
    """Đọc một file YAML (yaml.safe_load) thành Pack. Đường dẫn tương đối tính từ thư mục gốc repo."""
    p = Path(path)
    if not p.is_absolute():
        p = PROJECT_ROOT / p
    source = str(path)
    try:
        if p.stat().st_size > MAX_PACK_BYTES:
            raise PackError(source, [f"file quá lớn (> {MAX_PACK_BYTES} byte)"])
        text = p.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise PackError(source, ["không tìm thấy file pack (kiểm tra biến PACK_PATH)"]) from None
    except (OSError, UnicodeDecodeError) as exc:
        raise PackError(source, [f"không đọc được file: {exc}"]) from None
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f"dòng {mark.line + 1}, cột {mark.column + 1}: " if mark else ""
        problem = getattr(exc, "problem", None) or "YAML sai cú pháp"
        raise PackError(source, [f"{where}{problem}"]) from None
    return parse_pack(data, source)


@lru_cache
def _cached(path: str) -> Pack:
    return load_pack(path)


def get_pack() -> Pack:
    """Pack đang dùng (đường dẫn từ PACK_PATH), nạp một lần rồi cache. Lỗi cấu hình thì ném PackError ngay lần gọi đầu."""
    return _cached(get_settings().pack_path)


def reload_pack() -> None:
    """Bỏ cache để lần `get_pack()` sau nạp lại từ file (dùng trong test hoặc khi sửa pack lúc chạy)."""
    _cached.cache_clear()
