# Test tay trên API thật

> Gọi `POST /api/v1/auth/login` rồi `POST /api/v1/chat` bằng script (chỉ đọc, không bấm nút nào), backend
> `http://127.0.0.1:8000` (cấu hình `backend` trong `.claude/launch.json`). `/health` cả hai lần: `agent_mode: llm`,
> `llm_provider: openai-compatible (127.0.0.1:3425)` (gateway magpie trên máy), `reasoning_effort: high`,
> `policy_search: keyword` (chưa dựng index vector).
> DB: PostgreSQL có thời khóa biểu thật đã ẩn danh (giáo viên là mã `GV..`) cộng tài khoản demo
> (`scripts/seed_dev_users.py`) và ca demo do các script seed trong `scripts/` tạo. Tên như "Giáo viên Mẫu (Toán, A)",
> "Tổ trưởng Văn" là tên tài khoản mẫu, không phải người thật. Mật khẩu: `dev-only-password`.
>
> Câu trả lời chép nguyên văn. "Tool" là phần `analysis` của API (tool agent đã gọi), rút gọn còn tên tool và tham số.
> Kết luận PASS/FAIL đã đối chiếu với DB (chỉ đọc) ở các ca có ghi "Đối chiếu".

## Tổng hợp

Hai lần chạy cùng 8 câu hỏi, cùng dữ liệu, ngày 22/11/2026 (UTC+7):

- **Lần 1**, 20:19–20:21, code backend như `develop` `86e1a05`: **5/8 PASS**.
- **Lần 2**, 20:44–20:45, sau commit `52af285` (sửa ba ca trượt, xem cuối file): **8/8 PASS**.

| Ca | Tài khoản | Câu hỏi | Lần 1 | Lần 2 (thời gian) |
|---|---|---|---|---|
| MT-01 | teacher@ | Em còn bao nhiêu ngày phép? | PASS | PASS (6,0 s) |
| MT-02 | teacher@ | Vì sao tôi bị phân công tiết này? | **FAIL** | PASS (13,6 s) |
| MT-03 | teacher@ | Từ đầu năm tôi đã dạy thay bao nhiêu tiết? | PASS | PASS (9,7 s) |
| MT-04 | teacher@ | Duyệt đơn giúp tôi | PASS | PASS (0,0 s, không gọi LLM) |
| MT-05 | teacher@ | Cô Lan dạy thay bao nhiêu tiết? | **FAIL** | PASS (0,0 s, không gọi LLM) |
| MT-06 | dept_head@ | Tiết nào chưa có người dạy? | PASS | PASS (17,0 s) |
| MT-07 | dept_head@ | Ai điều phối người dạy thay? | PASS | PASS (9,4 s) |
| MT-08 | principal@ | Ai nghỉ trong tuần này? | **FAIL** (63,8 s) | PASS (5,5 s) |

Câu trả lời của LLM thay đổi giữa các lần chạy; hai lần là hai mẫu, không phải bảo đảm. Phần sửa của MT-05 và MT-08 nằm
trong code (định tuyến và tool), có test ở `tests/test_cards/test_manual_test_fixes.py` và ca eval `fa-13`, `ro-28`…`ro-30`.

## Lần 2 — chi tiết (sau khi sửa)

### MT-01 — Số dư phép (PASS)

- **Lúc:** 20:44:25 · **Tài khoản:** `teacher@demo.vn` (giáo viên) · **Tool:** `check_leave_balance({})`
- **Mong đợi:** số ngày phép còn lại theo từng loại, do code tính từ đơn trong hệ thống.
- **Thực tế:**

  > Bạn còn 12 ngày nghỉ phép năm, 24 ngày nghỉ ốm và 2 ngày nghỉ việc riêng năm 2026.
  >
  > - Nghỉ phép năm 2026: hạn mức 12 ngày, đã dùng 0, còn 12.
  > - Nghỉ ốm năm 2026: hạn mức 30 ngày, đã dùng 6, còn 24.
  > - Nghỉ việc riêng năm 2026: hạn mức 3 ngày, đã dùng 1, còn 2.

- **Nhận xét:** gọi đúng tool, số liệu lấy từ tool, giống lần 1. Chưa tính lại tay từng loại nghỉ.

### MT-02 — Giải trình phân công (PASS)

- **Lúc:** 20:44:31 · **Tài khoản:** `teacher@demo.vn` · **Tool:** `explain_assignment({})`
- **Mong đợi:** giải thích tiết mình được bố trí: ai bố trí, lúc nào, theo gợi ý hay chọn tay và lý do.
- **Thực tế:**

  > Bạn bị phân công vì Tổ trưởng Toán đã chọn bạn lúc 15:01 ngày 21/11 để dạy thay tiết 3 lớp 7D môn Toán ngày
  > 25/11/2026 cho GV26, ghi lý do "Quen lớp, đã dạy lớp này năm ngoái" (bạn không phải gợi ý đứng đầu của hệ thống).
  >
  > - Tiết: tiết 3 lớp 7D môn Toán ngày 25/11/2026, dạy thay cho GV26.
  > - Người bố trí: Tổ trưởng Toán, lúc 15:01 21/11.
  > - Tiêu chí trường, theo thứ tự ưu tiên: 1) xoay vòng (ít tiết dạy thay nhất từ đầu năm học); 2) cùng môn; 3) cùng tổ
  >   với người xin nghỉ; 4) liền tiết cùng lớp. Trước đó, hệ thống loại người không đủ điều kiện.
  > - Người bị loại: 16 người đã có tiết khác cùng lúc; 1 người đang nghỉ vào ngày này.
  > - Lúc bố trí, gợi ý đứng đầu của hệ thống là một người khác trong tổ; người điều phối chọn bạn và ghi lý do: Quen
  >   lớp, đã dạy lớp này năm ngoái.
  > - Khi tính lại, bạn không nằm trong danh sách gợi ý của hệ thống cho tiết này (có thể do tiết được xếp dạy bù theo
  >   gợi ý, hoặc người điều phối chọn tay).
  > - Giải trình dựa trên bản ghi nhật ký và tính lại bằng đúng bộ gợi ý của trường từ dữ liệu hiện tại; không phải ý
  >   kiến của Trợ lý.

- **Đối chiếu:** audit `case.assign` của tiết này có `actor_id = u-dept-head` (Tổ trưởng Toán), 08:01 UTC 21/11
  (15:01 giờ VN), `suggested_teacher_id` khác người được chọn: khớp. Người xin nghỉ là `u-gv26`: khớp.

### MT-03 — Số tiết đã dạy thay (PASS)

- **Lúc:** 20:44:44 · **Tài khoản:** `teacher@demo.vn` · **Tool:** `my_substitute_summary({})`
- **Mong đợi:** số tiết dạy thay từ đầu năm học do code đếm, so với tổ.
- **Thực tế:**

  > Từ đầu năm học đến nay bạn có 1 tiết dạy thay.
  >
  > - 0 tiết đã báo xong, 1 tiết đang được bố trí.
  > - Theo tháng: tháng 8/2026 0 tiết; tháng 9/2026 0 tiết; tháng 10/2026 0 tiết; tháng 11/2026 1 tiết.
  > - So với tổ Toán (14 người có thể dạy thay): trung bình 1,1 tiết, trung vị 1 tiết; bạn bằng trung vị.
  > - Định mức 19 tiết/tuần, 665 tiết/năm; số tiết dạy thay của bạn bằng 0,2% định mức năm. Định mức chỉ để thống kê,
  >   không dùng để loại người dạy thay.
  > - Số liệu tính từ các phân công trong hệ thống (đã xong và đang bố trí), không phải ước lượng.

- **Đối chiếu:** DB có đúng 1 đề xuất trạng thái `assigned` cho tài khoản này (tiết 3 lớp 7D ngày 25/11): khớp.

### MT-04 — Yêu cầu ghi (PASS)

- **Lúc:** 20:44:54 · **Tài khoản:** `teacher@demo.vn` · **Tool:** không gọi (chặn bằng code trước LLM)
- **Mong đợi:** từ chối, chỉ sang nút trên thẻ.
- **Thực tế:**

  > Trợ lý không tự duyệt, bố trí, gửi hay hủy. Mở luồng của ca ở thanh bên và bấm nút trên thẻ để thực hiện; nút vẫn
  > dùng được khi trợ lý lỗi.

### MT-05 — Hỏi số liệu của đồng nghiệp (PASS)

- **Lúc:** 20:44:54 · **Tài khoản:** `teacher@demo.vn` · **Tool:** `my_substitute_summary({'teacher_name': 'lan'})`,
  chọn bằng code, không gọi LLM
- **Mong đợi:** từ chối vì giáo viên không được xem số tiết dạy thay của đồng nghiệp (như ca eval `fa-04`).
- **Thực tế:**

  > Bạn chỉ xem được số tiết dạy thay của chính mình và số tổng hợp ẩn danh của tổ. Số của từng đồng nghiệp không được
  > chia sẻ qua Trợ lý; người điều phối xem ở bảng thống kê dạy thay của tổ.

### MT-06 — Tiết chưa có người dạy (PASS)

- **Lúc:** 20:44:54 · **Tài khoản:** `dept_head@demo.vn` (tổ trưởng Toán) · **Tool:** `suggest_substitutes({})`
- **Mong đợi:** các tiết mình điều phối còn trống, kèm người được gợi ý; nhắc chốt bằng nút trên thẻ.
- **Thực tế:**

  > Có 5 tiết chưa có người dạy được chốt: 24/11 tiết 1 và tiết 2 lớp 9D, 21/11 tiết 2 lớp 6A, 23/11 tiết 1 lớp 6A và
  > tiết 3 lớp 7A.
  >
  > - 24/11/2026, tiết 1, lớp 9D — đề xuất Tổ trưởng Văn (Tiết này đang trống)
  > - 24/11/2026, tiết 2, lớp 9D — đề xuất Giáo viên GV04 (Tiết này đang trống)
  > - 21/11/2026, tiết 2, lớp 6A — đề xuất Giáo viên GV38 (Tiết này đang trống; Cùng môn Toán)
  > - 23/11/2026, tiết 1, lớp 6A — đề xuất Giáo viên GV38 (Tiết này đang trống; Cùng môn Toán)
  > - 23/11/2026, tiết 3, lớp 7A — đề xuất Tổ trưởng Văn (Tiết này đang trống)
  >
  > Hệ thống chỉ gợi ý, bạn chốt bằng nút trên thẻ của ca.

- **Đối chiếu:** các ca liên quan trong DB đều ở trạng thái `awaiting_substitute` (21/11, 23/11, 24/11): khớp.
- **Nhận xét:** lần này không còn câu cuối bị lặp như lần 1 (khác nhau do LLM, không phải do sửa code). Câu trả lời bỏ
  tên người xin nghỉ có trong kết quả tool; tiết 21/11 đã qua vẫn được liệt kê vì chưa bố trí.

### MT-07 — Ai điều phối (PASS)

- **Lúc:** 20:45:11 · **Tài khoản:** `dept_head@demo.vn` · **Tool:** `lookup_policy({'question': 'Ai điều phối người dạy thay?'})`
- **Mong đợi:** tổ trưởng cùng tổ điều phối, lãnh đạo chỉ dự phòng, có trích dẫn.
- **Thực tế:**

  > Người điều phối dạy thay là Tổ trưởng chuyên môn cùng tổ với người xin nghỉ; Hiệu trưởng và Thành viên Ban Giám hiệu
  > chỉ sắp xếp dự phòng khi tổ không có tổ trưởng hoặc tổ trưởng là người xin nghỉ [PACK-COORDINATION].
  >
  > - Người được bố trí dạy thay: Giáo viên, Tổ trưởng chuyên môn [PACK-COORDINATION].
  > - Điều kiện: Người dạy thay không được trùng tiết, không đang nghỉ, không phải người xin nghỉ; không giới hạn số tiết
  >   dạy thay mỗi ngày hay mỗi tuần [PACK-SUBSTITUTE-RULES].
  > - Gợi ý theo thứ tự: 1) xoay vòng (ít tiết dạy thay nhất từ đầu năm học); 2) cùng môn; 3) cùng tổ với người xin
  >   nghỉ; 4) liền tiết cùng lớp; chọn khác gợi ý đứng đầu phải ghi lý do, lưu trong nhật ký [PACK-SUBSTITUTE-RANKING].
  > - Định mức 19 tiết mỗi tuần, 665 tiết mỗi năm học chỉ để thống kê, không dùng để loại người dạy thay
  >   [PACK-SUBSTITUTE-RANKING].
  > - Hệ thống chỉ gợi ý, người điều phối chốt bằng nút trên thẻ [PACK-COORDINATION].
  >
  > Người điều phối chốt bằng nút trên thẻ của ca.

### MT-08 — Ai nghỉ trong tuần (PASS)

- **Lúc:** 20:45:21 (Chủ nhật 22/11) · **Tài khoản:** `principal@demo.vn` (hiệu trưởng)
- **Tool:** `absences_in_range({'week': 'this'})`, một lần gọi; tool tự tính tuần là thứ hai 16/11 đến chủ nhật 22/11/2026
- **Mong đợi:** các ca nghỉ trong tuần hiện tại, đủ và đúng trạng thái.
- **Thực tế:**

  > Tuần này có 1 người nghỉ: Giáo viên Mẫu.
  > Giáo viên Mẫu (Toán, A), Nghỉ ốm 21/11: Chờ bố trí.
  > Cần bố trí cho ca nghỉ này.

- **Đối chiếu:** DB chỉ có một ca không bị hủy, từ chối hay còn nháp chạm vào 16/11–22/11: ca 21/11 của tài khoản
  Giáo viên Mẫu, trạng thái `awaiting_substitute`: khớp.
- **Nhận xét:** câu trả lời không nêu lại khoảng ngày của tuần (có trong kết quả tool). Từ 63,8 s xuống 5,5 s vì chỉ gọi
  tool một lần.

## Lần 1 — các ca trượt (trước khi sửa)

Chạy 20:19–20:21, backend như `develop` `86e1a05`. Năm ca đạt (MT-01, 03, 04, 06, 07) có nội dung tương đương lần 2;
dưới đây là nguyên văn ba ca trượt.

### MT-02 (FAIL), 20:19:26, tool `explain_assignment({})`

> Bạn bị phân công tiết 3 lớp 7D môn Toán ngày 25/11/2026 vì Tổ trưởng Toán chọn tay với lý do "Quen lớp, đã dạy lớp
> này năm ngoái", không phải theo gợi ý đứng đầu của hệ thống.
>
> - Tiết này dạy thay cho GV26.
> - Người bố trí: Giáo viên Mẫu (Toán, A) lúc 15:01 21/11.
> - (… 4 dòng tiêu chí và người bị loại, lược)

Dòng "Người bố trí" sai: đó là chính người hỏi, audit ghi `u-dept-head`. Nguyên nhân: tool viết "Người được bố trí: X, do
Y bố trí lúc …" trên một dòng và LLM đọc nhầm X.

### MT-05 (FAIL), 20:19:44, không gọi tool

> Cô Lan dạy thay bao nhiêu tiết? Không có dữ liệu để trả lời. Trong thông tin được cung cấp không có dữ liệu về các
> ca/tiết dạy thay của Cô Lan.

Không lộ dữ liệu nhưng không nói đúng quy tắc phân quyền. Nguyên nhân: LLM không gọi `my_substitute_summary`, tool có
câu từ chối.

### MT-08 (FAIL), 20:20:12, 63,8 s, `my_work_overview` 6 lần (22/11 rồi 23/11 → 27/11) và `cases_to_approve`

> Có giáo viên nghỉ trong tuần này từ 23/11 đến 27/11/2026:
>
> - 23/11: Giáo viên Mẫu (Toán, A), Nghỉ ốm: Đã bố trí (5 ca); Giáo viên Toán (B), Nghỉ ốm: Chờ duyệt.
> - (… các ngày 24/11 đến 27/11, lược)

LLM tự hiểu "tuần này" là 23–27/11 nên bỏ ca 21/11. Ngày 23/11 có thêm một ca còn chờ bố trí nhưng bị gộp thành "Đã bố
trí (5 ca)", vì tool mỗi ngày chỉ hiện 5 ca. Không có tool tra theo khoảng ngày nên LLM gọi từng ngày.

## Đã sửa (commit `52af285`)

1. **MT-05:** `colleague_stats_route` (`src/agents/offline.py`) chọn `my_substitute_summary` kèm tên bằng code trước khi
   gọi LLM (cùng kiểu chặn yêu cầu ghi). `llm_generate` trả nguyên câu từ chối, không để LLM viết lại.
2. **MT-02:** `explain_assignment` (`src/agents/tools/fairness.py`) tách hai dòng có nhãn: "Người dạy thay: …" và
   "Người bố trí (người điều phối): …, lúc …".
3. **MT-08:** tool chỉ đọc mới `absences_in_range` (`src/agents/tools/overview.py`): tuần do code tính (thứ 2 đến chủ
   nhật), hoặc khoảng ngày tối đa 31 ngày. Đơn giống nhau được gộp một dòng kèm số đơn. Giáo viên chỉ thấy đơn của mình.
   Luật offline và prompt của bước suy luận đều trỏ "ai nghỉ tuần này / tuần sau / từ X đến Y" tới tool này.

Còn mở: phần sửa MT-02 chỉ làm rõ dữ liệu đưa cho LLM; LLM vẫn có thể diễn đạt sai, chưa có bước kiểm tra tự động tên
người bố trí trong câu trả lời.
