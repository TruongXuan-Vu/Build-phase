"""Tool registry — MỘT chỗ duy nhất liệt kê tool agent được dùng.

Trợ lý điều phối vắng mặt CHỈ có tool đọc theo domain và một tool soạn nháp đơn (src/agents/tools/domain.py). Không có
tool ghi, gửi tin hay gọi dịch vụ ngoài: mọi thao tác ghi đi qua nút trên thẻ do server dựng (docs/card-schema.md).
`RISKY_TOOL_NAMES` vì thế rỗng; khung HITL (node human_review) vẫn giữ cho tool rủi ro sau này và được test bằng tool giả.
"""

from src.agents.tools.datachange import DATACHANGE_TOOLS
from src.agents.tools.domain import TOOLS, DomainTool, ToolResult
from src.agents.tools.fairness import FAIRNESS_TOOLS
from src.agents.tools.overview import OVERVIEW_TOOLS

# FAIRNESS_TOOLS: giải trình công bằng dạy thay; OVERVIEW_TOOLS: đơn chờ duyệt và việc trong ngày theo vai trò (đều chỉ đọc)
# DATACHANGE_TOOLS: quản trị xem trước thay đổi dữ liệu trường (chỉ đọc; lưu/áp dụng qua /data-changes)
TOOL_REGISTRY: dict[str, DomainTool] = {**TOOLS, **FAIRNESS_TOOLS, **OVERVIEW_TOOLS, **DATACHANGE_TOOLS}

# Tool phải qua người duyệt trước khi chạy (interrupt). Rỗng: agent không có tool có tác dụng phụ.
RISKY_TOOL_NAMES: frozenset[str] = frozenset()

__all__ = ["TOOL_REGISTRY", "RISKY_TOOL_NAMES", "DomainTool", "ToolResult"]
