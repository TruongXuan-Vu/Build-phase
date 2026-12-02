"""Pydantic schemas — schema-first anti-hallucination (good practice #4, team 012).

Vì sao tồn tại: output LLM không validate = không biết lúc nào agent bịa.
Mọi output quan trọng (quyết định reasoning, câu trả lời cuối) PHẢI đi qua
một Pydantic schema ở đây; sai schema → exception tường minh, không có
silent fallback.
"""

from typing import Literal

from pydantic import BaseModel, Field, model_validator


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=5000, description="Tin nhắn từ user")
    session_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=64,
        description=(
            "Bỏ trống → server mở thread mới và trả session_id trong response. Có → phải là thread của chính người gọi "
            "(đã do server cấp), nếu không 404"
        ),
    )
    viewing_thread_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=128,
        description=(
            'Luồng người dùng đang mở khi nhắn (vd "case:<id>"), để Trợ lý hiểu "ca này", "đơn này". Server chỉ dùng '
            "khi người gọi xem được luồng đó; sai hoặc ngoài quyền thì bỏ qua (không báo lỗi, không lộ)"
        ),
    )


class PendingConfirmation(BaseModel):
    """Việc trợ lý đang chờ người dùng xác nhận (Đồng ý / Không). Không chứa tên công cụ hay tham số nội bộ."""

    question: str = Field(..., description="Câu hỏi xác nhận, viết cho người dùng")
    action: str = Field(..., description='Nhãn hành động cho nút, vd "Gửi đơn tới Hiệu trưởng hoặc Thành viên Ban Giám hiệu"')
    resume_path: str = Field(..., description="POST tới đây với session_id và resume='approve' | 'reject'")


class ChatResponse(BaseModel):
    response: str = Field(..., description="Phản hồi từ agent (khi chờ xác nhận: chính câu hỏi xác nhận)")
    analysis: str = Field(default="", description="Các bước trợ lý đã làm, viết cho người đọc")
    session_id: str = Field(default="", description="Thread ID để gửi lại khi resume / chat tiếp")
    confirmation: PendingConfirmation | None = Field(
        default=None, description="Có khi trợ lý dừng chờ xác nhận; trả lời bằng POST resume_path"
    )


class AgentDecision(BaseModel):
    """Output của node `reason` — LLM PHẢI trả đúng schema này.

    model_validator enforce nhất quán nội tại (action=tool thì phải có
    tool_name) — bắt lỗi schema ở chỗ sinh ra, không đợi chạy sai ở runtime.
    """

    # Chỉ để log: model gọi qua function_calling (proxy, model local) đôi khi bỏ trường này; thiếu thì không làm hỏng lượt.
    thought: str = Field(default="", description="Suy luận ngắn của agent ở vòng này")
    action: Literal["tool", "final"]
    tool_name: str | None = Field(default=None, description="Bắt buộc nếu action='tool'")
    tool_args: dict = Field(default_factory=dict, description="Tham số cho tool")
    enough_data: bool = Field(
        default=False,
        description="Self-assessment: đã đủ dữ kiện để trả lời chưa?",
    )
    final_answer: str | None = Field(default=None, description="Bắt buộc nếu action='final'")

    @model_validator(mode="after")
    def _check_consistency(self) -> "AgentDecision":
        if self.action == "tool" and not self.tool_name:
            raise ValueError("action='tool' đòi hỏi tool_name không rỗng")
        if self.action == "final":
            if self.tool_name:
                raise ValueError("action='final' không được kèm tool_name")
            if not self.final_answer or not self.final_answer.strip():
                raise ValueError("action='final' đòi hỏi final_answer không rỗng")
        return self


class FinalAnswer(BaseModel):
    """Output của node `finalize` / `finalize_with_partial`."""

    answer: str = Field(..., min_length=1)
    confidence: float = Field(..., ge=0.0, le=1.0)
    used_tools: list[str] = Field(default_factory=list)


class AgentAnswer(BaseModel):
    """Output có cấu trúc của agent (pattern retrieve→synthesize→validate — src/agents/nodes/).

    - `verdict` là Literal → LLM không thể bịa giá trị ngoài tập cho phép.
    - `confidence` bị kẹp trong [0, 1] → không có confidence 1.5 hay -0.3.
    - `citation_ids` ràng buộc: nếu verdict khác "uncertain" thì PHẢI có citation
      (check ở nodes/validate_node.py).
    """

    verdict: Literal["supported", "partially_supported", "unsupported", "uncertain"] = Field(
        description="Mức độ chắc chắn của câu trả lời so với ngữ cảnh"
    )
    confidence: float = Field(ge=0.0, le=1.0, description="Độ tin cậy, kẹp trong [0, 1]")
    answer: str = Field(min_length=1, max_length=2000, description="Câu trả lời cho user")
    citation_ids: list[str] = Field(default_factory=list, description="ID các chunk đã dùng, dạng ['chunk_1', ...]")

    # Quy tắc conservative: khoanh vùng "uncertain" thay vì bịa "supported" (inspire team 012).
    def is_safe(self) -> bool:
        if self.verdict != "uncertain" and not self.citation_ids:
            return False
        if self.verdict == "supported" and self.confidence < 0.6:
            return False
        return True
