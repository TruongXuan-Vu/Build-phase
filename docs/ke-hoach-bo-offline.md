# Kế hoạch: bỏ bộ hiểu tiếng Việt offline của Trợ lý

Trạng thái: đã làm (02/12/2026), năm commit theo năm bước dưới đây. Thuộc đợt 2, tái cấu trúc tầng agent.

## Mục tiêu

Bớt chi phí bảo trì của tầng agent: mỗi tool không còn phải viết hai lần (cho LLM và cho luật từ khóa), và eval Trợ lý
đo đúng thứ người dùng gặp trên server.

Giữ nguyên:
- `src/agents/guards.py`: luật từ khóa chạy trước LLM ở production (chặn ghi, phủ định gửi đơn, số liệu đồng nghiệp).
- `src/agents/verifier.py` và các hàm thuần khác.

Bỏ:
- Phần chọn tool và viết câu trả lời bằng luật trong `src/agents/offline.py` (`decide`, `draft_args`, `parse_dates`,
  `offline_reason`, `offline_generate`, khoảng 20 danh sách từ khóa).
- `rule_extract` trong `src/services/handover.py` (tách ghi chú bàn giao từ giáo án bằng luật, khoảng 130 dòng).

## Số liệu làm căn cứ

| Đo gì | Kết quả |
|---|---|
| Số commit sửa `offline.py` | 17, trong đó 7 commit sửa lỗi; nhiều nhất cùng `cards.py` |
| Test vỡ khi `decide` ném lỗi | 52 / 1499, trong 10 file |
| Eval Trợ lý, offline so với LLM thật (26/11) | fairness 13/13 so với 8/13; roles 30/30 so với 27/30; bo07 20/20 so với 19/20 |

## Các bước

Mỗi bước kết thúc bằng một kiểm tra; bước sau chỉ bắt đầu khi bước trước qua.

1. **Tách test khỏi bộ luật.** Test kiểm chính bộ luật (ví dụ `test_offline_router_picks_the_right_tool`) bị xóa cùng
   bộ luật. Test kiểm tool, quyền, xác nhận qua chat dùng `reasoner` kịch bản có sẵn trong `tests/conftest.py`
   (`build_graph(reason_fn=...)`). Kiểm tra: cho `decide` ném lỗi, cả bộ test vẫn xanh.
2. **Xóa bộ luật trong `offline.py`.** Không có khóa API thì Trợ lý trả một câu cố định "Trợ lý chưa được cấu hình"
   và `/health` báo `agent_mode: disabled`. Phần còn lại của ứng dụng (đơn, duyệt, phân công) không đổi. Kiểm tra:
   không còn file nào import `src.agents.offline`; cả bộ test xanh.
3. **Xóa `rule_extract`.** LLM lỗi hoặc không có thì trả bản nháp trống kèm lời nhắc nhập tay (nguồn `manual` đã có).
   Kiểm tra: test bàn giao xanh; tải giáo án khi LLM lỗi trả lời nhắc, không trả 500.
4. **Tách eval.**
   - Bộ hàm thuần (engine, quy tắc và trích dẫn, quy chế, verifier) vẫn chạy offline, tất định, trong CI.
   - Bộ Trợ lý (school_assistant, fairness, roles, bo07) chỉ chạy với LLM thật (`--llm`), không chạy trong CI.
   - Mỗi lần đo chạy 3 lượt và ghi cả điểm thấp nhất, vì LLM cho kết quả khác nhau giữa các lượt.
   Kiểm tra: `python eval/run_eval.py` không cần khóa vẫn chạy và đạt; `--llm` ghi `results/report_llm.md`.
5. **Cập nhật tài liệu.** Đổi mục "Mock-first LLM" trong ADR của CLAUDE.md; sửa README, `eval/README.md`; thêm dòng
   vào bảng "Quy tắc và cái gì chặn".

## Người dùng đã quyết

Đã chọn đề xuất ở cả ba câu. Câu hỏi gốc giữ lại bên dưới.


1. **Không có khóa API thì làm gì?** Đề xuất: tắt Trợ lý, báo rõ. Phương án khác: giữ một `reasoner` kịch bản cho máy
   dev, nhưng nó chỉ trả lời vài câu mẫu.
2. **Ngưỡng eval LLM.** Hiện fairness 62% và roles 90% dưới ngưỡng 100%. Đề xuất: lấy điểm hiện tại làm mốc, không
   cho giảm; nâng ngưỡng dần khi sửa prompt và tool. Sửa cho đạt 100% là việc riêng, sau kế hoạch này.
3. **Model chạy eval.** Lần đo 26/11 dùng model miễn phí qua Magpie; server đang dùng `kilo-auto/free`, chưa đo.
   Eval nên chạy đúng model của server.

Đã làm theo:
1. Không có khóa: Trợ lý trả `DISABLED_TEXT` (`src/agents/graph.py`), `/health` báo `agent_mode: "disabled"`.
2. Ngưỡng LLM trong `eval/thresholds.yaml` là điểm 26/11 (23/23, 8/13, 27/30, 19/20), so với lượt thấp nhất của 3 lượt.
3. Chưa đo trên model của server: khóa chỉ có trên máy chủ. Phải đo lại 3 lượt ở đó rồi đặt lại ngưỡng (`eval/README.md`).

## Rủi ro

- Người chạy máy local không có khóa sẽ không thử được Trợ lý.
- Magpie hỏng thì Trợ lý ngừng; trước đây vẫn trả lời được vài ý chính bằng luật.
- Bước 1 có thể lộ test đang kiểm tool qua đường luật mà không kiểm được qua `reasoner` kịch bản; khi đó viết lại test
  gọi thẳng tool.
