"""Xác nhận trước việc báo cho người khác (gửi đơn): trợ lý dừng ở interrupt HITL, chỉ gửi khi người dùng đồng ý qua
/chat/resume. Agent offline thật (không cần API key). Và: client bấm Dừng giữa luồng stream không làm hỏng trạng thái."""

import asyncio
import json

import pytest
from langgraph.checkpoint.memory import MemorySaver

from src.agents.graph import build_graph
from src.agents.offline import BLOCKED_TEXT, offline_generate, offline_reason, submit_route
from src.agents.verifier import WRITE_NOTE, verify
from src.api import routes
from src.models.schemas import AgentDecision
from src.services import chat_stream
from tests.conftest import fake_generate

CHAT, RESUME, STREAM = "/api/v1/chat", "/api/v1/chat/resume", "/api/v1/chat/stream"
CASES = "/api/v1/cases"


@pytest.fixture
def offline_agent(monkeypatch):
    graph = build_graph(reason_fn=offline_reason, generate_fn=offline_generate, checkpointer=MemorySaver())
    monkeypatch.setattr(routes, "agent", graph)
    return graph


async def state_of(client, auth, case, who="u-teacher"):
    return (await client.get(f"{CASES}/{case['id']}", headers=auth(who))).json()["state"]


async def ask_to_submit(client, auth, who="u-teacher", message="Gửi đơn giúp tôi"):
    r = await client.post(CHAT, json={"message": message}, headers=auth(who))
    assert r.status_code == 200, r.text
    return r.json()


# ---------- định tuyến ----------


@pytest.mark.parametrize("query", ["Gửi đơn giúp tôi", "nộp đơn đi", "gửi duyệt giúp mình", "Gửi giúp tôi đơn nhé"])
def test_submit_requests_route_to_the_confirmed_submit_tool(query):
    decision = submit_route(query)
    assert decision is not None and decision.tool_name == "submit_my_leave"


@pytest.mark.parametrize(
    "query", ["Gửi đơn cho ai?", "Tôi muốn gửi đơn xin nghỉ ốm ngày 25/11", "duyệt đơn giúp tôi", "hủy đơn giúp tôi"]
)
def test_questions_new_leave_and_other_writes_do_not_submit(query):
    assert submit_route(query) is None


# ---------- hỏi xác nhận, chỉ gửi khi đồng ý ----------


async def test_submit_stops_for_confirmation_and_sends_only_after_approve(client, auth, new_case, offline_agent):
    case = await new_case()
    first = await ask_to_submit(client, auth)
    assert first["response"].startswith("[CẦN PHÊ DUYỆT]")
    assert "tới Ban Giám hiệu" in first["response"] and "rút được khi chưa duyệt" in first["response"]
    assert await state_of(client, auth, case) == "draft"  # chưa gửi gì khi chưa đồng ý

    resumed = await client.post(
        RESUME, json={"session_id": first["session_id"], "resume": "approve"}, headers=auth("u-teacher")
    )
    assert resumed.status_code == 200, resumed.text
    assert "Đơn đã được gửi" in resumed.json()["response"]
    assert WRITE_NOTE not in resumed.json()["response"]  # việc đã làm thật sau xác nhận: verifier không gỡ câu này
    assert await state_of(client, auth, case) == "awaiting_approval"

    conv = (await client.get("/api/v1/assistant/conversation", headers=auth("u-teacher"))).json()
    assert [m["role"] for m in conv["messages"]] == ["user", "assistant", "user", "assistant"]
    assert conv["messages"][2]["text"] == "Đồng ý"


async def test_reject_sends_nothing(client, auth, new_case, offline_agent):
    case = await new_case()
    first = await ask_to_submit(client, auth)
    r = await client.post(RESUME, json={"session_id": first["session_id"], "resume": "reject"}, headers=auth("u-teacher"))
    assert r.status_code == 200 and BLOCKED_TEXT in r.json()["response"]
    assert await state_of(client, auth, case) == "draft"


async def test_nothing_to_submit_gives_a_reason_without_asking(client, auth, offline_agent):
    out = await ask_to_submit(client, auth)
    assert not out["response"].startswith("[CẦN PHÊ DUYỆT]")
    assert "chưa có đơn nháp" in out["response"]


async def test_two_drafts_ask_which_one_instead_of_guessing(client, auth, new_case, offline_agent):
    a = await new_case()
    b = await new_case(date_from="2026-11-27", date_to="2026-11-27")
    out = await ask_to_submit(client, auth)
    assert not out["response"].startswith("[CẦN PHÊ DUYỆT]")
    assert a["id"] in out["response"] and b["id"] in out["response"]


async def test_a_case_changed_after_the_question_is_not_sent(client, auth, new_case, flow, offline_agent):
    case = await new_case()
    first = await ask_to_submit(client, auth)
    await flow.patch(case, reason="Lý do mới")  # đơn đổi (version tăng) giữa lúc hỏi và lúc đồng ý
    r = await client.post(RESUME, json={"session_id": first["session_id"], "resume": "approve"}, headers=auth("u-teacher"))
    assert r.status_code == 200 and "Chưa gửi được" in r.json()["response"]
    assert await state_of(client, auth, case) == "draft"


async def test_role_that_does_not_file_leave_is_not_asked(client, auth, offline_agent):
    out = await ask_to_submit(client, auth, who="u-principal")
    assert not out["response"].startswith("[CẦN PHÊ DUYỆT]")
    assert "không gửi đơn" in out["response"]


async def test_stream_emits_interrupt_with_a_plain_question(client, auth, new_case, offline_agent):
    await new_case()
    r = await client.post(STREAM, json={"message": "Gửi đơn giúp tôi"}, headers=auth("u-teacher"))
    events = [
        (b.split("\n")[0][7:], json.loads(b.split("\n")[1][6:]))
        for b in r.text.split("\n\n")
        if b.startswith("event: ")
    ]
    name, data = events[-1]
    assert name == "interrupt"
    assert data["action"] == "Gửi đơn tới Ban Giám hiệu" and "Ban Giám hiệu" in data["question"]
    assert data["resume_path"] == RESUME and "submit_my_leave" not in r.text  # không lộ tên công cụ


def test_verifier_keeps_a_write_claim_only_when_the_user_confirmed_it():
    text = "Trợ lý vừa gửi đơn của bạn tới Ban Giám hiệu."
    assert verify(text, citation_ids=set(), looked_up_policy=False).issues == ["claimed_write"]
    assert verify(text, citation_ids=set(), looked_up_policy=False, performed_write=True).answer == text


# ---------- client bấm Dừng giữa luồng ----------


class SlowReasoner:
    """Lượt đầu: chậm ở bước suy luận (để client kịp hủy); các lượt sau trả lời ngay."""

    def __init__(self):
        self.calls = 0

    async def __call__(self, state):
        self.calls += 1
        if state.get("query") == "câu dài":
            await asyncio.sleep(5)
        return AgentDecision(thought="t", action="final", enough_data=True, final_answer="ok")


async def test_cancelling_a_stream_midway_leaves_the_thread_usable_and_saves_no_partial_answer():
    graph = build_graph(reason_fn=SlowReasoner(), generate_fn=fake_generate, checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": "dung-giua-chung"}}
    saved: list[str] = []

    async def save(text):
        saved.append(text)

    events = chat_stream.recorded(
        chat_stream.stream_events(graph, {"query": "câu dài"}, config, "dung-giua-chung", lambda *_: []), save
    )
    names = [(await anext(events))[0], (await anext(events))[0]]
    assert names == ["meta", "status"]
    task = asyncio.ensure_future(anext(events))
    await asyncio.sleep(0.05)
    task.cancel()  # Starlette hủy generator khi client ngắt kết nối
    with pytest.raises(asyncio.CancelledError):
        await task
    await events.aclose()
    assert saved == []  # không lưu câu trả lời dở

    # lượt sau trên cùng thread chạy trọn vẹn từ đầu, không dính gì của lượt bị hủy
    result = await graph.ainvoke({"query": "câu mới"}, config=config)
    assert result["response"].startswith("FAKE ANSWER for 'câu mới'")
    assert result["tool_trace"] == [] and result.get("pending_action") is None
