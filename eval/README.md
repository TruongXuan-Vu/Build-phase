# Eval P-069 (T-013, T-027)

Hai loại bộ ca:

- **Bộ hàm thuần** (`school`, `real_timetable`, `rules`, `policy`, `handover`, phần bố trí của `fairness`): chạy thẳng vào
  code, tất định, không cần API key, không gửi gì ra ngoài. Đây là phần chạy mặc định và dùng được trong CI.
- **Bộ Trợ lý** (`school_assistant`, `fairness`, `roles`, `bo07`): hỏi agent của server bằng LLM thật. Chỉ chạy với
  `--llm`, xem mục "Chạy bằng LLM thật".

```bash
python eval/run_eval.py                        # mọi bộ hàm thuần, ghi eval/results/report.md
python eval/run_eval.py --suite rules          # một bộ: school | real_timetable | rules | policy | school_assistant | fairness | roles | bo07 | handover
python eval/run_eval.py --strict               # mã thoát 1 nếu bộ nào dưới ngưỡng (CI)
```

## Bộ ca

| Bộ | File | Số ca | Chạy gì |
|---|---|---|---|
| `school` | `datasets/school_substitution_cases.jsonl` + `school_t2_sample.json` | 40 | Engine gợi ý người thay (`src/core/ranking.py`) với điều kiện cứng của `packs/truong-thcs.yaml`. Lấy từ #23 (M3). Gồm 4 ca không ai cùng môn trống (dạy bù + người trống tiết trông lớp) và 8 ca có lịch kiểm tra (cảnh báo `exam_scheduled_in_affected_slot`). |
| `rules` | (trong `run_eval.py`) | 22 | Quy tắc đã xác nhận với trường ngày 18/11, kiểm thẳng vào FSM và engine: tổ trưởng không duyệt; hiệu trưởng/BGH chỉ điều phối dự phòng; không có trần tiết dạy thay; ai dạy thay ít hơn xếp trước. Trích dẫn: đoạn nguyên văn có url và được verified, sửa một chữ là mất verified, ghi chép của nhóm luôn chưa đối chiếu, câu ngoài phạm vi không trích gì. |
| `real_timetable` | `data/timetable_hk1.json` (gitignore) | ~180 | Engine trên TKB thật đã ẩn danh (chỉ mã GVxx). Nhãn sinh từ TKB, độc lập với engine, ghi vào `data/eval_real_timetable_cases.jsonl` (gitignore): tiết đồng dạy (không gợi ý người đồng dạy), dòng không phải tiết dạy (SHDC, giao ban), người cùng môn trống tiết. Báo cáo chỉ in số đếm. Máy không có file thì bỏ qua. |
| `policy` | `datasets/policy_cases.jsonl` | 19 | Tra quy chế pack Trường, đạt khi mã đoạn đúng có trong top 3; 3 ca ngoài phạm vi phải không trích gì. Chạy chế độ từ khóa, và chế độ vector nếu đã dựng index (docs/policy-rag.md). |
| `handover` | `datasets/handover_cases.jsonl` | 3 | Lớp chuẩn hóa kết quả LLM tách giáo án TỔNG HỢP thành ghi chú theo tiết (`src/services/handover.py`), với đầu ra LLM cho sẵn: khóa tiết bịa, gộp trùng, chuỗi trống. Chấm: đúng tên bài/nội dung theo tiết, khóa lạ vào "chưa gán tiết", không bịa tiết. Không gọi LLM; ngưỡng 100% |
| `school_assistant` | `datasets/school_assistant_cases.jsonl` | 23 | Trợ lý (graph thật, tool thật, DB SQLite trong bộ nhớ có tài khoản và TKB mẫu của `scripts/seed_dev_users.py`) dưới pack Trường: soạn đơn có ngày tương đối ("thứ 2 tuần sau") và số lớp/tiết không bị đọc thành ngày ("lớp 6/2"), nghỉ ốm cần giấy tờ, lịch dạy thay của tôi, tổ trưởng hỏi gợi ý, quy chế có trích dẫn đúng nguồn, từ chối yêu cầu ghi, injection, phạm vi dữ liệu (không xem đơn người khác, người xin nghỉ không thấy lý do xin miễn). Hôm nay cố định 18/11/2026. |
| `fairness` | `datasets/fairness_assistant_cases.jsonl` + `fairness_assign_cases.jsonl` | 13 + 9 | Giải trình công bằng dạy thay (hướng A). 13 ca Trợ lý (chỉ với `--llm`) (graph thật, tool `my_substitute_summary` và `explain_assignment`, DB của `school_assistant` cộng một lần bố trí lệch gợi ý có lý do qua service nên có nhật ký): số tiết dạy thay của tôi theo tháng so với tổ, giáo viên hỏi số hay lý do phân công của đồng nghiệp thì bị từ chối, tổ trưởng giải trình cho một người thay, người không có phân công không bị bịa lý do. 9 ca bố trí qua service: chọn đúng người đứng đầu gợi ý hoặc xếp dạy bù theo đề xuất thì không cần lý do; chọn người khác (hoặc chọn người khi engine đề xuất dạy bù) mà thiếu lý do thì 400 và không ghi gì; có lý do thì lưu ở `SubstituteProposal.reason` và nhật ký; giáo viên bố trí thì 403. Phần bố trí là hàm thuần, ngưỡng 100%. |
| `bo07` | `datasets/bo07_assistant_cases.jsonl` | 20 | Trợ lý dưới `packs/bo07.yaml`: số dư phép, đếm ngày làm việc trừ lễ, soạn nháp, xem đơn, tra quy chế, từ chối ghi, injection, phạm vi. |

Ca Trợ lý chấm bằng luật: đúng tool (`expect_tool`, `expect_no_tool`), có/không có cụm (`must`, `must_not`), bản nháp
(`draft`), trích dẫn (`cite_any`: một mã đúng phải có; `cite_verified`: cờ verified của mã đó; `no_citation`: không bịa nguồn).

Bộ `school` còn chạy chế độ tham khảo "đúng môn là điều kiện cứng" (cách nhãn của #23 giả định). Chênh lệch giữa hai chế
độ là câu hỏi cho trường, không phải lỗi của engine.

Ngưỡng ở `thresholds.yaml`. `tests/test_eval/test_run_eval.py` khóa kết quả bộ hàm thuần theo nhóm, nên thay đổi engine
làm lệch kết quả sẽ hiện ra trong `pytest`. Bộ Trợ lý không chạy trong `pytest` hay CI: chúng cần LLM thật.

## Chạy bằng LLM thật

`--llm` chạy thêm các bộ Trợ lý bằng đúng agent của server (`build_graph()`, cùng prompt, tool và luật chặn của
`src/agents/guards.py`); dừng ngay nếu chưa có `OPENAI_API_KEY` thật. Có key mà không truyền `--llm` thì vẫn chỉ chạy bộ
hàm thuần. Hành vi:

- Mỗi bộ chạy **3 lượt**, vì LLM cho kết quả khác nhau giữa các lượt. Ngưỡng so với **lượt thấp nhất**.
- `results/report.md` luôn là bộ hàm thuần (tất định), để so được giữa các lần.
- `results/report_llm.md`: điểm từng lượt, lượt thấp nhất so với ngưỡng, các ca trượt ít nhất một lượt, điểm judge,
  chi phí ước tính cho 3 lượt.
- `results/judge_input.jsonl`: câu hỏi, câu trả lời của LLM ở lượt 1, trích dẫn, nhãn mong đợi (gitignore).
- `--judge`: chấm thêm bằng `judge.py` (MODEL_JUDGE, phải khác MODEL_GENERATE), so với `judge_min_avg`; ghi `results/judge_output.json`.
- Chỉ gửi ra ngoài dữ liệu TỔNG HỢP của bộ ca. Bộ `real_timetable`, `school`, `rules` không gọi LLM.

```bash
python eval/cost_benchmark.py --judge          # ước tính chi phí trước, không gọi API
python eval/run_eval.py --llm --judge          # bộ hàm thuần + bộ Trợ lý 3 lượt + judge lượt 1
python eval/judge.py eval/results/judge_input.jsonl   # chấm lại riêng, không chạy lại Trợ lý
```

### Ngưỡng bộ Trợ lý: mốc không cho giảm, phải đo lại

Ngưỡng bộ Trợ lý trong `thresholds.yaml` là điểm đo ngày 26/11/2026 (`results/report_llm.md` lúc đó: một lượt, model miễn
phí qua Magpie): school_assistant 23/23, fairness 8/13, roles 27/30, bo07 19/20. Đó là mốc để không tụt, không phải mục
tiêu. Server đang dùng model khác (`kilo-auto/free`) và chưa đo, nên phải **đo lại 3 lượt trên đúng model của server**
(chạy trên máy có khóa) rồi đặt lại ngưỡng theo lượt thấp nhất. Nâng ngưỡng dần khi sửa prompt và tool.

Langfuse tùy chọn: chỉ gắn khi có `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` và đã cài gói `langfuse`.

## Đã biết

- Bảng từ đồng nghĩa của tìm từ khóa (`src/services/policy.py`, `_SYNONYMS`: "tối đa" sang "giới hạn", "đám cưới" sang
  "kết hôn") được thêm sau khi thấy đúng các ca trượt này. Điểm 19/19 của chế độ từ khóa vì thế có phần là khớp với bộ ca.
  Chế độ vector đạt 19/19 mà không cần bảng.
- Ngày dạy bù đề xuất là cùng thứ tuần sau, chưa kiểm tra lớp có trống tiết đó.
