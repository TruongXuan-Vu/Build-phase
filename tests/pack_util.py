"""Tiện ích test: lấy pack dạng dict từ file YAML thật (không viết cứng lại khối vai trò trong test)."""

import copy
from pathlib import Path
from typing import Any

import yaml

PACKS_DIR = Path(__file__).resolve().parents[1] / "packs"
PACK_FILES = sorted(PACKS_DIR.glob("*.yaml"))


def pack_dict(name: str = "truong-thcs.yaml", **approval_overrides: Any) -> dict[str, Any]:
    """Nội dung packs/<name> dạng dict (bản sao mới); `approval_overrides` ghi đè từng khóa của khối `approval`."""
    data = copy.deepcopy(yaml.safe_load((PACKS_DIR / name).read_text(encoding="utf-8")))
    data["approval"].update(approval_overrides)
    return data
