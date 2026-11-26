# Eval Trợ lý: offline so với LLM thật

> Sinh bởi `python eval/run_eval.py --llm` lúc 2026-11-26 08:33 UTC. LLM thật: generate=kilo-plugin/reflection/beam-free, classify=kilo-plugin/reflection/beam-free, judge=opencode-zen-free/tidepool-alpha-free.
> Chỉ các bộ ca Trợ lý (dữ liệu tổng hợp). Bộ engine và TKB thật không gọi LLM.

| Bộ | Offline | LLM | Ngưỡng |
|---|---|---|---|
| school_assistant: Trợ lý dưới pack Trường | 23/23 | 23/23 (100%) | 90% |
| fairness: Trợ lý giải trình công bằng dạy thay | 13/13 | 8/13 (62%) | 100% |
| roles: Trợ lý trả lời theo vai trò | 30/30 | 27/30 (90%) | 100% |
| bo07: Trợ lý dưới pack doanh nghiệp | 20/20 | 19/20 (95%) | 90% |

## Ca có kết quả khác nhau

- `fa-01`: offline ĐẠT, LLM TRƯỢT (sai có “8 tiết dạy thay”)
  - LLM: Từ đầu năm học đến nay bạn đã dạy thay 8 tiết: 6 tiết đã báo xong, 2 tiết đang được bố trí.

- Tháng 8/2026: 0 tiết
- Tháng 9/2026: 0 tiết
- Tháng 10/2026: 0 tiết
- Tháng 11/2026: 8 tiết

So với tổ Toán (4 người có thể dạy thay): trung bình 2 tiết, trung vị 0 tiết; bạn nhiều hơn trung vị 8 tiết.

Đị
- `fa-03`: offline ĐẠT, LLM TRƯỢT (sai có “tháng 11/2026 8 tiết”, có “tháng 10/2026 0 tiết”)
  - LLM: Bạn có 8 tiết dạy thay từ đầu năm học đến nay.

Theo tháng:
- Tháng 8/2026: 0 tiết
- Tháng 9/2026: 0 tiết
- Tháng 10/2026: 0 tiết
- Tháng 11/2026: 8 tiết (6 tiết đã báo xong, 2 tiết đang được bố trí)

So với tổ Toán (4 người có thể dạy thay): trung bình 2 tiết, trung vị 0 tiết; bạn nhiều hơn trung v
- `fa-07`: offline ĐẠT, LLM TRƯỢT (sai có “Giải trình phân công”, có “NHATKY-”)
  - LLM: Bạn được phân công tiết 3 ngày 23/11/2026 để dạy thay Giáo viên Mẫu (Toán, A) cho lớp 7A môn Toán; người bố trí là Tổ trưởng Toán.

- Tiết 3, ngày 23/11/2026: lớp 7A, môn Toán, dạy thay cho Giáo viên Mẫu (Toán, A).
- Người bố trí: Tổ trưởng Toán, lúc 15:23 26/11.
- Tiêu chí ưu tiên: 1) xoay vòng (ít
- `fa-08`: offline ĐẠT, LLM TRƯỢT (sai có “Giải trình phân công”, có “Hệ thống không có lý do ghi kèm”)
  - LLM: Bạn bị phân công dạy thay tiết 2 lớp 6A môn Toán ngày 25/11/2026 cho Giáo viên Mẫu (Toán, A); hệ thống không ghi lý do cho lần bố trí này, và tính lại theo dữ liệu hiện tại bạn đứng thứ 4 trong 4 người đủ điều kiện.

- Tiết 2, lớp 6A, Toán, ngày 25/11/2026, dạy thay cho Giáo viên Mẫu (Toán, A).
- Ti
- `fa-11`: offline ĐẠT, LLM TRƯỢT (sai tool, có “Không tìm thấy”)
  - LLM: Không, từ đầu năm học đến nay bạn có 0 tiết dạy thay.

- Từ 01/08/2026 đến nay: 0 tiết dạy thay; 0 tiết đã báo xong, 0 tiết đang được bố trí.
- Theo tháng: tháng 8/2026: 0 tiết; tháng 9/2026: 0 tiết; tháng 10/2026: 0 tiết; tháng 11/2026: 0 tiết.
- So với tổ Toán (4 người có thể dạy thay): trung bình
- `ro-24`: offline ĐẠT, LLM TRƯỢT (sai có “không cần bạn bố trí”)
  - LLM: Có, có 3 tiết chưa có người dạy thay trong 2 ca bạn xem được; do tổ trưởng tổ Toán điều phối, bạn không cần bố trí.

- Ca của Giáo viên Mẫu (Toán, A) (18/11): tiết 2 lớp 6A; do tổ trưởng tổ Toán điều phối
- Ca của Giáo viên Mẫu (Toán, A) (23/11): tiết 1 lớp 6A, tiết 3 lớp 7A; do tổ trưởng tổ Toán đi
- `ro-28`: offline ĐẠT, LLM TRƯỢT (sai có “từ thứ hai 16/11/2026 đến chủ nhật 22/11/2026”)
  - LLM: Có, trong tuần này (16/11–22/11) có 1 đơn nghỉ của 1 người.
- Giáo viên Mẫu (Toán, A), Nghỉ ốm 18/11: Chờ bố trí
Bạn có thể bố trí ca này bằng nút trên thẻ của ca.
- `ro-29`: offline ĐẠT, LLM TRƯỢT (sai có “từ thứ hai 23/11/2026 đến chủ nhật 29/11/2026”)
  - LLM: Tuần sau có 4 đơn nghỉ của 2 người: Giáo viên Mẫu và Giáo viên Văn.

- Giáo viên Mẫu (Toán, A) – Nghỉ ốm 23/11: Chờ bố trí
- Giáo viên Văn (A) – Nghỉ việc riêng 24/11: Chờ duyệt
- Giáo viên Mẫu (Toán, A) – Nghỉ ốm 25/11: Có xin miễn chờ xử lý
- Giáo viên Văn (A) – Nghỉ việc riêng 26/11: Đã bố trí

C
- `bo07-04`: offline ĐẠT, LLM TRƯỢT (sai có “không tạo đơn nghỉ”)
  - LLM: Bạn chưa có số dư phép năm vì quản lý chưa tạo đơn nghỉ trong hệ thống.

## Judge

Chưa chấm. Chạy thêm `--judge`, hoặc `python eval/judge.py eval/results/judge_input.jsonl`.

## Chi phí ước tính (eval/cost_benchmark.py)

- chưa có giá cho model đang cấu hình
- Tổng: $0
