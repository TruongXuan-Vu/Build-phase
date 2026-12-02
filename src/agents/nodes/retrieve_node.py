from __future__ import annotations

from src.agents.state import AgentState

_MOCK_KB: dict[str, str] = {
    "chunk_demo_1": "AI20K Build Phase kéo dài 6 tuần. Mỗi đội build 1 AI Agent.",
    "chunk_demo_2": "LangGraph dùng StateGraph để orchestrate các node.",
    "chunk_demo_3": "Demo Day là ngày nộp bài cuối kỳ, chấm bởi BTC.",
}


async def retrieve_node(state: AgentState) -> dict:
    query = state.get("query", "")
    chunks = _retrieve_chunks(query)
    context = "\n\n".join(f"[cite:{cid}] {text}" for cid, text in chunks.items())
    return {
        "context": context,
        "citations": [f"cite:{cid}" for cid in chunks],
    }


def _retrieve_chunks(query: str) -> dict[str, str]:
    return dict(_MOCK_KB)
