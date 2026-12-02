from __future__ import annotations

import logging

from src.agents.state import AgentState

logger = logging.getLogger("ai20k.assess")


async def assess_node(state: AgentState) -> dict:
    count = state.get("iteration_count", 0) + 1
    max_iter = state.get("max_iterations", 8)
    logger.info(
        "assess — vòng %d/%d, enough_data=%s",
        count,
        max_iter,
        state.get("last_decision", {}).get("enough_data", False),
    )
    return {"iteration_count": count, "stage": "assess"}
