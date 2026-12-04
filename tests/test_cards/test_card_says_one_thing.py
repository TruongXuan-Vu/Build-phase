"""Danh sách và thẻ của cùng một đơn không nói ngược nhau: việc còn phải làm, màu trạng thái, lượt xin miễn."""

from datetime import UTC, date, datetime

import pytest

from src.services import cards as svc
from tests.test_cards import scenarios as sc
from tests.test_cards.fixture_inputs import make, period, proposal

NOTHING_LEFT = "không cần làm gì thêm"
QUOTA = "Lượt xin miễn còn lại"


@pytest.fixture
def world(flow, timetable):
    timetable(sc.SLOTS)
    return flow


async def detail(client, auth, case, who):
    r = await client.get(f"/api/v1/threads/case:{case['id']}", headers=auth(who))
    assert r.status_code == 200, r.text
    return r.json()


def card(body, kind):
    return next(c for c in body["cards"] if c["type"] == kind)


async def test_nothing_left_to_do_is_only_said_when_the_viewer_has_no_work_left(world, client, auth):
    case = await sc.awaiting_approval(world)
    await world.decide(case, "u-principal")
    head = await detail(client, auth, case, "u-head")
    assert head["thread"]["group"] == "need_action"
    stamp = card(head, "pending_approval")["stamp"]["text"]
    assert "đã duyệt đơn" in stamp and NOTHING_LEFT not in stamp
    admin = await detail(client, auth, case, "u-admin")
    assert admin["thread"]["group"] == "waiting_others"
    assert NOTHING_LEFT in card(admin, "pending_approval")["stamp"]["text"]


async def test_the_list_shows_the_same_status_badge_as_the_request_card(world, client, auth):
    case = await sc.awaiting_approval(world)
    seen = set()
    for who, kind in (("u-teacher", "own_request"), ("u-principal", "pending_approval"), ("u-head", "pending_approval")):
        body = await detail(client, auth, case, who)
        assert body["thread"]["badge"] == card(body, kind)["badge"] == {"label": "Chờ duyệt", "tone": "info"}
        seen.add(body["thread"]["group"])
    assert seen == {"need_action", "waiting_others"}


def mine(periods, **kw):
    case = make("substitute_assigned", "u-sub1", periods, **kw)
    c = svc.build_case_cards(case)[0]
    return c, [r.label for b in c.blocks if b.type == "facts" for r in b.rows], {a.id for a in c.actions}


def test_exemption_quota_is_shown_only_for_a_period_that_needs_an_exemption():
    """Từ chối trong hạn trả lời không trừ lượt xin miễn, nên lúc đó số lượt chỉ gây hiểu nhầm."""
    due = datetime(2026, 11, 23, 1, 25, tzinfo=UTC)
    rows = [(period(3, "assigned", date(2026, 11, 24), slot=3), proposal(3, "u-sub1", respond_by=due))]
    _, labels, actions = mine(rows, reply_open_period_ids=frozenset({"p3"}))
    assert "cover_decline_p3" in actions and QUOTA not in labels
    _, labels, actions = mine(rows)
    assert "request_exemption" in actions and QUOTA in labels
    _, labels, actions = mine(rows, exemptions_left=0)
    assert "request_exemption" not in actions and QUOTA in labels


def test_unreported_count_starts_on_the_teaching_day():
    rows = [(period(1, "assigned", slot=1), proposal(1, "u-sub1")), (period(3, "assigned", date(2026, 11, 24), slot=3), proposal(3, "u-sub1"))]
    assert mine(rows, today=date(2026, 11, 20))[0].subtitle == "2 tiết"
    assert mine(rows, today=date(2026, 11, 23))[0].subtitle == "2 tiết, còn 1 tiết chưa báo xong"
