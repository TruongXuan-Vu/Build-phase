"""ApprovalConfig dựng từ pack: nạp mọi pack, vai trò bắt buộc, `substitute.max_exemption_requests`."""

import copy

import pytest

from src.config import get_settings
from src.core.approval_config import ApprovalConfig, from_pack, get_approval_config
from src.packs import PackError, reload_pack
from tests.pack_util import PACK_FILES, pack_dict


@pytest.fixture(autouse=True)
def _fresh_pack_cache():
    get_settings.cache_clear()
    reload_pack()
    yield
    get_settings.cache_clear()
    reload_pack()


def pack(**substitute):
    data = pack_dict()
    data["substitute"] = substitute
    return data


# ---------- nạp từ file pack ----------


def test_there_are_pack_files_to_check():
    assert {p.name for p in PACK_FILES} >= {"truong-thcs.yaml", "bo07.yaml"}


@pytest.mark.parametrize("path", PACK_FILES, ids=lambda p: p.name)
def test_every_pack_file_builds_an_approval_config(path, monkeypatch):
    monkeypatch.setenv("PACK_PATH", str(path))
    get_settings.cache_clear()
    reload_pack()
    cfg = get_approval_config()
    assert cfg.approver_role and cfg.requester_roles
    assert cfg.approver_role not in cfg.requester_roles
    assert cfg.co_approver_role and cfg.co_approver_role != cfg.approver_role  # cùng duyệt, không ủy quyền
    assert cfg.role_label(cfg.approver_role) != cfg.approver_role  # tên hiển thị lấy từ khối roles của pack


def test_default_pack_is_the_school_pack():
    cfg = get_approval_config()
    assert (cfg.approver_role, cfg.co_approver_role) == ("principal", "bgh")
    assert cfg.substitute_same_campus is False  # một cơ sở
    assert cfg.requester_roles == ("teacher", "dept_head", "bgh")
    assert cfg.coordinator_roles == ("dept_head", "principal", "bgh")
    assert cfg.substitute_roles == ("teacher", "dept_head")
    assert cfg.role_label("dept_head") == "Tổ trưởng chuyên môn"


def test_dataclass_defaults_for_hand_built_configs_match_the_school_pack():
    """Giá trị mặc định của dataclass (dùng khi test dựng tay) không được lệch khỏi pack Trường mẫu."""
    from_file = get_approval_config()
    assert from_file == ApprovalConfig(role_labels=from_file.role_labels)


def test_pack_without_substitute_block_has_no_coordinators(monkeypatch):
    monkeypatch.setenv("PACK_PATH", "packs/bo07.yaml")
    get_settings.cache_clear()
    reload_pack()
    cfg = get_approval_config()
    assert (cfg.approver_role, cfg.co_approver_role, cfg.requester_roles) == ("manager", "deputy", ("employee", "deputy"))
    assert cfg.coordinator_roles == () and cfg.substitute_roles == ()


def test_broken_pack_path_fails_at_load_with_the_file_in_the_message(monkeypatch):
    monkeypatch.setenv("PACK_PATH", "packs/khong-co.yaml")
    get_settings.cache_clear()
    reload_pack()
    with pytest.raises(PackError, match="khong-co.yaml"):
        get_approval_config()


# ---------- khóa vai trò bắt buộc, không lấy mặc định của trường ----------


def test_requester_roles_are_required():
    data = pack_dict()
    del data["approval"]["requester_roles"]
    with pytest.raises(ValueError, match=r"approval\.requester_roles"):
        from_pack(data)


def test_approver_role_is_required():
    data = pack_dict()
    del data["approval"]["approver_role"]
    with pytest.raises(ValueError, match=r"approval\.approver_role"):
        from_pack(data)


@pytest.mark.parametrize("key", ["allow_delegation", "delegate_role", "route_by"])
def test_delegation_and_campus_routing_keys_are_rejected(key):
    data = pack_dict(**{key: "bgh" if key == "delegate_role" else True})
    with pytest.raises(ValueError, match=key):
        from_pack(data)


def test_co_approver_is_optional():
    data = pack_dict()
    del data["approval"]["co_approver_role"]
    cfg = from_pack(data)
    assert cfg.co_approver_role == ""
    assert cfg.deciding_roles == (cfg.approver_role,)


@pytest.mark.parametrize("key", ["coordinator_roles", "substitute_roles"])
def test_substitute_block_requires_coordinator_and_substitute_roles(key):
    data = pack_dict()
    del data["approval"][key]
    with pytest.raises(ValueError, match=rf"approval\.{key}"):
        from_pack(data)


@pytest.mark.parametrize("key", ["coordinator_roles", "substitute_roles"])
def test_substitute_roles_are_not_silently_defaulted_when_empty(key):
    with pytest.raises(ValueError, match=rf"approval\.{key}"):
        from_pack(pack_dict(**{key: []}))


def test_pack_without_substitute_block_leaves_the_roles_empty():
    data = pack_dict("bo07.yaml")
    assert "substitute" not in data
    cfg = from_pack(data)
    assert cfg.coordinator_roles == () and cfg.substitute_roles == ()


def test_assignment_roles_without_substitute_block_are_rejected():
    data = pack_dict("bo07.yaml", coordinator_roles=["manager"])
    with pytest.raises(ValueError, match="khối substitute"):
        from_pack(data)


def test_the_pack_loader_rejects_a_missing_role_key_with_the_key_path(monkeypatch, tmp_path):
    import yaml

    data = pack_dict()
    del data["approval"]["coordinator_roles"]
    path = tmp_path / "thieu.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    monkeypatch.setenv("PACK_PATH", str(path))
    get_settings.cache_clear()
    reload_pack()
    with pytest.raises(PackError, match=r"approval"):
        get_approval_config()


# ---------- substitute.max_exemption_requests ----------


def test_default_is_one_like_the_school_pack():
    assert ApprovalConfig().max_exemption_requests == 1
    assert get_approval_config().max_exemption_requests == 1


def test_missing_substitute_key_keeps_the_default():
    assert from_pack(pack()).max_exemption_requests == 1  # khối substitute có nhưng không nêu khóa
    assert from_pack(pack(top_n=3)).max_exemption_requests == 1


@pytest.mark.parametrize("value", [1, 2, 5])
def test_reads_the_configured_limit(value):
    assert from_pack(pack(max_exemption_requests=value)).max_exemption_requests == value


def test_null_means_unlimited():
    assert from_pack(pack(max_exemption_requests=None)).max_exemption_requests is None


@pytest.mark.parametrize("value, expected", [(2, 2), (None, None)])
def test_limit_comes_from_the_pack_file(value, expected, monkeypatch, tmp_path):
    import yaml

    data = copy.deepcopy(pack_dict())
    data["substitute"]["max_exemption_requests"] = value
    path = tmp_path / "pack.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    monkeypatch.setenv("PACK_PATH", str(path))
    get_settings.cache_clear()
    reload_pack()
    assert get_approval_config().max_exemption_requests == expected


@pytest.mark.parametrize("bad", [0, -1, True, "2", 1.5])
def test_invalid_limit_is_rejected_with_a_clear_message(bad):
    with pytest.raises(ValueError, match="max_exemption_requests"):
        from_pack(pack(max_exemption_requests=bad))


def test_substitute_must_be_a_mapping():
    data = pack_dict()
    data["substitute"] = [1]
    with pytest.raises(ValueError, match="substitute"):
        from_pack(data)


async def test_app_refuses_to_start_with_a_broken_pack(monkeypatch):
    from src.main import app

    monkeypatch.setenv("PACK_PATH", "packs/khong-co.yaml")
    get_settings.cache_clear()
    reload_pack()
    with pytest.raises(PackError, match="khong-co.yaml"):
        async with app.router.lifespan_context(app):
            pass
