from src.agents.tools.actions import ACTION_TOOLS
from src.agents.tools.datachange import DATACHANGE_TOOLS
from src.agents.tools.domain import TOOLS, Confirmation, DomainTool, ToolResult
from src.agents.tools.fairness import FAIRNESS_TOOLS
from src.agents.tools.overview import OVERVIEW_TOOLS
from src.agents.tools.school_data import SCHOOL_DATA_TOOLS

TOOL_REGISTRY: dict[str, DomainTool] = {
    **TOOLS,
    **SCHOOL_DATA_TOOLS,
    **FAIRNESS_TOOLS,
    **OVERVIEW_TOOLS,
    **ACTION_TOOLS,
    **DATACHANGE_TOOLS,
}

RISKY_TOOL_NAMES: frozenset[str] = frozenset(ACTION_TOOLS)

__all__ = ["TOOL_REGISTRY", "RISKY_TOOL_NAMES", "Confirmation", "DomainTool", "ToolResult"]
