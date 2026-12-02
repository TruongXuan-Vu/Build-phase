"""Tool registry — MỘT chỗ duy nhất liệt kê tool agent được dùng.

Trợ lý điều phối vắng mặt có tool đọc theo domain, một tool soạn nháp đơn (src/agents/tools/domain.py), và tool báo cho
người khác (gửi đơn, src/agents/tools/actions.py). Tool có tác dụng phụ LUÔN nằm trong `RISKY_TOOL_NAMES`: node act không
chạy mà hỏi xác nhận (interrupt HITL); chỉ chạy khi người dùng đồng ý qua /chat/resume. Các thao tác ghi khác (duyệt,
bố trí, hủy) vẫn đi qua nút trên thẻ do server dựng (docs/card-schema.md).
"""

from src.agents.tools.actions import ACTION_TOOLS
from src.agents.tools.domain import TOOLS, Confirmation, DomainTool, ToolResult
from src.agents.tools.datachange import DATACHANGE_TOOLS
from src.agents.tools.fairness import FAIRNESS_TOOLS
from src.agents.tools.overview import OVERVIEW_TOOLS

# FAIRNESS_TOOLS: giải trình công bằng dạy thay; OVERVIEW_TOOLS: đơn chờ duyệt và việc trong ngày theo vai trò (đều chỉ đọc)
# DATACHANGE_TOOLS: quản trị xem trước thay đổi dữ liệu trường (chỉ đọc; lưu/áp dụng qua /data-changes)
TOOL_REGISTRY: dict[str, DomainTool] = {**TOOLS, **FAIRNESS_TOOLS, **OVERVIEW_TOOLS, **ACTION_TOOLS, **DATACHANGE_TOOLS}

# Tool phải qua người dùng xác nhận trước khi chạy (interrupt): đúng các tool có tác dụng phụ.
RISKY_TOOL_NAMES: frozenset[str] = frozenset(ACTION_TOOLS)

__all__ = ["TOOL_REGISTRY", "RISKY_TOOL_NAMES", "Confirmation", "DomainTool", "ToolResult"]
