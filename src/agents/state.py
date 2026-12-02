from __future__ import annotations

from typing import Literal, TypedDict

Stage = Literal[
    "guardrail",
    "reason",
    "act",
    "human_review",
    "assess",
    "finalize",
    "partial",
    "refusal",
]


class AgentState(TypedDict, total=False):
    query: str
    asker: str
    viewing: dict | None
    memory: list[str]
    recent: list[str]

    iteration_count: int
    max_iterations: int
    stage: Stage

    last_decision: dict

    tool_trace: list[dict]

    pending_action: dict | None
    human_decisions: list[dict]

    response: str
    card_refs: list[str]
    citations: list[dict]
    draft_leave: dict | None
    verification: dict
    refusal_reason: str
    error: str
    metadata: dict
