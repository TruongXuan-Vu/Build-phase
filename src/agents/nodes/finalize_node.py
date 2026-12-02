"""Node `finalize` / `finalize_with_partial` — sinh câu trả lời cuối qua schema.

Vì sao tồn tại: output cuối là thứ user nhìn thấy — PHẢI qua lớp guardrail
(viền FinalAnswer + check_output_text chống leak system prompt / API key).
Node partial là escape hatch: trả lời với dữ kiện có được + cảnh báo rõ
ràng là thiếu, thay vì treo hay bịa.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

from src.agents.guardrails import guardrails
from src.agents.state import AgentState
from src.core import clock
from src.models.schemas import FinalAnswer
from src.services.llm import get_llm, get_structured_llm

logger = logging.getLogger("ai20k.finalize")

GenerateFn = Callable[..., Awaitable[FinalAnswer]]

_GENERATE_PROMPT = """<role>Bạn viết câu trả lời cuối cho user.</role>
<context>
Hôm nay: {today} ("mai" là ngày kế tiếp)
{memory_line}{viewing_line}Query: {query}
Tool trace:
{tool_trace}
{partial_note}
</context>
<instructions>
Câu đầu tiên trả lời THẲNG câu hỏi (có hay không, bao nhiêu, ai). Sau đó TỔNG HỢP dữ kiện thành câu văn hoặc danh sách
gạch đầu dòng ngắn (mỗi ca hay mỗi tiết một dòng, giữ ngày, số tiết và lớp; không gộp thành "lớp 6A (2 tiết)"): không
chép nguyên khối kết quả tool, không để hai câu mâu thuẫn nhau. Câu hỏi về MỘT ngày thì chỉ trả lời ngày đó.
Có việc người hỏi cần làm thì kết bằng một câu nói việc đó (vd bấm nút trên thẻ của ca).
Chỉ dùng dữ kiện trong tool trace. Thiếu thì nói thiếu. Không tự thêm câu về quyền hay vai trò của người hỏi nếu tool
trace không nói. Câu chào hay câu không cần dữ liệu thì chào lại ngắn và nói trợ lý giúp được gì, không nhắc quy định.
Viết tiếng Việt ngắn gọn, không nêu tên tool hay mã trạng thái kỹ thuật. Nói về quy định thì ghi mã trích dẫn dạng [MÃ]
đúng như trong tool trace, không tự đặt mã. Câu hỏi về chế độ làm việc, nghỉ của GIÁO VIÊN thì ưu tiên Thông tư 05/2025
và quy chế trường; Bộ luật Lao động là luật chung, chỉ dẫn khi tool trace có đoạn phạm vi áp dụng cho phép hoặc không có
văn bản riêng, và nói rõ đó là quy định chung. Không bao giờ nói mình đã gửi, duyệt, tạo, bố trí hay hủy gì, TRỪ khi tool
trace có kết quả của việc người dùng đã xác nhận (vd "Đơn đã được gửi"): khi đó nhắc lại đúng kết quả đó. Còn lại thao tác
thật do người dùng bấm nút trên thẻ. Điều trợ lý nhớ về người hỏi chỉ dùng để trả lời hợp ý hơn, không phải dữ kiện về đơn.
Giữ NGUYÊN VĂN, không viết lại hay rút gọn: câu cảnh báo và lưu ý trong tool trace (vượt hạn mức, trùng ngày, có kiểm
tra, "chỉ gợi ý", dạy bù, trông lớp), câu nói về phạm vi quyền (ai được làm gì, vai trò này không làm gì), tên người, số
liệu, mã ca và ngày giờ.
</instructions>
<output_format>Chỉ viết câu trả lời cho người dùng, văn bản thường: không JSON, không tiêu đề markdown, không lời dẫn
kiểu "Câu trả lời:".</output_format>"""


def _fixed_refusal(trace: list[dict]) -> FinalAnswer | None:
    """Lượt chỉ có MỘT kết quả tool là câu từ chối theo phân quyền (hỏi số tiết dạy thay của người khác) thì trả nguyên
    câu đó: không để LLM viết lại thành "không có dữ liệu" (test tay MT-05)."""
    from src.agents.tools.fairness import OTHERS_REFUSAL

    if len(trace) == 1 and str(trace[0].get("output", "")) == OTHERS_REFUSAL:
        return FinalAnswer(answer=OTHERS_REFUSAL, confidence=1.0, used_tools=[trace[0]["tool"]])
    return None


async def llm_generate(state: AgentState, partial: bool = False) -> FinalAnswer:
    """Default generate_fn — model mạnh (generate tier) vì đây là đầu ra chính."""
    from src.agents.nodes.reason_node import memory_context, viewing_context
    from src.agents.offline import WRITE_REFUSAL

    decision = state.get("last_decision") or {}
    if not state.get("tool_trace") and decision.get("final_answer") == WRITE_REFUSAL:
        return FinalAnswer(answer=WRITE_REFUSAL, confidence=1.0, used_tools=[])  # câu từ chối cố định, không để LLM viết lại
    if (fixed := _fixed_refusal(state.get("tool_trace", []))) is not None:
        return fixed
    trace ="\n".join(f"- {t['tool']}({t['args']}) -> {t['output']}" for t in state.get("tool_trace", []))
    partial_note = (
        "\nLƯU Ý: hết vòng lặp tối đa mà chưa đủ dữ kiện — trả lời phần có được và ghi rõ phần thiếu."
        if partial else ""
    )
    # Không đưa mô tả vai trò vào đây: tool đã trả lời theo vai trò; đưa vào thì LLM tự thêm câu về quyền (có khi sai)
    prompt = _GENERATE_PROMPT.format(
        today=clock.today().strftime("%d/%m/%Y"),
        viewing_line=viewing_context(state.get("viewing")),  # "ca này", "đơn này" trong câu hỏi là ca ở dòng này
        memory_line=memory_context(state.get("memory")),
        query=state.get("query", ""),
        tool_trace=trace or "(không có tool nào được gọi)",
        partial_note=partial_note,
    )
    # Văn bản thường + astream: LangGraph (stream_mode "messages") chuyển từng đoạn thành sự kiện `token` của /chat/stream.
    # Chữ phát dần chỉ là bản nháp; câu trả lời cuối vẫn qua guardrail và verifier rồi mới vào `done`.
    used = [t["tool"] for t in state.get("tool_trace", [])]
    text = ""
    async for chunk in get_llm("generate").astream(prompt):
        content = chunk.content
        if isinstance(content, list):
            content = "".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
        text += content if isinstance(content, str) else ""
    if text.strip():
        return FinalAnswer(answer=text.strip(), confidence=0.8 if used else 0.9, used_tools=used)
    logger.warning("finalize — LLM không trả chữ khi stream, thử lại bằng đầu ra có cấu trúc")
    return await get_structured_llm("generate", FinalAnswer).ainvoke(prompt)


def _make_finalize(generate_fn: GenerateFn | None, partial: bool):
    fn = generate_fn or llm_generate

    async def finalize_node(state: AgentState) -> dict:
        # Nhánh từ chối do guardrail input — không gọi LLM, trả lời canned tường minh.
        if state.get("refusal_reason"):
            refusal = FinalAnswer(
                answer=(
                    "Tôi không thể xử lý yêu cầu này: "
                    f"{state['refusal_reason']}"
                ),
                confidence=1.0,
                used_tools=[],
            )
            return {"response": refusal.answer, "stage": "refusal"}

        raw = await fn(state, partial=partial)
        final = guardrails.validate_output(raw, FinalAnswer, source="finalize")
        guardrails.check_output_text(final.answer)  # leak system prompt/key -> raise

        if partial:
            warning = (
                "\n\n[Trả lời một phần] Agent đã hết số vòng tối đa "
                f"({state.get('max_iterations', 8)}) mà chưa đủ dữ kiện — "
                "câu trả lời dựa trên dữ kiện thu thập được đến thời điểm này."
            )
            answer = final.answer + warning
        else:
            answer = final.answer

        logger.info("finalize (partial=%s) confidence=%.2f", partial, final.confidence)
        return {"response": answer, "stage": "partial" if partial else "finalize"}

    return finalize_node
