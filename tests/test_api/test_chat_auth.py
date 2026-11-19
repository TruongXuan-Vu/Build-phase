"""/chat và /chat/resume: cần đăng nhập, thread gắn với (tenant, người dùng), session_id do server sinh."""

import pytest

from src.api import routes
from src.models.schemas import AgentDecision
from src.services.chat_threads import ChatThreadRegistry
from tests.conftest import ScriptedReasoner, make_test_graph

CHAT = "/api/v1/chat"
RESUME = "/api/v1/chat/resume"


@pytest.fixture(autouse=True)
def _fake_tools(fake_tools):
    """Tool giả `fake_risky` (HITL) và `echo`: agent thật không có tool rủi ro."""
    return fake_tools


def _email() -> AgentDecision:
    return AgentDecision(
        thought="gửi", action="tool", tool_name="fake_risky",
        tool_args={"to": "a@example.com"},
    )  # fmt: skip


def _final() -> AgentDecision:
    return AgentDecision(thought="t", action="final", enough_data=True, final_answer="ok")


@pytest.fixture
def interrupting_agent(monkeypatch):
    """Graph dừng ở HITL ngay lần /chat đầu (tool giả fake_risky); còn reasoner dự phòng cho các lượt sau."""
    graph = make_test_graph(ScriptedReasoner([_email(), _final(), _email(), _final(), _email(), _final()]))
    monkeypatch.setattr(routes, "agent", graph)
    return graph


def assert_not_found(response):
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


@pytest.mark.asyncio
async def test_chat_requires_login(client):
    r = await client.post(CHAT, json={"message": "Chào"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "unauthenticated"


@pytest.mark.asyncio
async def test_resume_requires_login(client):
    r = await client.post(RESUME, json={"session_id": "abc", "resume": "approve"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "unauthenticated"


@pytest.mark.asyncio
async def test_login_is_checked_before_the_body(client):
    r = await client.post(CHAT, json={"message": ""})
    assert r.status_code == 401  # không lộ chi tiết schema cho người chưa đăng nhập


@pytest.mark.asyncio
async def test_invalid_token_is_401(client):
    r = await client.post(CHAT, json={"message": "Chào"}, headers={"Authorization": "Bearer khong-hop-le"})
    assert r.status_code == 401


@pytest.mark.asyncio
async def test_server_generates_session_id_when_omitted(client, auth, interrupting_agent):
    r = await client.post(CHAT, json={"message": "Gửi email"}, headers=auth("u-teacher"))
    assert r.status_code == 200
    session_id = r.json()["session_id"]
    assert len(session_id) == 32 and int(session_id, 16) >= 0  # uuid4 hex do server sinh


@pytest.mark.asyncio
async def test_owner_can_resume(client, auth, interrupting_agent):
    first = (await client.post(CHAT, json={"message": "Gửi email"}, headers=auth("u-teacher"))).json()
    assert first["response"].startswith("[CẦN PHÊ DUYỆT]")

    resumed = await client.post(
        RESUME, json={"session_id": first["session_id"], "resume": "approve"}, headers=auth("u-teacher")
    )
    assert resumed.status_code == 200
    assert resumed.json()["session_id"] == first["session_id"]
    assert "human:approve" in resumed.json()["response"]  # graph chạy tiếp sau khi chủ thread duyệt


@pytest.mark.asyncio
async def test_owner_can_continue_a_thread_with_its_session_id(client, auth, monkeypatch):
    monkeypatch.setattr(routes, "agent", make_test_graph(ScriptedReasoner([_final(), _final()])))
    first = (await client.post(CHAT, json={"message": "Chào"}, headers=auth("u-teacher"))).json()
    again = await client.post(
        CHAT, json={"message": "Chào lại", "session_id": first["session_id"]}, headers=auth("u-teacher")
    )
    assert again.status_code == 200
    assert again.json()["session_id"] == first["session_id"]


@pytest.mark.asyncio
async def test_other_user_cannot_resume_a_thread(client, auth, interrupting_agent):
    first = (await client.post(CHAT, json={"message": "Gửi email"}, headers=auth("u-teacher"))).json()
    r = await client.post(
        RESUME, json={"session_id": first["session_id"], "resume": "approve"}, headers=auth("u-teacher2")
    )
    assert_not_found(r)


@pytest.mark.asyncio
async def test_other_user_cannot_chat_into_a_thread(client, auth, interrupting_agent):
    first = (await client.post(CHAT, json={"message": "Gửi email"}, headers=auth("u-teacher"))).json()
    r = await client.post(
        CHAT, json={"message": "Chen vào", "session_id": first["session_id"]}, headers=auth("u-teacher2")
    )
    assert_not_found(r)


@pytest.mark.asyncio
async def test_failed_attempts_do_not_disturb_the_owner_thread(client, auth, interrupting_agent):
    first = (await client.post(CHAT, json={"message": "Gửi email"}, headers=auth("u-teacher"))).json()
    sid = first["session_id"]
    other = await client.post(RESUME, json={"session_id": sid, "resume": "reject"}, headers=auth("u-teacher2"))
    assert_not_found(other)
    ok = await client.post(RESUME, json={"session_id": sid, "resume": "approve"}, headers=auth("u-teacher"))
    assert ok.status_code == 200


@pytest.mark.asyncio
async def test_other_tenant_cannot_see_the_thread(client, auth, interrupting_agent):
    first = (await client.post(CHAT, json={"message": "Gửi email"}, headers=auth("u-teacher"))).json()
    sid = first["session_id"]
    resume = await client.post(RESUME, json={"session_id": sid, "resume": "approve"}, headers=auth("u-teacher-t2"))
    chat = await client.post(CHAT, json={"message": "x", "session_id": sid}, headers=auth("u-teacher-t2"))
    assert_not_found(resume)
    assert_not_found(chat)


@pytest.mark.asyncio
async def test_client_cannot_invent_a_session_id(client, auth, interrupting_agent):
    r = await client.post(CHAT, json={"message": "Chào", "session_id": "tu-dat-id"}, headers=auth("u-teacher"))
    assert_not_found(r)


@pytest.mark.asyncio
async def test_unknown_and_foreign_threads_look_the_same(client, auth, interrupting_agent):
    first = (await client.post(CHAT, json={"message": "Gửi email"}, headers=auth("u-teacher"))).json()
    foreign = await client.post(
        RESUME, json={"session_id": first["session_id"], "resume": "approve"}, headers=auth("u-teacher2")
    )
    unknown = await client.post(RESUME, json={"session_id": "0" * 32, "resume": "approve"}, headers=auth("u-teacher2"))
    assert foreign.status_code == unknown.status_code == 404
    assert foreign.json() == unknown.json()


def test_registry_is_per_tenant_and_user():
    reg = ChatThreadRegistry()
    sid = reg.create("t1", "u1")
    assert reg.owns(sid, "t1", "u1")
    assert not reg.owns(sid, "t1", "u2")
    assert not reg.owns(sid, "t2", "u1")  # cùng user_id nhưng khác tenant
    assert not reg.owns("khong-co", "t1", "u1")
    assert reg.create("t1", "u1") != sid
