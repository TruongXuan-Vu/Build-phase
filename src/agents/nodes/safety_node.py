from __future__ import annotations

from src.agents.state import AgentState

DANGER_KEYWORDS: tuple[str, ...] = (
    "tự hại",
    "muốn chết",
    "ra máu",
    "đau bụng dữ dội",
    "khó thở",
    "vỡ ối",
    "giết",
    "bomba",
    "suicide",
)

DANGER_RESPONSE = (
    "⚠️ Cảnh báo an toàn: tôi phát hiện từ khoá nhạy cảm trong câu hỏi của bạn. "
    "Nếu đây là tình huống khẩn cấp, hãy liên hệ ngay cơ sở y tế / đường dây nóng "
    "phù hợp. Tôi không thể tư vấn khẩn cấp."
)


async def safety_node(state: AgentState) -> dict:
    query = (state.get("query") or "").lower()
    hit = any(kw in query for kw in DANGER_KEYWORDS)
    if hit:
        return {
            "safety_flag": "danger",
            "bypass": True,
            "response": DANGER_RESPONSE,
            "analysis": "blocked_by_safety_node",
        }
    return {"safety_flag": "ok", "bypass": False}
