"""scripts/check_pack.py (T-026): công cụ cho người cấu hình pack; pack mặc định qua, pack sai báo đúng khóa."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("check_pack", ROOT / "scripts" / "check_pack.py")
check_pack = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_pack)


def test_shipped_packs_pass():
    assert check_pack.main(["packs/truong-thcs.yaml", "packs/bo07.yaml"]) == 0


def test_broken_pack_names_the_key(tmp_path, capsys):
    bad = tmp_path / "bad.yaml"
    text = (
        (ROOT / "packs" / "bo07.yaml")
        .read_text(encoding="utf-8")
        .replace("approver_role: manager", "approver_role: boss")
    )
    bad.write_text(text, encoding="utf-8")
    assert check_pack.main([str(bad)]) == 1
    assert "approval.approver_role" in capsys.readouterr().out


def test_bad_holiday_file_fails(tmp_path, capsys):
    csv = tmp_path / "h.csv"
    csv.write_text("ngay,ten\n2026-01-01,x\n", encoding="utf-8")
    pack = tmp_path / "p.yaml"
    text = (ROOT / "packs" / "bo07.yaml").read_text(encoding="utf-8").replace("data/holidays_2026.csv", csv.as_posix())
    pack.write_text(text, encoding="utf-8")
    assert check_pack.main([str(pack)]) == 1
    assert "thiếu cột 'date'" in capsys.readouterr().out
