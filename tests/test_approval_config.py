"""Cấu hình giới hạn xin miễn (`substitute.max_exemption_requests`) trong ApprovalConfig / from_pack."""

import pytest

from src.core.approval_config import DEFAULT_PACK, ApprovalConfig, from_pack, get_approval_config


def pack(**substitute):
    return {"approval": DEFAULT_PACK["approval"], "substitute": substitute}


def test_default_is_one_like_the_school_pack():
    assert ApprovalConfig().max_exemption_requests == 1
    assert get_approval_config().max_exemption_requests == 1
    assert DEFAULT_PACK["substitute"]["max_exemption_requests"] == 1


def test_missing_substitute_block_or_key_keeps_the_default():
    assert from_pack({"approval": DEFAULT_PACK["approval"]}).max_exemption_requests == 1
    assert from_pack(pack()).max_exemption_requests == 1  # khối substitute có nhưng không nêu khóa
    assert from_pack(pack(top_n=3)).max_exemption_requests == 1


@pytest.mark.parametrize("value", [1, 2, 5])
def test_reads_the_configured_limit(value):
    assert from_pack(pack(max_exemption_requests=value)).max_exemption_requests == value


def test_null_means_unlimited():
    assert from_pack(pack(max_exemption_requests=None)).max_exemption_requests is None


@pytest.mark.parametrize("bad", [0, -1, True, "2", 1.5])
def test_invalid_limit_is_rejected_with_a_clear_message(bad):
    with pytest.raises(ValueError, match="max_exemption_requests"):
        from_pack(pack(max_exemption_requests=bad))


def test_substitute_must_be_a_mapping():
    with pytest.raises(ValueError, match="substitute"):
        from_pack({"approval": DEFAULT_PACK["approval"], "substitute": [1]})
