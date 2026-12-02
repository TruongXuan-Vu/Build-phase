"""Kiểm tra hợp lệ của pack: lỗi báo đúng đường dẫn khóa, không nuốt âm thầm."""

from datetime import date

import pytest
from pydantic import ValidationError

from src.packs import PackError, parse_pack


def errors_of(data) -> list[str]:
    with pytest.raises(PackError) as exc:
        parse_pack(data, "test.yaml")
    return exc.value.errors


def has(errors: list[str], path: str, text: str) -> bool:
    return any(e.startswith(f"{path}:") and text in e for e in errors)


def test_default_dict_is_valid(default_data):
    assert parse_pack(default_data).pack_id == "truong_thcs"


def test_missing_required_key_names_the_path(default_data):
    del default_data["approval"]["approver_role"]
    assert has(errors_of(default_data), "approval.approver_role", "thiếu khóa bắt buộc")


def test_missing_top_level_block(default_data):
    del default_data["leave_types"]
    assert has(errors_of(default_data), "leave_types", "thiếu khóa bắt buộc")


def test_wrong_types_are_rejected_not_coerced(default_data):
    default_data["version"] = "1"  # chuỗi, không tự ép thành số
    default_data["approval"]["leadership_backup_only"] = "yes"
    default_data["substitute"]["top_n"] = True  # bool không được coi là số nguyên
    errs = errors_of(default_data)
    assert has(errs, "version", "sai kiểu, cần số nguyên (nhận '1')")
    assert has(errs, "approval.leadership_backup_only", "cần true hoặc false")
    assert has(errs, "substitute.top_n", "cần số nguyên")


@pytest.mark.parametrize(
    ("path", "value", "text"),
    [
        (("substitute", "top_n"), 0, "phải >= 1"),
        (("substitute", "response_timeout_hours"), -5, "phải >= 1 (nhận -5)"),
        (("substitute", "max_exemption_requests"), 0, "phải >= 1"),
        (("version",), 0, "phải >= 1"),
    ],
)
def test_out_of_range_numbers(default_data, path, value, text):
    node = default_data
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    assert has(errors_of(default_data), ".".join(path), text)


def test_negative_values_in_hard_constraints_and_quota(default_data):
    default_data["substitute"]["hard_constraints"] = [{"max_periods_per_day": -3}, {"max_periods_per_week": 18}]
    default_data["leave_types"][1]["yearly_quota_days"] = -1
    errs = errors_of(default_data)
    assert has(errs, "substitute.hard_constraints.max_periods_per_day", "phải >= 1 (nhận -3)")
    assert has(errs, "leave_types[1].yearly_quota_days", "phải >= 0 (nhận -1)")


def test_period_limits_must_be_consistent(default_data):
    default_data["substitute"]["hard_constraints"] = [{"max_periods_per_day": 20}, {"max_periods_per_week": 10}]
    assert has(errors_of(default_data), "substitute.hard_constraints", "không được lớn hơn max_periods_per_week")


def test_hard_constraints_accept_list_and_mapping_forms(default_data):
    as_list = parse_pack(default_data).substitute.hard_constraints
    default_data["substitute"]["hard_constraints"] = {"no_timetable_conflict": True, "same_campus": False}
    assert parse_pack(default_data).substitute.hard_constraints == as_list
    default_data["substitute"]["hard_constraints"] = [{"max_periods_per_day": 5}, {"max_periods_per_week": 18}]
    capped = parse_pack(default_data).substitute.hard_constraints
    default_data["substitute"]["hard_constraints"] = {"max_periods_per_day": 5, "max_periods_per_week": 18}
    assert parse_pack(default_data).substitute.hard_constraints == capped  # vẫn cấu hình được cho đơn vị khác


def test_hard_constraints_bad_list_items(default_data):
    default_data["substitute"]["hard_constraints"] = ["no_timetable_conflict", {"a": 1, "b": 2}]
    assert any("mục thứ 2" in e for e in errors_of(default_data))
    default_data["substitute"]["hard_constraints"] = ["khong_co"]
    assert has(errors_of(default_data), "substitute.hard_constraints.khong_co", "khóa không được hỗ trợ")
    default_data["substitute"]["hard_constraints"] = ["no_timetable_conflict", "no_timetable_conflict"]
    assert any("bị lặp" in e for e in errors_of(default_data))


def test_typo_in_key_name_is_reported(default_data):
    default_data["approval"]["aprover_role"] = "principal"
    assert has(errors_of(default_data), "approval.aprover_role", "khóa không được hỗ trợ")


@pytest.mark.parametrize("legacy", ["levels", "assigner_role", "substitute_role"])
def test_legacy_approval_keys_are_rejected_with_a_reason(default_data, legacy):
    default_data["approval"][legacy] = [{"level": 1}] if legacy == "levels" else "registrar"
    assert any(f"khóa '{legacy}' không còn dùng" in e for e in errors_of(default_data))


def test_old_urgent_keys_are_ignored_not_rejected(default_data):
    default_data["approval"]["urgent"] = {"enabled": True, "same_day_cutoff": "08:00", "skip_levels": [2]}
    assert parse_pack(default_data).approval.urgent.notify_priority == "high"


def test_co_approver_rules_and_delegation_keys_are_gone(default_data):
    default_data["approval"]["co_approver_role"] = "principal"
    assert has(errors_of(default_data), "approval", "co_approver_role phải khác approver_role")
    del default_data["approval"]["co_approver_role"]
    assert parse_pack(default_data).approval.co_approver_role is None  # tùy chọn: chỉ hiệu trưởng duyệt
    for key in ("allow_delegation", "delegate_role"):  # đã bỏ ủy quyền duyệt (02/12/2026)
        data = {**default_data, "approval": {**default_data["approval"], key: "bgh"}}
        assert has(errors_of(data), "approval", f"khóa '{key}' không còn dùng")


def test_approver_cannot_be_a_requester(default_data):
    default_data["approval"]["requester_roles"].append("principal")
    assert has(errors_of(default_data), "approval", "requester_roles không được chứa approver_role")


def test_roles_must_be_declared(default_data):
    default_data["approval"]["coordinator_roles"] = ["dept_head", "giao_vu"]
    errs = errors_of(default_data)
    assert has(errs, "(gốc)", "approval.coordinator_roles dùng vai trò chưa khai báo trong roles: giao_vu")


def test_duplicate_roles_leave_types_and_documents(default_data):
    default_data["approval"]["substitute_roles"] = ["teacher", "teacher"]
    errs = errors_of(default_data)
    assert has(errs, "approval.substitute_roles", "bị lặp")

    default_data["approval"]["substitute_roles"] = ["teacher"]
    default_data["leave_types"].append(dict(default_data["leave_types"][0]))
    default_data["policy_corpus"].append(dict(default_data["policy_corpus"][0]))
    errs = errors_of(default_data)
    assert any("mã loại nghỉ bị lặp" in e for e in errs)


def test_duplicate_policy_documents(default_data):
    default_data["policy_corpus"].append(dict(default_data["policy_corpus"][0]))
    assert any("doc_id bị lặp" in e for e in errors_of(default_data))


def test_substitute_block_and_assignment_roles_go_together(default_data):
    del default_data["substitute"]
    assert any("chỉ dùng được khi có khối substitute" in e for e in errors_of(default_data))
    default_data["approval"]["coordinator_roles"] = []
    default_data["approval"]["substitute_roles"] = []
    assert parse_pack(default_data).substitute is None


def test_substitute_block_requires_assignment_roles(default_data):
    default_data["approval"]["coordinator_roles"] = []
    assert any("coordinator_roles và approval.substitute_roles là bắt buộc" in e for e in errors_of(default_data))


def test_bad_names_and_enums(default_data):
    default_data["pack_id"] = "Truong THCS"
    default_data["approval"]["route_by"] = "campus"
    default_data["notifications"]["channel"] = "email"
    default_data["locale"] = "vietnamese"
    errs = errors_of(default_data)
    assert has(errs, "pack_id", "sai định dạng")
    assert has(errs, "approval", "khóa 'route_by' không còn dùng")
    assert has(errs, "notifications.channel", "phải là một trong")
    assert has(errs, "locale", "sai định dạng")


def test_policy_date_accepts_quoted_and_unquoted_iso(default_data):
    default_data["policy_corpus"][0]["effective_from"] = date(2021, 1, 1)
    assert parse_pack(default_data).policy_corpus[0].effective_from == date(2021, 1, 1)
    default_data["policy_corpus"][0]["effective_from"] = "01/01/2021"
    assert has(errors_of(default_data), "policy_corpus[0].effective_from", "YYYY-MM-DD")


def test_several_problems_are_all_reported_at_once(default_data):
    del default_data["approval"]["approver_role"]
    default_data["substitute"]["top_n"] = -1
    default_data["name"] = ""
    assert len(errors_of(default_data)) >= 3


def test_error_message_lists_source_and_each_path(default_data):
    default_data["substitute"]["top_n"] = 0
    with pytest.raises(PackError) as exc:
        parse_pack(default_data, "packs/x.yaml")
    text = str(exc.value)
    assert text.startswith("Pack không hợp lệ (packs/x.yaml):")
    assert "  - substitute.top_n: phải >= 1 (nhận 0)" in text


def test_pack_is_immutable(default_data):
    pack = parse_pack(default_data)
    with pytest.raises(ValidationError):
        pack.version = 2


def test_freeze_is_shallow_documented_behaviour(default_data):
    """frozen chỉ chặn gán lại trường; list/dict bên trong vẫn sửa được (khóa nông, ghi trong docstring `_Strict`)."""
    pack = parse_pack(default_data)
    with pytest.raises(ValidationError):
        pack.approval.approver_role = "bgh"
    pack.approval.requester_roles.append("x")  # không báo lỗi: đúng như đã ghi, quy ước là không sửa sau khi nạp
    assert "x" in pack.approval.requester_roles
    from src.packs.models import _Strict

    assert "NÔNG" in (_Strict.__doc__ or "")


def test_root_must_be_a_mapping():
    assert any("pack phải là một bảng khóa-giá trị" in e for e in errors_of(["a", "b"]))
