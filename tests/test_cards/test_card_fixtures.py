"""Thẻ dựng từ đầu vào cố định khớp tests/fixtures/cards/*.json (frontend dùng chung các file này làm dữ liệu mock).

Cập nhật fixture sau khi đổi builder có chủ đích: `UPDATE_CARD_FIXTURES=1 pytest tests/test_cards/test_card_fixtures.py`
rồi xem `git diff tests/fixtures/cards` trước khi commit.
"""

import json
import os
from pathlib import Path

import pytest

from tests.test_cards.fixture_inputs import SCENARIOS

FIXTURE_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "cards"
UPDATE = os.environ.get("UPDATE_CARD_FIXTURES") == "1"
CARD_TYPES = {
    "own_request",
    "pending_approval",
    "period_plan",
    "replan",
    "assigned_to_me",
    "makeup_pending",
    "delegation_draft",
    "leave_draft",
    "handover_notes",
    "handover_draft",
}
# thẻ chỉ khóa theo vai trò: người nghỉ luôn đủ vai trò, nên nút của handover_notes không có trạng thái khóa
NEVER_LOCKED = {"handover_notes"}


def render(name: str) -> str:
    detail = SCENARIOS[name]()
    return json.dumps(detail.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n"


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_card_matches_fixture(name):
    path = FIXTURE_DIR / f"{name}.json"
    text = render(name)
    if UPDATE:
        FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    assert path.exists(), f"thiếu fixture {path.name}; chạy UPDATE_CARD_FIXTURES=1"
    assert path.read_text(encoding="utf-8") == text


def test_no_stale_fixture_files():
    on_disk = {p.stem for p in FIXTURE_DIR.glob("*.json")}
    assert on_disk == set(SCENARIOS)


def test_every_card_type_has_a_clickable_and_a_locked_state():
    enabled, locked, types = set(), set(), set()
    for build in SCENARIOS.values():
        for card in build().cards:
            types.add(card.type)
            for a in card.actions:
                (locked if a.disabled_reason else enabled).add(card.type)
    assert types == CARD_TYPES
    assert enabled == CARD_TYPES, f"loại thẻ thiếu nút bấm được: {CARD_TYPES - enabled}"
    assert locked == CARD_TYPES - NEVER_LOCKED, f"loại thẻ thiếu nút khóa: {CARD_TYPES - NEVER_LOCKED - locked}"


def test_cards_never_show_technical_codes_or_tool_names():
    """Mọi chuỗi hiển thị (title, label, text...) là tiếng Việt: không có mã trạng thái hay tên công cụ."""
    banned = [
        "awaiting_", "substitute_assigned", "exemption_requested", "makeup_pending", "changes_requested", "search_knowledge",
        "send_email", "cases.", "policy.",
    ]  # fmt: skip
    visible_keys = {"title", "subtitle", "label", "text", "value", "result", "consequence", "disabled_reason", "reason", "source", "quote", "name"}

    def walk(node, path=""):
        if isinstance(node, dict):
            for k, v in node.items():
                if isinstance(v, str) and k in visible_keys:
                    for bad in banned:
                        assert bad not in v, f"{path}.{k} lộ mã kỹ thuật {bad!r}: {v!r}"
                else:
                    walk(v, f"{path}.{k}")
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, f"{path}[{i}]")

    for name, build in SCENARIOS.items():
        walk(build().model_dump(mode="json"), name)


def test_requester_never_sees_the_substitute_exemption_reason():
    for name, build in SCENARIOS.items():
        text = render(name)
        if name.startswith("own_request"):
            assert "Con ốm" not in text, name
