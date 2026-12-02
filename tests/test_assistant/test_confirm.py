"""Xác nhận trước việc báo cho người khác (gửi đơn): trợ lý dừng ở interrupt HITL, chỉ gửi khi người dùng đồng ý qua
/chat/resume. Graph thật với LLM giả (`scripted_agent`, luật gửi đơn của guards.py chạy như ở production). Và: client bấm Dừng giữa luồng stream không làm hỏng trạng thái."""

import asyncio
import json

import pytest
from langgraph.checkpoint.memory import MemorySaver

from src.agents.graph import DISABLED_TEXT, build_graph
from src.agents.guards import submit_route
from src.agents.verifier import WRITE_NOTE, verify
from src.api import routes
from src.models.schemas import AgentDecision
from src.services import chat_stream
from tests.conftest import fake_generate

CHAT, RESUME, STREAM = "/api/v1/chat", "/api/v1/chat/resume", "/api/v1/chat/stream"
CASES = "/api/v1/cases"


@pytest.fixture
def agent(scripted_agent):
    return scripted_agent()


async def state_of(client, auth, case, who="u-teacher"):
    return (await client.get(f"{CASES}/{case['id']}", headers=auth(who))).json()["state"]


async def ask_to_submit(client, auth, who="u-teacher", message="Gửi đơn giúp tôi"):
    r = await client.post(CHAT, json={"message": message}, headers=auth(who))
    assert r.status_code == 200, r.text
    return r.json()


# ---------- định tuyến ----------


@pytest.mark.parametrize(
    "query", ["Gửi đơn giúp tôi", "nộp đơn đi", "gửi duyệt giúp mình", "Gửi giúp tôi đơn nhé", "Đúng rồi, gửi đơn đi"]
)
def test_submit_requests_route_to_the_confirmed_submit_tool(query):
    decision = submit_route(query)
    assert decision is not None and decision.tool_name == "submit_my_leave"


@pytest.mark.parametrize(
    "query", ["Gửi đơn cho ai?", "Tôi muốn gửi đơn xin nghỉ ốm ngày 25/11", "duyệt đơn giúp tôi", "hủy đơn giúp tôi"]
)
def test_questions_new_leave_and_other_writes_do_not_submit(query):
    assert submit_route(query) is None


# ---------- hỏi xác nhận, chỉ gửi khi đồng ý ----------


async def test_submit_stops_for_confirmation_and_sends_only_after_approve(client, auth, new_case, agent):
    case = await new_case()
    first = await ask_to_submit(client, auth)
    assert first["confirmation"] is not None
    assert "tới Hiệu trưởng hoặc Thành viên Ban Giám hiệu?" in first["response"]  # người duyệt lấy từ cấu hình
    assert "rút được khi chưa duyệt" in first["response"]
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


async def test_reject_sends_nothing(client, auth, new_case, agent):
    case = await new_case()
    first = await ask_to_submit(client, auth)
    r = await client.post(RESUME, json={"session_id": first["session_id"], "resume": "reject"}, headers=auth("u-teacher"))
    assert r.status_code == 200 and "Đơn đã được gửi" not in r.json()["response"]
    assert await state_of(client, auth, case) == "draft"


async def test_nothing_to_submit_gives_a_reason_without_asking(client, auth, agent):
    out = await ask_to_submit(client, auth)
    assert out["confirmation"] is None
    assert "chưa có đơn nháp" in out["response"]


async def test_two_drafts_ask_which_one_instead_of_guessing(client, auth, new_case, agent):
    a = await new_case()
    b = await new_case(date_from="2026-11-27", date_to="2026-11-27")
    out = await ask_to_submit(client, auth)
    assert out["confirmation"] is None
    assert a["id"] in out["response"] and b["id"] in out["response"]


async def test_a_case_changed_after_the_question_is_not_sent(client, auth, new_case, flow, agent):
    case = await new_case()
    first = await ask_to_submit(client, auth)
    await flow.patch(case, reason="Lý do mới")  # đơn đổi (version tăng) giữa lúc hỏi và lúc đồng ý
    r = await client.post(RESUME, json={"session_id": first["session_id"], "resume": "approve"}, headers=auth("u-teacher"))
    assert r.status_code == 200 and "Chưa gửi được" in r.json()["response"]
    assert await state_of(client, auth, case) == "draft"


async def test_role_that_does_not_file_leave_is_not_asked(client, auth, agent):
    out = await ask_to_submit(client, auth, who="u-principal")
    assert out["confirmation"] is None
    assert "không gửi đơn" in out["response"]


async def test_stream_emits_interrupt_with_a_plain_question(client, auth, new_case, agent):
    await new_case()
    r = await client.post(STREAM, json={"message": "Gửi đơn giúp tôi"}, headers=auth("u-teacher"))
    events = [
        (b.split("\n")[0][7:], json.loads(b.split("\n")[1][6:]))
        for b in r.text.split("\n\n")
        if b.startswith("event: ")
    ]
    name, data = events[-1]
    assert name == "interrupt"
    assert data["action"] == "Gửi đơn tới Hiệu trưởng hoặc Thành viên Ban Giám hiệu" and "Ban Giám hiệu" in data["question"]
    assert data["resume_path"] == RESUME and "submit_my_leave" not in r.text  # không lộ tên công cụ


def test_verifier_keeps_a_write_claim_only_when_the_user_confirmed_it():
    text = "Trợ lý vừa gửi đơn của bạn tới Ban Giám hiệu."
    assert verify(text, citation_ids=set(), looked_up_policy=False).issues == ["claimed_write"]
    assert verify(text, citation_ids=set(), looked_up_policy=False, performed={"submit_my_leave"}).answer == text


# ---------- không có khóa API: Trợ lý tắt, phần còn lại không đổi ----------


async def test_without_a_key_chat_answers_one_fixed_sentence_and_health_says_disabled(client, auth, monkeypatch):
    from src.config import get_settings

    monkeypatch.setattr(get_settings(), "openai_api_key", "")
    monkeypatch.setattr(routes, "agent", build_graph())
    for message in ("Tôi xin nghỉ ốm ngày 23/11 vì sốt", "Gửi đơn giúp tôi", "xin chào"):
        r = await client.post("/api/v1/chat", json={"message": message}, headers=auth("u-teacher"))
        assert r.status_code == 200 and r.json()["response"] == DISABLED_TEXT, message
        assert r.json()["confirmation"] is None
    r = await client.post("/api/v1/chat/stream", json={"message": "xin chào"}, headers=auth("u-teacher"))
    assert r.status_code == 200 and DISABLED_TEXT in r.text
    assert (await client.get("/health")).json()["agent_mode"] == "disabled"
    assert (await client.get("/api/v1/cases", headers=auth("u-teacher"))).status_code == 200  # phần còn lại không đổi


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


# ---------- review backend v2: resume chỉ khi còn câu hỏi chờ, câu hỏi đúng luồng, không lộ tên công cụ ----------


@pytest.mark.parametrize(
    "query",
    [
        "không gửi đơn nữa",
        "Đừng gửi đơn",
        "chưa gửi đơn vội",
        "thôi khỏi gửi đơn",
        "Tôi không muốn nộp đơn",
        "khoan gửi đơn",
        "Khoan, khoan gửi đơn đã",
        "đừng gửi",
        "không gửi nữa",
        "khoan gửi",
    ],
)
def test_negated_submit_requests_do_not_route_to_submit(query):
    assert submit_route(query) is None


@pytest.mark.parametrize(
    "query",
    [
        "Gửi đơn làm gì, không cần nữa",  # phủ định đứng SAU động từ
        "gửi đơn nữa làm gì",
        "dung gui don",  # "đừng" viết không dấu
        "hủy gửi đơn",
    ],
)
def test_negation_after_the_verb_or_without_accents_does_not_submit(query):
    assert submit_route(query) is None


@pytest.mark.parametrize(
    "query",
    [
        "Thôi, gửi đơn đi",  # "thôi" ở mệnh đề khác, không phủ định động từ gửi
        "Không sao, gửi đơn giúp tôi",
        "Tôi chưa gửi đơn, gửi giúp tôi",  # mệnh đề cuối là yêu cầu gửi
        "Gửi đơn đi thôi",
        "Gửi đơn đi, khỏi cần hỏi lại",
        "Gửi đơn đi, không cần xác nhận lại đâu",
        "Gửi đơn đi, hỏi lại làm gì",
    ],
)
def test_negation_in_another_clause_does_not_block_a_real_submit(query):
    decision = submit_route(query)
    assert decision is not None and decision.tool_name == "submit_my_leave"


async def test_not_yet_sent_then_asked_to_send_gets_the_confirmation(client, auth, new_case, agent):
    await new_case()
    out = await ask_to_submit(client, auth, message="Tôi chưa gửi đơn, gửi giúp tôi")
    assert out["confirmation"] is not None  # không bị câu từ chối "Trợ lý không tự ... gửi"


async def resume(client, auth, session_id, answer="approve", who="u-teacher"):
    return await client.post(RESUME, json={"session_id": session_id, "resume": answer}, headers=auth(who))


async def conversation(client, auth, who="u-teacher"):
    return (await client.get("/api/v1/assistant/conversation", headers=auth(who))).json()


async def test_resume_after_a_new_message_is_refused_and_nothing_is_sent(client, auth, new_case, agent):
    case = await new_case()
    first = await ask_to_submit(client, auth)
    other = await client.post(CHAT, json={"message": "xin chào"}, headers=auth("u-teacher"))  # tab khác, cùng thread
    assert other.status_code == 200
    r = await resume(client, auth, first["session_id"])  # bấm "Đồng ý" trên câu hỏi cũ còn hiện
    assert r.status_code == 409 and r.json()["error"]["message"] == "Không còn việc nào chờ xác nhận"
    assert await state_of(client, auth, case) == "draft"
    assert "Đồng ý" not in [m["text"] for m in (await conversation(client, auth))["messages"]]


async def test_two_simultaneous_approves_send_once_and_record_once(client, auth, new_case, agent):
    """Bấm "Đồng ý" hai lần CÙNG LÚC (hai tab): khóa của thread cho đúng một lần chạy (200), lần kia 409; cuộc trò
    chuyện chỉ có một "Đồng ý" và một câu trả lời, không có câu "Không tìm thấy đơn" trái ngược."""
    case = await new_case()
    first = await ask_to_submit(client, auth)
    a, b = await asyncio.gather(resume(client, auth, first["session_id"]), resume(client, auth, first["session_id"]))
    assert sorted([a.status_code, b.status_code]) == [200, 409]
    assert "Đơn đã được gửi" in (a if a.status_code == 200 else b).json()["response"]
    assert await state_of(client, auth, case) == "awaiting_approval"
    texts = [m["text"] for m in (await conversation(client, auth))["messages"]]
    assert texts.count("Đồng ý") == 1 and not any("Không tìm thấy đơn" in t for t in texts)


@pytest.mark.parametrize("path", [CHAT, STREAM])
async def test_a_new_message_during_a_running_approve_is_saved_after_its_answer(
    client, auth, new_case, agent, path
):
    """Đang gửi đơn sau "Đồng ý" thì tab khác gửi "xin chào": câu của tab kia được lưu SAU cặp "Đồng ý" / "Đơn đã được
    gửi", để mở lại khung chat câu trả lời không lệch câu hỏi."""
    await new_case()
    first = await ask_to_submit(client, auth)
    sid = first["session_id"]

    async def hello_once_approve_holds_the_lock():
        for _ in range(500):
            if (lock := routes._thread_locks.get(sid)) is not None and lock.locked():
                break
            await asyncio.sleep(0)
        return await client.post(path, json={"message": "xin chào"}, headers=auth("u-teacher"))

    approved, hello = await asyncio.gather(resume(client, auth, sid), hello_once_approve_holds_the_lock())
    assert approved.status_code == 200 and hello.status_code == 200
    msgs = [(m["role"], m["text"]) for m in (await conversation(client, auth))["messages"]]
    assert [r for r, _ in msgs] == ["user", "assistant", "user", "assistant", "user", "assistant"]
    assert msgs[2] == ("user", "Đồng ý") and "Đơn đã được gửi" in msgs[3][1]
    assert msgs[4] == ("user", "xin chào")


async def test_thread_locks_do_not_pile_up_after_many_threads():
    before = len(routes._thread_locks)
    for i in range(1000):
        async with routes._thread_lock(f"thread-{i}"):
            pass
    assert len(routes._thread_locks) == before
    async with routes._thread_lock("held"):
        held = routes._thread_locks.get("held")
        assert held is not None and held.locked() and routes._thread_lock("held") is held


async def test_double_resume_is_refused_and_not_recorded_twice(client, auth, new_case, agent):
    case = await new_case()
    first = await ask_to_submit(client, auth)
    assert (await resume(client, auth, first["session_id"])).status_code == 200
    again = await resume(client, auth, first["session_id"])
    assert again.status_code == 409
    assert await state_of(client, auth, case) == "awaiting_approval"
    texts = [m["text"] for m in (await conversation(client, auth))["messages"]]
    assert texts.count("Đồng ý") == 1 and sum("Đơn đã được gửi" in t for t in texts) == 1


async def test_resume_on_a_thread_that_never_asked_is_refused(client, auth, agent):
    hello = await client.post(CHAT, json={"message": "xin chào"}, headers=auth("u-teacher"))
    r = await resume(client, auth, hello.json()["session_id"])
    assert r.status_code == 409
    assert "Đồng ý" not in [m["text"] for m in (await conversation(client, auth))["messages"]]


async def test_conversation_reports_the_pending_confirmation_until_answered(client, auth, new_case, agent):
    await new_case()
    assert (await conversation(client, auth))["pending"] is None
    first = await ask_to_submit(client, auth)
    conv = await conversation(client, auth)
    pending = conv["pending"]
    assert pending is not None and pending["question"] == conv["messages"][-1]["text"]
    assert pending["action"].startswith("Gửi đơn") and pending["resume_path"] == RESUME
    assert "submit_my_leave" not in json.dumps(conv)
    await resume(client, auth, first["session_id"], "reject")
    assert (await conversation(client, auth))["pending"] is None


async def test_conversation_still_loads_when_the_checkpointer_fails(client, auth, new_case, agent, monkeypatch):
    await new_case()
    await ask_to_submit(client, auth)

    async def broken(*_a, **_k):
        raise RuntimeError("checkpointer không đọc được")

    monkeypatch.setattr(agent, "aget_state", broken)
    r = await client.get("/api/v1/assistant/conversation", headers=auth("u-teacher"))
    assert r.status_code == 200
    assert r.json()["pending"] is None and len(r.json()["messages"]) == 2


async def test_pending_confirmation_is_cleared_by_a_new_message(client, auth, new_case, agent):
    await new_case()
    await ask_to_submit(client, auth)
    await client.post(CHAT, json={"message": "xin chào"}, headers=auth("u-teacher"))
    assert (await conversation(client, auth))["pending"] is None


async def test_chat_json_interrupt_hides_the_internal_tool_and_arguments(client, auth, new_case, agent):
    case = await new_case()
    r = await client.post(CHAT, json={"message": "Gửi đơn giúp tôi"}, headers=auth("u-teacher"))
    body = r.json()
    assert "submit_my_leave" not in r.text and "'args'" not in r.text and case["id"] not in body["response"]
    assert body["confirmation"]["question"] in body["response"]
    assert body["confirmation"]["resume_path"] == RESUME


async def test_confirmation_question_describes_what_submitting_really_does(client, auth, new_case, agent):
    await new_case()
    question = (await ask_to_submit(client, auth))["confirmation"]["question"]
    assert "bắt đầu bố trí" not in question
    assert "Tổ trưởng chuyên môn sẽ chuẩn bị phân công dạy thay trong lúc chờ duyệt" in question
    assert "rút được khi chưa duyệt" in question


@pytest.mark.parametrize(
    ("who", "approvers", "coordinator"),
    [
        # giáo viên tổ Toán (tổ có tổ trưởng): tổ trưởng điều phối
        ("u-teacher", "Hiệu trưởng hoặc Thành viên Ban Giám hiệu", "Tổ trưởng chuyên môn"),
        # tổ trưởng duy nhất của tổ Văn xin nghỉ: Ban Giám hiệu điều phối dự phòng, không phải "tổ trưởng"
        ("u-head-van", "Hiệu trưởng hoặc Thành viên Ban Giám hiệu", "Hiệu trưởng hoặc Thành viên Ban Giám hiệu"),
        # phó hiệu trưởng (không thuộc tổ) xin nghỉ: hiệu trưởng duyệt, Ban Giám hiệu điều phối
        ("u-bgh-a", "Hiệu trưởng", "Hiệu trưởng hoặc Thành viên Ban Giám hiệu"),
    ],
)
async def test_confirmation_names_who_really_approves_and_coordinates(
    client, auth, new_case, agent, who, approvers, coordinator
):
    await new_case(owner=who)
    conf = (await ask_to_submit(client, auth, who=who))["confirmation"]
    assert conf["question"].startswith("Gửi đơn")
    assert f"tới {approvers}?" in conf["question"]
    assert f"{coordinator} sẽ chuẩn bị phân công dạy thay" in conf["question"]
    if coordinator != "Tổ trưởng chuyên môn":
        assert "Tổ trưởng" not in conf["question"] and "tổ trưởng" not in conf["question"]
    assert conf["action"] == f"Gửi đơn tới {approvers}"  # nút đồng ý cùng nguồn với câu hỏi


@pytest.mark.parametrize(
    "text",
    [
        "Mình đã gửi đơn, đồng thời bố trí người dạy thay.",
        "Tôi đã gửi đơn và đã báo cô Lan.",
        "Tôi đã gửi đơn và thông báo cho phụ huynh.",
        "Tôi đã gửi đơn; học sinh đã được thông báo.",
        "Tôi đã gửi đơn và đã duyệt đơn.",
        "Em đã gửi email cho cô Lan.",  # "gửi" nhưng không phải gửi đơn
    ],
)
def test_other_writes_in_the_same_sentence_as_the_submit_claim_are_dropped(text):
    verdict = verify(text, citation_ids=set(), looked_up_policy=False, performed={"submit_my_leave"})
    assert verdict.issues == ["claimed_write"] and text not in verdict.answer


@pytest.mark.parametrize(
    "text",
    [
        "Tôi đã gửi đơn của bạn.",
        "Tôi đã gửi giúp bạn đơn nghỉ phép năm, đơn đang chờ được duyệt.",
        "Tôi đã gửi đơn tới Hiệu trưởng, bạn vẫn rút được khi chưa duyệt.",
        "Tôi đã gửi đơn và báo tổ trưởng.",
        "Tôi đã gửi đơn và đã báo tổ trưởng.",
        "Mình đã gửi đơn, đồng thời thông báo cho Ban Giám hiệu.",
        "Tôi đã gửi đơn; tổ trưởng đã được thông báo.",
    ],
)
def test_the_confirmed_submit_claim_itself_is_kept(text):
    assert verify(text, citation_ids=set(), looked_up_policy=False, performed={"submit_my_leave"}).answer == text


def test_confirmed_submit_does_not_license_other_write_claims():
    text = (
        "Đơn đã được gửi. Tôi đã gửi đơn của bạn. Tôi cũng đã báo tổ trưởng. Tôi đã báo cô Lan. "
        "Trợ lý đã bố trí người dạy thay."
    )
    verdict = verify(text, citation_ids=set(), looked_up_policy=False, performed={"submit_my_leave"})
    assert "Tôi đã gửi đơn của bạn." in verdict.answer and "Tôi cũng đã báo tổ trưởng." in verdict.answer
    assert "cô Lan" not in verdict.answer and "bố trí người dạy thay" not in verdict.answer
    assert verdict.issues == ["claimed_write"]


def test_notifying_the_department_head_without_a_confirmed_submit_is_dropped():
    verdict = verify("Tôi đã báo tổ trưởng.", citation_ids=set(), looked_up_policy=False)
    assert verdict.issues == ["claimed_write"] and "tổ trưởng" not in verdict.answer
