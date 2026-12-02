"""Loader: đọc file YAML, lỗi file/cú pháp, cache, chọn pack bằng PACK_PATH, hai pack khác nhau không đổi code."""

import pytest

from src.config import Settings, get_settings
from src.packs import PackError, get_pack, load_pack, reload_pack
from src.packs.loader import MAX_PACK_BYTES, PROJECT_ROOT
from tests.test_packs.conftest import PACKS_DIR


def test_default_pack_loads_and_matches_process_v2():
    pack = load_pack("packs/truong-thcs.yaml")
    a = pack.approval
    assert (pack.pack_id, pack.version, pack.locale) == ("truong_thcs", 1, "vi-VN")
    assert (a.approver_role, a.co_approver_role) == ("principal", "bgh")  # Ban Giám hiệu, không ủy quyền
    assert pack.substitute.hard_constraints.same_campus is False  # một cơ sở
    assert a.requester_roles == ["teacher", "dept_head", "bgh"]  # hiệu trưởng xin nghỉ ngoài hệ thống
    assert a.coordinator_roles == ["dept_head", "principal", "bgh"]  # tổ trưởng bố trí, không duyệt
    assert a.substitute_roles == ["teacher", "dept_head"]
    assert "dept_head" != a.approver_role and a.co_approver_role != a.approver_role
    assert [t.code for t in pack.leave_types] == ["annual", "sick", "personal"]
    assert pack.leave_type("sick").needs_attachment is True and pack.leave_type("nope") is None


def test_default_pack_pending_interview_parameters_have_documented_defaults():
    pack = load_pack("packs/truong-thcs.yaml")
    s, hc = pack.substitute, pack.substitute.hard_constraints
    # đã xác nhận với trường 18/11: không có trần tiết mỗi ngày/tuần
    assert (hc.no_timetable_conflict, hc.max_periods_per_day, hc.max_periods_per_week) == (True, None, None)
    assert hc.require_same_subject is False
    assert (s.top_n, s.response_timeout_hours, s.max_exemption_requests, s.warn_on_exam) == (3, 24, 1, True)
    assert s.soft_preferences == ["rotation", "same_subject", "same_department", "class_continuity"]
    assert (s.workload_standard.periods_per_week, s.workload_standard.periods_per_year) == (19, 665)  # chỉ thống kê
    assert s.rank_candidates is True
    assert pack.approval.principal_scope == "tenant"
    assert pack.notifications.channel == "in_app"
    assert str(pack.policy_corpus[0].effective_from) == "2021-01-01"


def test_every_pack_file_in_packs_dir_is_valid():
    files = sorted(PACKS_DIR.glob("*.yaml"))
    assert {f.name for f in files} >= {"truong-thcs.yaml", "bo07.yaml"}
    for f in files:
        load_pack(f)


def test_absolute_and_relative_paths_give_the_same_pack():
    assert load_pack(PROJECT_ROOT / "packs" / "bo07.yaml") == load_pack("packs/bo07.yaml")


def test_missing_file_names_the_env_variable():
    with pytest.raises(PackError, match="PACK_PATH") as exc:
        load_pack("packs/khong-co.yaml")
    assert "packs/khong-co.yaml" in str(exc.value)


def test_yaml_syntax_error_reports_line(write_pack):
    path = write_pack("pack_id: x\napproval: [unclosed\n")
    with pytest.raises(PackError, match=r"dòng \d+, cột \d+"):
        load_pack(path)


def test_empty_file_and_non_mapping_root(write_pack):
    for text in ("", "- a\n- b\n", "just text"):
        with pytest.raises(PackError, match="bảng khóa-giá trị"):
            load_pack(write_pack(text))


def test_yaml_is_loaded_with_safe_load_only(write_pack):
    path = write_pack("pack_id: !!python/object/apply:os.getcwd []\n")
    with pytest.raises(PackError):  # thẻ !!python không được thực thi
        load_pack(path)


def test_oversized_file_is_refused(write_pack):
    path = write_pack("# " + "x" * MAX_PACK_BYTES + "\n")
    with pytest.raises(PackError, match="quá lớn"):
        load_pack(path)


def test_invalid_pack_file_reports_path_of_the_bad_key(default_data, write_pack):
    default_data["substitute"]["hard_constraints"] = [{"max_periods_per_day": -3}]
    path = write_pack(default_data)
    with pytest.raises(PackError) as exc:
        load_pack(path)
    assert "substitute.hard_constraints.max_periods_per_day: phải >= 1 (nhận -3)" in str(exc.value)


def test_pack_path_setting_defaults_to_the_school_pack(monkeypatch):
    monkeypatch.delenv("PACK_PATH", raising=False)
    assert Settings(_env_file=None).pack_path == "packs/truong-thcs.yaml"


def test_get_pack_uses_default_and_caches(monkeypatch):
    monkeypatch.delenv("PACK_PATH", raising=False)
    first = get_pack()
    assert first.pack_id == "truong_thcs"
    assert get_pack() is first  # cache: cùng một đối tượng
    reload_pack()
    again = get_pack()
    assert again == first and again is not first


def test_get_pack_follows_pack_path_env(monkeypatch):
    monkeypatch.setenv("PACK_PATH", "packs/bo07.yaml")
    get_settings.cache_clear()
    reload_pack()
    assert get_pack().pack_id == "bo07"


def test_get_pack_fails_fast_on_a_broken_pack(monkeypatch, default_data, write_pack):
    default_data["approval"].pop("approver_role")
    monkeypatch.setenv("PACK_PATH", str(write_pack(default_data)))
    get_settings.cache_clear()
    reload_pack()
    with pytest.raises(PackError, match="approval.approver_role"):
        get_pack()


def test_two_packs_behave_differently_without_any_code_change():
    school, company = load_pack("packs/truong-thcs.yaml"), load_pack("packs/bo07.yaml")
    assert school.approval.approver_role == "principal" and company.approval.approver_role == "manager"
    assert school.approvers_for("teacher") == ["principal", "bgh"]
    assert company.approvers_for("employee") == ["manager", "deputy"]
    assert school.can_request("teacher") and not school.can_request("principal")
    assert company.can_request("employee") and not company.can_request("manager")
    assert school.can_request("teacher") and not company.can_request("teacher")  # vai trò khác nhau giữa hai pack
    assert school.substitute is not None and company.substitute is None  # pack doanh nghiệp không có dạy thay
    assert {t.code for t in school.leave_types} != {t.code for t in company.leave_types}
    assert (school.pack_id, company.pack_id) == ("truong_thcs", "bo07")


def test_a_new_pack_is_just_a_new_file(default_data, write_pack, monkeypatch):
    """Đổi quy chế = sửa YAML: pack mới có hiệu trưởng khác tên, không có phó hiệu trưởng cùng duyệt, nghiêm hơn về số tiết."""
    default_data["pack_id"] = "truong_khac"
    default_data["roles"]["head"] = "Hiệu trưởng"
    default_data["approval"].update(approver_role="head", co_approver_role=None)
    default_data["approval"]["coordinator_roles"] = ["dept_head", "head"]
    default_data["substitute"]["hard_constraints"] = [{"max_periods_per_day": 3}, {"max_periods_per_week": 12}]
    default_data["substitute"]["max_exemption_requests"] = None  # không giới hạn
    monkeypatch.setenv("PACK_PATH", str(write_pack(default_data)))
    get_settings.cache_clear()
    reload_pack()
    pack = get_pack()
    assert pack.approvers_for("teacher") == ["head"]  # chỉ hiệu trưởng duyệt
    assert pack.substitute.hard_constraints.max_periods_per_day == 3
    assert pack.substitute.max_exemption_requests is None


def test_approvers_for_follows_v2_rules():
    pack = load_pack("packs/truong-thcs.yaml")
    assert pack.approvers_for("dept_head") == ["principal", "bgh"]
    assert pack.approvers_for("bgh") == ["principal"]  # phó hiệu trưởng không duyệt đơn của phó hiệu trưởng
    assert pack.approvers_for("principal") == []  # hiệu trưởng xin nghỉ ngoài hệ thống
    assert pack.approvers_for("admin") == [] and pack.approvers_for("khong_co") == []
