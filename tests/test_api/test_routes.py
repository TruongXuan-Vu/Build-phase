import pytest


@pytest.mark.asyncio
async def test_health(client):
    response = await client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"


@pytest.mark.asyncio
async def test_chat_empty_message(client, auth):
    response = await client.post("/api/v1/chat", json={"message": ""}, headers=auth("u-teacher"))
    assert response.status_code == 400  # contract: validation_failed
    assert response.json()["error"]["code"] == "validation_failed"


@pytest.mark.asyncio
async def test_agent_status(client):
    response = await client.get("/api/v1/status")
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_chat_without_session_id_continues_the_one_conversation_of_each_user(client, auth, monkeypatch):
    """Mỗi người MỘT cuộc trò chuyện liên tục (không có "phiên mới"); người khác có cuộc trò chuyện riêng."""
    from src.api import routes
    from src.models.schemas import AgentDecision
    from tests.conftest import ScriptedReasoner, make_test_graph

    final = AgentDecision(thought="t", action="final", enough_data=True, final_answer="ok")
    monkeypatch.setattr(routes, "agent", make_test_graph(ScriptedReasoner([final, final, final])))

    first = (await client.post("/api/v1/chat", json={"message": "Chào"}, headers=auth("u-teacher"))).json()
    second = (await client.post("/api/v1/chat", json={"message": "Chào"}, headers=auth("u-teacher"))).json()
    other = (await client.post("/api/v1/chat", json={"message": "Chào"}, headers=auth("u-teacher2"))).json()

    assert first["session_id"] and second["session_id"]
    assert first["session_id"] == second["session_id"]
    assert other["session_id"] != first["session_id"]


@pytest.mark.asyncio
async def test_resume_requires_session_id(client, auth):
    response = await client.post("/api/v1/chat/resume", json={"resume": "approve"}, headers=auth("u-teacher"))
    assert response.status_code == 400
    assert "session_id" in response.json()["error"]["fields"]


@pytest.mark.asyncio
async def test_resume_surfaces_second_interrupt(client, auth, monkeypatch, fake_tools):
    from src.api import routes
    from src.models.schemas import AgentDecision
    from tests.conftest import ScriptedReasoner, make_test_graph

    email = AgentDecision(
        thought="gửi", action="tool", tool_name="fake_risky",
        tool_args={"to": "a@example.com"},
    )  # fmt: skip
    monkeypatch.setattr(routes, "agent", make_test_graph(ScriptedReasoner([email, email])))

    first = (await client.post("/api/v1/chat", json={"message": "Gửi 2 email"}, headers=auth("u-teacher"))).json()
    resumed = await client.post(
        "/api/v1/chat/resume",
        json={"session_id": first["session_id"], "resume": "approve"},
        headers=auth("u-teacher"),
    )

    assert resumed.status_code == 200
    assert resumed.json()["confirmation"] is not None


@pytest.mark.asyncio
async def test_chat_500_does_not_leak_internal_exception(client, auth, monkeypatch):
    from fastapi import HTTPException

    from src.api import routes
    from src.core.approval_config import get_approval_config
    from src.core.auth import CurrentUser
    from src.db.base import get_session
    from src.models.schemas import ChatRequest
    from src.services import chat_stream

    class FailingAgent:
        async def ainvoke(self, *_args, **_kwargs):
            raise RuntimeError("secret-db-dsn://user:pass")

    monkeypatch.setattr(routes, "agent", FailingAgent())

    response = await client.post("/api/v1/chat", json={"message": "Chào"}, headers=auth("u-teacher"))
    assert response.status_code == 500
    assert "secret-db-dsn" not in response.text

    session_gen = get_session()
    session = next(session_gen)
    try:
        user = CurrentUser(
            id="u-teacher",
            tenant_id="truong-thcs",
            email="teacher@school.local",
            name="Giáo viên",
            role="teacher",
            teacher_id="u-teacher",
        )
        with pytest.raises(HTTPException) as excinfo:
            await routes.chat(
                ChatRequest(message="Chào"),
                user=user,
                session=session,
                config=get_approval_config(),
            )
    finally:
        session_gen.close()

    assert excinfo.value.status_code == 500
    assert excinfo.value.detail == chat_stream.ERROR_MESSAGE
    assert "secret-db-dsn" not in str(excinfo.value.detail)
