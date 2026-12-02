import asyncio
import logging

from langchain_core.runnables import RunnableConfig

from src.agents.state import AgentState
from src.agents.tools import RISKY_TOOL_NAMES, TOOL_REGISTRY, ToolResult
from src.agents.tools.context import ReadOnlyToolError, tool_context

logger = logging.getLogger("ai20k.act")


def run_tool(state: AgentState, config: RunnableConfig | None, tool_name: str, tool_args: dict) -> dict:
    trace = list(state.get("tool_trace", []))
    refs = list(state.get("card_refs", []))
    cites = list(state.get("citations", []))
    draft = state.get("draft_leave")
    tool = TOOL_REGISTRY[tool_name]
    try:
        result: ToolResult = tool.run(tool_context(config), tool_args)
        output = result.text
    except ReadOnlyToolError as exc:
        logger.error("FAILED act — tool %s định ghi DB: %s", tool_name, exc)
        result, output = None, f"TOOL_ERROR: {exc}"
    except Exception as exc:
        logger.error("FAILED act — tool %s lỗi: %s", tool_name, exc)
        result, output = None, f"TOOL_ERROR: {exc}"
    trace.append({"tool": tool_name, "args": tool_args, "output": str(output), "ok": bool(result and result.ok)})
    if result is not None:
        refs.extend(r for r in result.card_refs if r not in refs)
        known = {c["id"] for c in cites}
        cites.extend(c for c in result.citations if c["id"] not in known)
        if result.draft is not None:
            draft = result.draft
    return {"tool_trace": trace, "card_refs": refs, "citations": cites, "draft_leave": draft}


async def act_node(state: AgentState, config: RunnableConfig | None = None) -> dict:
    decision = state.get("last_decision", {})
    tool_name = decision.get("tool_name", "")
    tool_args: dict = decision.get("tool_args", {}) or {}

    if tool_name in RISKY_TOOL_NAMES:
        prep = await asyncio.to_thread(TOOL_REGISTRY[tool_name].ask, tool_context(config), tool_args)
        if isinstance(prep, ToolResult):
            trace = [*state.get("tool_trace", []), {"tool": tool_name, "args": tool_args, "output": prep.text, "ok": prep.ok}]
            return {"tool_trace": trace, "pending_action": None, "stage": "act"}
        logger.warning("act — tool rủi ro %s hoãn sang human_review", tool_name)
        pending = {"tool": tool_name, "args": prep.args, "question": prep.question, "action": prep.action}
        return {"pending_action": pending, "stage": "human_review"}

    if tool_name not in TOOL_REGISTRY:
        logger.error("FAILED act — tool ngoài registry: %r", tool_name)
        raise ValueError(f"Tool ngoài registry: {tool_name!r}")

    update = await asyncio.to_thread(run_tool, state, config, tool_name, tool_args)
    logger.info("act — %s -> %s", tool_name, update["tool_trace"][-1]["output"][:80])
    return {**update, "pending_action": None, "stage": "act"}
