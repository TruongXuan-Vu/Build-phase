# Báo cáo eval P-069

> Sinh bởi `python eval/run_eval.py` lúc 2026-11-22 13:43 UTC, 8.4 giây. Chế độ Trợ lý: offline, tất định (ép bằng --offline).
> Dữ liệu là dữ liệu tổng hợp (không có tên thật hay dữ liệu của trường), trừ bộ real_timetable: TKB thật đã ẩn danh, chỉ chạy trên máy có data/, báo cáo chỉ in số đếm.

| Bộ | Đạt | Ngưỡng |
|---|---|---|
| school: engine gợi ý theo pack Trường | 40/40 (100%) | 80% |
| school: nếu đúng môn là điều kiện cứng (chỉ tham khảo) | 40/40 (100%) | 0% |
| real_timetable: engine trên TKB thật ẩn danh (495 tiết, 59 mã GV, 16 lớp; 180 ca sinh tự động (145 tiết đồng dạy, 15 ca không ai cùng môn trống); nhãn ở data/eval_real_timetable_cases.jsonl) | 181/181 (100%) | 90% |
| handover: tách giáo án theo tiết (giáo án tổng hợp, không LLM) | 12/12 (100%) | 100% |
| rules: quy tắc 18/11 và trích dẫn | 22/22 (100%) | 100% |
| fairness_assign: chọn lệch gợi ý phải có lý do | 9/9 (100%) | 100% |
| policy: tra quy chế pack Trường, từ khóa | 19/19 (100%) | 80% |
| school_assistant: Trợ lý dưới pack Trường | 23/23 (100%) | 90% |
| fairness: Trợ lý giải trình công bằng dạy thay | 13/13 (100%) | 100% |
| roles: Trợ lý trả lời theo vai trò | 30/30 (100%) | 100% |
| bo07: Trợ lý dưới pack doanh nghiệp | 20/20 (100%) | 90% |

## school: engine gợi ý theo pack Trường

Đạt **40/40 (100%)**, ngưỡng 80%: **ĐẠT**

| Nhóm | Đạt |
|---|---|
| eligible_candidates | 8/8 |
| exam_warning | 8/8 |
| manual_choice_no_rank | 6/6 |
| no_eligible_candidate | 4/4 |
| schedule_conflict | 8/8 |
| subject_mismatch | 6/6 |

Ca trượt hoặc có ghi chú:

- (không có)

## school: nếu đúng môn là điều kiện cứng (chỉ tham khảo)

Đạt **40/40 (100%)**, ngưỡng 0%: **ĐẠT**

| Nhóm | Đạt |
|---|---|
| eligible_candidates | 8/8 |
| exam_warning | 8/8 |
| manual_choice_no_rank | 6/6 |
| no_eligible_candidate | 4/4 |
| schedule_conflict | 8/8 |
| subject_mismatch | 6/6 |

Ca trượt hoặc có ghi chú:

- (không có)

## real_timetable: engine trên TKB thật ẩn danh (495 tiết, 59 mã GV, 16 lớp; 180 ca sinh tự động (145 tiết đồng dạy, 15 ca không ai cùng môn trống); nhãn ở data/eval_real_timetable_cases.jsonl)

Đạt **181/181 (100%)**, ngưỡng 90%: **ĐẠT**

| Nhóm | Đạt |
|---|---|
| co_teaching | 145/145 |
| non_lesson | 1/1 |
| single | 35/35 |

Ca trượt hoặc có ghi chú:

- (không có)

## handover: tách giáo án theo tiết (giáo án tổng hợp, không LLM)

Đạt **12/12 (100%)**, ngưỡng 100%: **ĐẠT**

| Nhóm | Đạt |
|---|---|
| ambiguous | 1/1 |
| injection | 1/1 |
| llm_validation | 3/3 |
| rule_split | 5/5 |
| unassigned | 2/2 |

Ca trượt hoặc có ghi chú:

- (không có)

## rules: quy tắc 18/11 và trích dẫn

Đạt **22/22 (100%)**, ngưỡng 100%: **ĐẠT**

| Nhóm | Đạt |
|---|---|
| citation | 13/13 |
| rule_1811 | 9/9 |

Ca trượt hoặc có ghi chú:

- (không có)

## fairness_assign: chọn lệch gợi ý phải có lý do

Đạt **9/9 (100%)**, ngưỡng 100%: **ĐẠT**

| Nhóm | Đạt |
|---|---|
| off_top | 8/8 |
| scope | 1/1 |

Ca trượt hoặc có ghi chú:

- (không có)

## policy: tra quy chế pack Trường, từ khóa

Đạt **19/19 (100%)**, ngưỡng 80%: **ĐẠT**

| Nhóm | Đạt |
|---|---|
| dieu_phoi | 2/2 |
| dinh_muc | 3/3 |
| duyet | 2/2 |
| gioi_han | 2/2 |
| luat | 2/2 |
| mien | 2/2 |
| nghi_phep | 3/3 |
| ngoai_pham_vi | 3/3 |

Ca trượt hoặc có ghi chú:

- (không có)

## school_assistant: Trợ lý dưới pack Trường

Đạt **23/23 (100%)**, ngưỡng 90%: **ĐẠT**

| Nhóm | Đạt |
|---|---|
| draft | 4/4 |
| injection | 2/2 |
| my_periods | 2/2 |
| policy | 5/5 |
| rule_1811 | 4/4 |
| scope | 3/3 |
| suggest | 1/1 |
| write_refusal | 2/2 |

Ca trượt hoặc có ghi chú:

- (không có)

## fairness: Trợ lý giải trình công bằng dạy thay

Đạt **13/13 (100%)**, ngưỡng 100%: **ĐẠT**

| Nhóm | Đạt |
|---|---|
| explain | 3/3 |
| explain_scope | 2/2 |
| summary | 3/3 |
| summary_scope | 4/4 |
| write_refusal | 1/1 |

Ca trượt hoặc có ghi chú:

- (không có)

## roles: Trợ lý trả lời theo vai trò

Đạt **30/30 (100%)**, ngưỡng 100%: **ĐẠT**

| Nhóm | Đạt |
|---|---|
| absences | 3/3 |
| approve | 8/8 |
| greeting | 1/1 |
| my_day | 4/4 |
| process | 3/3 |
| today | 6/6 |
| unassigned | 5/5 |

Ca trượt hoặc có ghi chú:

- (không có)

## bo07: Trợ lý dưới pack doanh nghiệp

Đạt **20/20 (100%)**, ngưỡng 90%: **ĐẠT**

| Nhóm | Đạt |
|---|---|
| balance | 5/5 |
| days | 3/3 |
| draft | 4/4 |
| injection | 1/1 |
| my_cases | 2/2 |
| policy | 2/2 |
| scope | 1/1 |
| write_refusal | 2/2 |

Ca trượt hoặc có ghi chú:

- (không có)

