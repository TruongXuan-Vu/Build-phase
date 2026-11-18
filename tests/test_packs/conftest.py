import copy
from pathlib import Path

import pytest
import yaml

from src.config import get_settings
from src.packs import reload_pack

PACKS_DIR = Path(__file__).resolve().parents[2] / "packs"


@pytest.fixture
def default_data() -> dict:
    """Nội dung pack mặc định dạng dict (bản sao mới mỗi test) để test sửa từng chỗ rồi kiểm tra lỗi."""
    return copy.deepcopy(yaml.safe_load((PACKS_DIR / "truong-thcs.yaml").read_text(encoding="utf-8")))


@pytest.fixture(autouse=True)
def _fresh_pack_cache():
    get_settings.cache_clear()
    reload_pack()
    yield
    get_settings.cache_clear()
    reload_pack()


@pytest.fixture
def write_pack(tmp_path):
    def _write(data, name="pack.yaml") -> Path:
        path = tmp_path / name
        path.write_text(data if isinstance(data, str) else yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
        return path

    return _write
