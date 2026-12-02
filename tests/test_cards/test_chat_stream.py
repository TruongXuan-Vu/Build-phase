"""POST /chat/stream: thứ tự sự kiện, interrupt, lỗi giữa chừng, keep-alive, thẻ dựng từ DB, không lộ tên công cụ."""

import asyncio
import json

import pytest

from src.api import routes
from src.models.schemas import AgentDecision
from src.services import chat_stream
from tests.conftest import ScriptedReasoner, make_test_graph
from tests.test_cards import scenarios as sc
from tests.test_cards.fixture_inputs import SCENARIOS

STREAM = "/api/v1/chat/stream"
RESUME = "/api/v1/chat/resume"


@pytest.fixture(autouse=True)
def _fake_tools(fake_tools):
    """Tool giả `fake_risky` (HITL) và `echo`: agent thật không có tool rủi ro."""
    return fake_tools


def parse(text: str) -> list[tuple[str, dict]]:
    """Tách các sự kiện SSE (bỏ dòng chú thích keep-alive)."""
    events = []
    for block in text.split("\n\n"):
        lines = [ln for ln in block.split("\n") if ln and not ln.startswith(":")]
        if not lines:
            continue
        assert lines[0].startswith("event: ") and lines[1].startswith("data: "), block
        events.append((lines[0][7:], json.loads(lines[1][6:])))
    return events


def names(events):
    return [e for e, _ in events]


def final(answer="ok") -> AgentDecision:
    return AgentDecision(thought="t", action="final", enough_data=True, final_answer=answer)


def tool() -> AgentDecision:
    return AgentDecision(
        thought="tra cứu", action="tool", tool_name="lookup_policy", tool_args={"question": "nghỉ phép"}, enough_data=False
    )


def email() -> AgentDecision:
    return AgentDecision(
        thought="gửi", action="tool", tool_name="fake_risky",
        tool_args={"to": "a@example.com"},
    )  # fmt: skip


async def post(client, auth, who="u-teacher", **body):
    return await client.post(STREAM, json={"message": "Xin chào", **body}, headers=auth(who))


class FakeAgent:
    """Agent giả phát sẵn các `updates`; phần tử là Exception thì ném ra giữa chừng."""

    def __init__(self, chunks, delay=0.0):
        self.chunks, self.delay = chunks, delay

    async def astream(self, payload, config=None, stream_mode=None):
        assert stream_mode == ["updates", "messages"]
        for chunk in self.chunks:
            await asyncio.sleep(self.delay)
            if isinstance(chunk, Exception):
                raise chunk
            yield chunk


@pytest.fixture
def use_agent(monkeypatch):
    def _use(agent):
        monkeypatch.setattr(routes, "agent", agent)
        return agent

    return _use


async def test_login_is_required_before_anything_is_streamed(client):
    r = await client.post(STREAM, json={"message": "Chào"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "unauthenticated"


async def test_a_session_that_is_not_yours_is_a_plain_404_not_a_stream(client, auth):
    r = await post(client, auth, session_id="khong-phai-cua-ban")
    assert r.status_code == 404 and r.headers["content-type"].startswith("application/json")
    r = await client.post(STREAM, json={"message": ""}, headers=auth("u-teacher"))
    assert r.status_code == 400  # body sai: lỗi HTTP chuẩn


async def test_happy_path_event_order_and_headers(client, auth, use_agent):
    use_agent(make_test_graph(ScriptedReasoner([tool(), final("Đã trả lời xong")])))
    r = await post(client, auth)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    assert r.headers["x-accel-buffering"] == "no" and r.headers["cache-control"] == "no-cache"
    events = parse(r.text)
    assert names(events)[0] == "meta" and names(events)[-1] == "done"
    assert names(events).count("done") == 1 and "error" not in names(events) and "interrupt" not in names(events)
    assert set(names(events)) <= {"meta", "status", "done"}
    session_id = events[0][1]["session_id"]
    assert len(session_id) == 32 and events[-1][1]["session_id"] == session_id
    assert "Đã trả lời xong" in events[-1][1]["response"] or "FAKE ANSWER" in events[-1][1]["response"]
    statuses = [d["text"] for e, d in events if e == "status"]
    assert statuses[0] == "Đang hiểu câu hỏi" and statuses[-1] == "Đang soạn câu trả lời"
    # mỗi lần tra cứu là MỘT bước có việc + kết quả; nhãn tạm (hiểu câu hỏi, soạn trả lời) không phải bước
    steps = [d["text"] for e, d in events if e == "status" and d.get("step")]
    assert len(steps) == 1 and steps[0].startswith("Tra quy chế của trường: ")
    assert "Đang kiểm tra yêu cầu" not in statuses and statuses.count("Đang hiểu câu hỏi") == 1
    assert len(statuses) == len(set(statuses)) or statuses == [s for i, s in enumerate(statuses) if i == 0 or s != statuses[i - 1]]


async def test_statuses_are_vietnamese_labels_and_never_leak_tool_names(client, auth, use_agent):
    use_agent(make_test_graph(ScriptedReasoner([tool(), final()])))
    events = parse((await post(client, auth)).text)
    # `done.response` là lời của LLM (do model quyết định); mọi sự kiện còn lại do server sinh và không được lộ tên nội bộ
    own = json.dumps([(e, d) for e, d in events if e != "done"], ensure_ascii=False)
    for leak in ("lookup_policy", "fake_risky", "tool_trace", "guardrail_check", "finalize", "human_review"):
        assert leak not in own, leak


async def test_an_existing_session_of_yours_can_continue_in_the_stream(client, auth, use_agent):
    use_agent(make_test_graph(ScriptedReasoner([final("một"), final("hai")])))
    first = parse((await post(client, auth)).text)
    sid = first[0][1]["session_id"]
    second = parse((await post(client, auth, session_id=sid)).text)
    assert second[0][1]["session_id"] == sid and names(second)[-1] == "done"
    other = await post(client, auth, who="u-principal", session_id=sid)
    assert other.status_code == 404  # người khác không dùng được thread của bạn


async def test_interrupt_ends_the_stream_without_done_and_resumes_over_http(client, auth, use_agent):
    use_agent(make_test_graph(ScriptedReasoner([email(), final("Đã gửi")])))
    r = await post(client, auth, message="Gửi email nhắc họp")
    events = parse(r.text)
    assert names(events)[0] == "meta" and names(events)[-1] == "interrupt"
    assert "done" not in names(events) and "error" not in names(events)
    data = events[-1][1]
    assert data["action"] == chat_stream.DEFAULT_ACTION_LABEL and data["resume_path"] == "/api/v1/chat/resume"
    assert data["session_id"] == events[0][1]["session_id"] and data["question"]
    for leak in ("fake_risky", "a@example.com"):
        assert leak not in r.text
    resumed = await client.post(RESUME, json={"session_id": data["session_id"], "resume": "approve"}, headers=auth("u-teacher"))
    assert resumed.status_code == 200 and resumed.json()["confirmation"] is None


async def test_unknown_risky_action_gets_a_generic_label(client, auth, use_agent):
    use_agent(FakeAgent([{"__interrupt__": ({"tool": "xoa_du_lieu", "args": {}},)}]))
    events = parse((await post(client, auth)).text)
    assert events[-1] == (
        "interrupt",
        {
            "session_id": events[0][1]["session_id"],
            "question": chat_stream.DEFAULT_QUESTION,
            "action": chat_stream.DEFAULT_ACTION_LABEL,
            "resume_path": "/api/v1/chat/resume",
        },
    )


async def test_error_midway_becomes_one_generic_error_event_and_no_done(client, auth, use_agent):
    use_agent(FakeAgent([{"reason": {}}, RuntimeError("khóa bí mật sk-123 và chi tiết nội bộ")]))
    r = await post(client, auth)
    assert r.status_code == 200  # đã mở stream nên vẫn là 200; lỗi nằm trong sự kiện
    events = parse(r.text)
    assert names(events) == ["meta", "status", "error"]
    assert events[-1][1] == {"code": "llm_unavailable", "message": chat_stream.ERROR_MESSAGE}
    assert "sk-123" not in r.text and "chi tiết nội bộ" not in r.text


async def test_a_graph_that_fails_before_any_step_still_yields_error_not_a_dropped_connection(client, auth, use_agent):
    use_agent(FakeAgent([ValueError("hỏng ngay từ đầu")]))
    assert names(parse((await post(client, auth)).text)) == ["meta", "status", "error"]  # "Đang hiểu câu hỏi" phát ngay


async def test_card_events_are_built_from_the_database_for_the_caller(client, auth, use_agent, flow, timetable):
    timetable(sc.SLOTS)
    case = await sc.awaiting_approval(flow)
    refs = [f"case:{case['id']}", "case:khong-ton-tai", f"case:{case['id']}", "delegation:khong-co", 123]
    use_agent(FakeAgent([{"finalize": {"response": "Có một đơn đang chờ bạn", "card_refs": refs}}]))
    events = parse((await post(client, auth, who="u-principal")).text)
    assert names(events) == ["meta", "status", "status", "card", "done"]
    card = events[3][1]["card"]
    assert card["type"] == "pending_approval" and card["case_id"] == case["id"]
    assert [a["id"] for a in card["actions"] if a["disabled_reason"] is None] == [
        "approve", "approve_partial", "return", "request_changes", "reject"
    ]
    # cùng ref nhưng người xem không có quyền: không có thẻ, không lộ
    outsider = parse((await post(client, auth, who="u-teacher-van")).text)
    assert names(outsider) == ["meta", "status", "status", "done"]
    other_tenant = parse((await post(client, auth, who="u-principal-t2")).text)
    assert "card" not in names(other_tenant)


async def test_the_card_event_does_not_depend_on_what_the_llm_wrote(client, auth, use_agent, flow, timetable):
    """Agent chỉ nêu id luồng; nội dung và nút luôn do server dựng, nên LLM bịa nhãn nút cũng không có tác dụng."""
    timetable(sc.SLOTS)
    case = await sc.awaiting_approval(flow)
    forged = {"card_refs": [f"case:{case['id']}"], "cards": [{"actions": [{"label": "Xóa tất cả"}]}]}
    use_agent(FakeAgent([{"finalize": {"response": "ok", **forged}}]))
    r = await post(client, auth, who="u-principal")
    events = parse(r.text)
    assert "Xóa tất cả" not in r.text
    cards = [d["card"] for e, d in events if e == "card"]
    assert [c["type"] for c in cards] == ["pending_approval"]


async def test_keepalive_comment_is_sent_while_the_agent_is_silent(client, auth, use_agent, monkeypatch):
    monkeypatch.setattr(chat_stream, "KEEPALIVE_SECONDS", 0.02)
    use_agent(FakeAgent([{"finalize": {"response": "chậm"}}], delay=0.15))
    r = await post(client, auth)
    assert ": keep-alive\n\n" in r.text
    assert names(parse(r.text))[-1] == "done"  # chú thích không phá thứ tự sự kiện


async def test_with_keepalive_passes_chunks_through_and_stops_cleanly():
    async def source():
        for i in range(3):
            yield f"chunk{i}"

    out = [c async for c in chat_stream.with_keepalive(source(), 5)]
    assert out == ["chunk0", "chunk1", "chunk2"]


async def test_the_json_chat_endpoint_is_unchanged(client, auth, use_agent):
    use_agent(make_test_graph(ScriptedReasoner([final("ok")])))
    r = await client.post("/api/v1/chat", json={"message": "Chào"}, headers=auth("u-teacher"))
    assert r.status_code == 200 and {"response", "analysis", "session_id"} <= set(r.json())


async def test_tokens_stream_only_from_the_answer_node_and_done_carries_the_verified_text():
    """Chữ phát dần chỉ lấy từ node finalize (không lấy JSON của bước suy luận); `done.response` là bản đã kiểm."""
    from langchain_core.messages import AIMessageChunk

    chunks = [
        ("messages", (AIMessageChunk(content='{"action":'), {"langgraph_node": "reason"})),
        ("updates", {"reason": {"last_decision": {}}}),
        ("messages", (AIMessageChunk(content="", tool_call_chunks=[{"name": "x", "args": "{}", "index": 0}]), {"langgraph_node": "finalize"})),
        ("messages", (AIMessageChunk(content="Hiện "), {"langgraph_node": "finalize"})),
        ("messages", (AIMessageChunk(content="chưa có đơn."), {"langgraph_node": "finalize"})),
        ("updates", {"finalize": {"response": "Hiện chưa có đơn."}}),
        ("updates", {"verify": {"response": "Hiện chưa có đơn (đã kiểm)."}}),
    ]  # fmt: skip
    events = [e async for e in chat_stream.stream_events(FakeAgent(chunks), {}, {}, "s1", lambda refs, draft: [])]
    assert [d["text"] for e, d in events if e == "token"] == ["Hiện ", "chưa có đơn."]
    assert events[-1] == ("done", {"session_id": "s1", "response": "Hiện chưa có đơn (đã kiểm).", "citations": []})


async def test_the_draft_card_arrives_once_and_before_the_answer_is_written():
    from langchain_core.messages import AIMessageChunk

    draft = {"leave_type": "sick"}
    act = {"tool_trace": [{"tool": "draft_leave_request", "output": "Đã soạn"}], "draft_leave": draft}
    chunks = [
        ("updates", {"act": act}),
        ("updates", {"act": {**act, "tool_trace": act["tool_trace"] * 2}}),
        ("messages", (AIMessageChunk(content="Đã soạn đơn."), {"langgraph_node": "finalize"})),
        ("updates", {"finalize": {"response": "Đã soạn đơn."}}),
    ]
    card = SCENARIOS["leave_draft_ready"]().cards[0]
    events = [e async for e in chat_stream.stream_events(FakeAgent(chunks), {}, {}, "s1", lambda _refs, d: [card] if d else [])]
    names = [e for e, _ in events]
    assert names.count("card") == 1 and names.index("card") < names.index("token")


def test_step_text_says_what_was_looked_up_and_the_result_without_tool_names():
    st = chat_stream.step_text
    assert st({"tool": "cases_to_approve", "output": "Hiện không có đơn nào chờ bạn duyệt."}) == (
        "Xem đơn chờ bạn duyệt: Hiện không có đơn nào chờ bạn duyệt."
    )
    many = {"tool": "list_my_cases", "output": "Đơn nghỉ của bạn, mới nhất trước:\n- a\n- b"}
    assert st(many) == "Xem đơn nghỉ của bạn: Đơn nghỉ của bạn, mới nhất trước (2 mục)"
    assert st({"tool": "lookup_policy", "output": "..."}, citations=2) == "Tra quy chế của trường: tìm thấy 2 đoạn liên quan"
    assert st({"tool": "echo", "output": "TOOL_ERROR: boom"}) == "Tra cứu thông tin: chưa tra được"
    assert "echo" not in st({"tool": "echo", "output": "x"}) and "boom" not in st({"tool": "x", "output": "TOOL_ERROR: boom"})
