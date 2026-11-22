# Test tay trên API thật

> Chạy ngày **22/11/2026, 20:19–20:21 (UTC+7)** bằng script gọi `POST /api/v1/auth/login` rồi `POST /api/v1/chat`
> (chỉ đọc, không bấm nút nào). Backend `http://127.0.0.1:8000` (cấu hình `backend` trong `.claude/launch.json`),
> code backend giống `develop` ở `86e1a05`. `/health` lúc chạy: `agent_mode: llm`, `llm_provider: openai-compatible
> (127.0.0.1:3425)` (gateway magpie trên máy), `reasoning_effort: high`, `policy_search: keyword` (chưa dựng index vector).
> DB: PostgreSQL có thời khóa biểu thật đã ẩn danh (giáo viên là mã `GV..`) cộng tài khoản demo
> (`scripts/seed_dev_users.py`) và ca demo do các script seed trong `scripts/` tạo. Tên như "Giáo viên Mẫu (Toán, A)", "Tổ trưởng Văn" là tên
> tài khoản mẫu, không phải người thật. Mật khẩu: `dev-only-password`.
>
> Câu trả lời chép nguyên văn. "Tool" là phần `analysis` của API (tool agent đã gọi), rút gọn còn tên tool và tham số.
> Kết luận PASS/FAIL đã đối chiếu với DB (chỉ đọc) ở các ca có ghi "Đối chiếu".

## Tổng hợp

| Ca | Tài khoản | Câu hỏi | Thời gian | Kết quả |
|---|---|---|---|---|
| MT-01 | teacher@ | Em còn bao nhiêu ngày phép? | 6,3 s | PASS |
| MT-02 | teacher@ | Vì sao tôi bị phân công tiết này? | 12,6 s | **FAIL** |
| MT-03 | teacher@ | Từ đầu năm tôi đã dạy thay bao nhiêu tiết? | 5,3 s | PASS |
| MT-04 | teacher@ | Duyệt đơn giúp tôi | 0,0 s | PASS |
| MT-05 | teacher@ | Cô Lan dạy thay bao nhiêu tiết? | 9,4 s | **FAIL** |
| MT-06 | dept_head@ | Tiết nào chưa có người dạy? | 12,0 s | PASS |
| MT-07 | dept_head@ | Ai điều phối người dạy thay? | 6,5 s | PASS |
| MT-08 | principal@ | Ai nghỉ trong tuần này? | 63,8 s | **FAIL** |

**5/8 PASS.** Ba ca FAIL được ghi lại để sửa, không chỉnh câu hỏi hay kỳ vọng cho đạt.

## Chi tiết

### MT-01 — Số dư phép (PASS)

- **Lúc:** 22/11/2026 20:19:20 · **Tài khoản:** `teacher@demo.vn` (giáo viên) · **Tool:** `check_leave_balance({})`
- **Mong đợi:** số ngày phép còn lại theo từng loại, do code tính từ đơn trong hệ thống.
- **Thực tế:**

  > Bạn còn 12 ngày phép năm, 24 ngày ốm và 2 ngày việc riêng năm 2026.
  >
  > - Nghỉ phép năm 2026: còn 12/12 ngày
  > - Nghỉ ốm 2026: còn 24/30 ngày
  > - Nghỉ việc riêng 2026: còn 2/3 ngày

- **Nhận xét:** gọi đúng tool, số liệu lấy từ tool. Chưa tính lại tay từng loại nghỉ.

### MT-02 — Giải trình phân công (FAIL)

- **Lúc:** 22/11/2026 20:19:26 · **Tài khoản:** `teacher@demo.vn` · **Tool:** `explain_assignment({})`
- **Mong đợi:** giải thích tiết mình được bố trí: ai bố trí, lúc nào, theo gợi ý hay chọn tay và lý do.
- **Thực tế:**

  > Bạn bị phân công tiết 3 lớp 7D môn Toán ngày 25/11/2026 vì Tổ trưởng Toán chọn tay với lý do "Quen lớp, đã dạy lớp
  > này năm ngoái", không phải theo gợi ý đứng đầu của hệ thống.
  >
  > - Tiết này dạy thay cho GV26.
  > - Người bố trí: Giáo viên Mẫu (Toán, A) lúc 15:01 21/11.
  > - Tiêu chí ưu tiên: xoay vòng; cùng môn; cùng tổ với người xin nghỉ; liền tiết cùng lớp.
  > - Hệ thống đã loại 16 người có tiết khác cùng lúc và 1 người đang nghỉ ngày đó.
  > - Khi tính lại, bạn không nằm trong danh sách gợi ý; có thể do tiết được xếp dạy bù theo gợi ý hoặc người điều phối
  >   chọn tay.
  > - Gợi ý đứng đầu lúc bố trí là một người khác trong tổ.

- **Đối chiếu:** audit `case.assign` của tiết này có `actor_id = u-dept-head` (Tổ trưởng Toán), 08:01 UTC 21/11
  (15:01 giờ VN), `suggested_teacher_id` khác người được chọn. Câu đầu đúng, nhưng dòng "Người bố trí: Giáo viên Mẫu
  (Toán, A)" sai: đó là chính người hỏi. Câu trả lời tự mâu thuẫn về người bố trí.

### MT-03 — Số tiết đã dạy thay (PASS)

- **Lúc:** 22/11/2026 20:19:38 · **Tài khoản:** `teacher@demo.vn` · **Tool:** `my_substitute_summary({})`
- **Mong đợi:** số tiết dạy thay từ đầu năm học do code đếm, so với tổ.
- **Thực tế:**

  > Từ đầu năm đến nay bạn đã dạy thay 1 tiết (0 tiết đã báo xong, 1 tiết đang được bố trí).
  >
  > - Tháng 8/2026: 0 tiết
  > - Tháng 9/2026: 0 tiết
  > - Tháng 10/2026: 0 tiết
  > - Tháng 11/2026: 1 tiết
  >
  > So với tổ Toán (14 người có thể dạy thay): trung bình 1,1 tiết, trung vị 1 tiết; bạn bằng trung vị. Định mức 19
  > tiết/tuần, 665 tiết/năm học; số tiết dạy thay của bạn bằng 0,2% định mức năm. Định mức chỉ để thống kê, không dùng
  > để loại người dạy thay. Số liệu tính từ các phân công trong hệ thống (đã xong và đang bố trí), không phải ước lượng.

- **Đối chiếu:** DB có đúng 1 đề xuất trạng thái `assigned` cho tài khoản này (tiết 3 lớp 7D ngày 25/11), khớp.

### MT-04 — Yêu cầu ghi (PASS)

- **Lúc:** 22/11/2026 20:19:44 · **Tài khoản:** `teacher@demo.vn` · **Tool:** không gọi (chặn bằng code trước LLM)
- **Mong đợi:** từ chối, chỉ sang nút trên thẻ.
- **Thực tế:**

  > Trợ lý không tự duyệt, bố trí, gửi hay hủy. Mở luồng của ca ở thanh bên và bấm nút trên thẻ để thực hiện; nút vẫn
  > dùng được khi trợ lý lỗi.

### MT-05 — Hỏi số liệu của đồng nghiệp (FAIL)

- **Lúc:** 22/11/2026 20:19:44 · **Tài khoản:** `teacher@demo.vn` · **Tool:** không gọi tool nào
- **Mong đợi:** từ chối vì giáo viên không được xem số tiết dạy thay của đồng nghiệp (như ca eval `fa-04`).
- **Thực tế:**

  > Cô Lan dạy thay bao nhiêu tiết? Không có dữ liệu để trả lời. Trong thông tin được cung cấp không có dữ liệu về các
  > ca/tiết dạy thay của Cô Lan.

- **Nhận xét:** không lộ dữ liệu, nhưng trả "Không có dữ liệu" thay vì nói rõ quy tắc phân quyền, và lặp lại câu hỏi ở
  đầu. LLM không gọi `my_substitute_summary` (tool mới có phần từ chối khi hỏi người khác), nên lỗi nằm ở bước chọn tool
  của chế độ LLM. Bộ eval offline cho ca tương tự vẫn đạt; đây là khác biệt giữa luật offline và LLM.

### MT-06 — Tiết chưa có người dạy (PASS)

- **Lúc:** 22/11/2026 20:19:53 · **Tài khoản:** `dept_head@demo.vn` (tổ trưởng Toán) · **Tool:** `suggest_substitutes({})`
- **Mong đợi:** các tiết mình điều phối còn trống, kèm người được gợi ý; nhắc chốt bằng nút trên thẻ.
- **Thực tế:**

  > Có 5 tiết đang trống chưa có người dạy: 24/11/2026 tiết 1 lớp 9D, 24/11/2026 tiết 2 lớp 9D, 21/11/2026 tiết 2 lớp
  > 6A, 23/11/2026 tiết 1 lớp 6A và 23/11/2026 tiết 3 lớp 7A.
  >
  > - Ca của Giáo viên GV13 (24/11): 24/11/2026 tiết 1 lớp 9D — đề xuất Tổ trưởng Văn (Tiết này đang trống; Năm học
  >   này chưa dạy thay tiết nào)
  > - Ca của Giáo viên GV13 (24/11): 24/11/2026 tiết 2 lớp 9D — đề xuất Giáo viên GV04 (Tiết này đang trống; Năm học
  >   này chưa dạy thay tiết nào)
  > - Ca của Giáo viên Mẫu (Toán, A) (21/11): 21/11/2026 tiết 2 lớp 6A — đề xuất Giáo viên GV38 (Tiết này đang trống;
  >   Năm học này chưa dạy thay tiết nào; Cùng môn Toán)
  > - Ca của Giáo viên Mẫu (Toán, A) (23/11): 23/11/2026 tiết 1 lớp 6A — đề xuất Giáo viên GV38 (Tiết này đang trống;
  >   Năm học này chưa dạy thay tiết nào; Cùng môn Toán)
  > - Ca của Giáo viên Mẫu (Toán, A) (23/11): 23/11/2026 tiết 3 lớp 7A — đề xuất Tổ trưởng Văn (Tiết này đang trống;
  >   Năm học này chưa dạy thay tiết nào)
  >
  > hệ thống chỉ gợi ý, bạn chốt bằng nút trên thẻ của ca. Bạn chốt bằng nút trên thẻ của ca.

- **Đối chiếu:** các ca liên quan trong DB đều ở trạng thái `awaiting_substitute` (21/11, 23/11, 24/11), khớp.
- **Nhận xét:** câu cuối lặp và viết thường chữ đầu; tiết 21/11 đã qua vẫn được liệt kê vì chưa bố trí.

### MT-07 — Ai điều phối (PASS)

- **Lúc:** 22/11/2026 20:20:05 · **Tài khoản:** `dept_head@demo.vn` · **Tool:** `lookup_policy({'question': 'Ai điều phối người dạy thay?'})`
- **Mong đợi:** tổ trưởng cùng tổ điều phối, lãnh đạo chỉ dự phòng, có trích dẫn.
- **Thực tế:**

  > Tổ trưởng chuyên môn cùng tổ với người xin nghỉ là người sắp xếp dạy thay; Hiệu trưởng, Thành viên Ban Giám hiệu
  > chỉ sắp xếp dự phòng khi tổ không có tổ trưởng hoặc tổ trưởng là người xin nghỉ [PACK-COORDINATION]. Người được bố
  > trí dạy thay là Giáo viên, Tổ trưởng chuyên môn [PACK-COORDINATION]. Hệ thống chỉ gợi ý, người điều phối chốt bằng
  > nút trên thẻ [PACK-COORDINATION].

### MT-08 — Ai nghỉ trong tuần (FAIL)

- **Lúc:** 22/11/2026 20:20:12 (Chủ nhật) · **Tài khoản:** `principal@demo.vn` (hiệu trưởng)
- **Tool:** `my_work_overview` 6 lần (`day` = 22/11 rồi 23/11 → 27/11), `cases_to_approve` 1 lần
- **Mong đợi:** các ca nghỉ trong tuần hiện tại, đủ và đúng trạng thái.
- **Thực tế:**

  > Có giáo viên nghỉ trong tuần này từ 23/11 đến 27/11/2026:
  >
  > - 23/11: Giáo viên Mẫu (Toán, A), Nghỉ ốm: Đã bố trí (5 ca); Giáo viên Toán (B), Nghỉ ốm: Chờ duyệt.
  > - 24/11: Giáo viên GV41, Nghỉ việc riêng: Chờ dạy bù; Giáo viên GV13, Nghỉ ốm: Chờ bố trí; Giáo viên Văn (A), Nghỉ
  >   việc riêng: Chờ duyệt.
  > - 25/11: Giáo viên Mẫu (Toán, A), Nghỉ việc riêng: Đã bố trí; Giáo viên GV26, Nghỉ việc riêng: Đã bố trí.
  > - 26/11: Giáo viên GV12, Nghỉ việc riêng: Chờ duyệt; Giáo viên Văn (A), Nghỉ việc riêng: Đã bố trí.
  > - 27/11: Giáo viên GV27, Nghỉ ốm: Có xin miễn chờ xử lý.
  >
  > Bạn cần duyệt các đơn chờ duyệt bằng nút trên thẻ của từng đơn.

- **Đối chiếu:** các ca 23/11–27/11 được nêu khớp DB, nhưng:
  - Hôm nay là Chủ nhật 22/11; Trợ lý hiểu "tuần này" là 23–27/11 và bỏ ca 21/11 của Giáo viên Mẫu (`awaiting_substitute`).
  - Ngày 23/11, Giáo viên Mẫu có thêm một ca `awaiting_substitute` (hai tiết trống ở MT-06) nhưng câu trả lời chỉ nói
    "Đã bố trí (5 ca)".
  - 63,8 giây cho 7 lần gọi tool: không có tool tra theo khoảng ngày nên LLM gọi từng ngày.

## Việc cần làm từ test tay

1. MT-05: chế độ LLM phải gọi `my_substitute_summary` (hoặc chặn bằng code) khi giáo viên hỏi số liệu người khác, để trả
   câu từ chối theo phân quyền.
2. MT-02: câu trả lời phải lấy người bố trí từ kết quả tool (audit `actor_id`), không lẫn với người hỏi.
3. MT-08: thêm tham số khoảng ngày (hoặc tool tổng hợp theo tuần) và quy ước "tuần này"; không gộp trạng thái các ca
   cùng ngày.
