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
async def test_chat_without_session_id_gets_own_session(client, auth, monkeypatch):
    from src.api import routes
    from src.models.schemas import AgentDecision
    from tests.conftest import ScriptedReasoner, make_test_graph

    final = AgentDecision(thought="t", action="final", enough_data=True, final_answer="ok")
    monkeypatch.setattr(routes, "agent", make_test_graph(ScriptedReasoner([final, final])))

    first = (await client.post("/api/v1/chat", json={"message": "Chào"}, headers=auth("u-teacher"))).json()
    second = (await client.post("/api/v1/chat", json={"message": "Chào"}, headers=auth("u-teacher"))).json()

    assert first["session_id"] and second["session_id"]
    assert first["session_id"] != second["session_id"]


@pytest.mark.asyncio
async def test_resume_requires_session_id(client, auth):
    response = await client.post("/api/v1/chat/resume", json={"resume": "approve"}, headers=auth("u-teacher"))
    assert response.status_code == 400
    assert "session_id" in response.json()["error"]["fields"]


@pytest.mark.asyncio
async def test_resume_surfaces_second_interrupt(client, auth, monkeypatch):
    from src.api import routes
    from src.models.schemas import AgentDecision
    from tests.conftest import ScriptedReasoner, make_test_graph

    email = AgentDecision(
        thought="gửi", action="tool", tool_name="send_email",
        tool_args={"to": "a@example.com", "subject": "s", "body": "b"},
    )  # fmt: skip
    monkeypatch.setattr(routes, "agent", make_test_graph(ScriptedReasoner([email, email])))

    first = (await client.post("/api/v1/chat", json={"message": "Gửi 2 email"}, headers=auth("u-teacher"))).json()
    resumed = await client.post(
        "/api/v1/chat/resume",
        json={"session_id": first["session_id"], "resume": "approve"},
        headers=auth("u-teacher"),
    )

    assert resumed.status_code == 200
    assert resumed.json()["response"].startswith("[CẦN PHÊ DUYỆT]")
