# Ontology — thực thể, trạng thái, quan hệ

**Mã việc:** T-003   **Trạng thái:** DRAFT, chờ cả nhóm review   **Nguồn:** `docs/prd.md` (§2, §3, §7), `docs/architecture_diagram.md`

File này chốt tên thực thể và trạng thái để mọi người dùng chung một ngôn ngữ trước khi code. Khi đổi, sửa file này trong cùng PR với code.

> **Quy trình v2.** Bản này theo "Quy trình v2": ý kiến của một thành viên nhóm, đã được xác nhận trong nhóm, **chưa kiểm chứng với trường**. Khác bản trước: duyệt MỘT bước (hiệu trưởng, hoặc thành viên BGH được ủy quyền theo cơ sở), không còn tổ trưởng duyệt cấp 1, không còn cấp 2, không còn ngưỡng số ngày, không còn vai trò giáo vụ; thêm cơ sở (`Campus`), ủy quyền (`Delegation`), và luồng sau duyệt cho người thay (hoàn thành, xin miễn, dạy bù). Các điểm chưa chốt ở §5. Khi tài liệu và code khác nhau thì theo code.

## 1. Thực thể

| Thực thể | Ý nghĩa | Trường chính | Ghi chú |
|---|---|---|---|
| `Tenant` | Một trường (hoặc một doanh nghiệp ở pack config) | `id`, `name`, `pack_id` | Mọi bảng khác có `tenant_id` (XD-02 rút gọn) |
| `Campus` | Cơ sở của trường | `id`, `tenant_id`, `name` | Đơn được định tuyến duyệt theo cơ sở của người tạo |
| `User` | Tài khoản đăng nhập | `id`, `tenant_id`, `email`, `name`, `role`, `teacher_id?`, `department?`, `campus_id?` | `role` xem §3. `department` là tổ chuyên môn (chuỗi, ví dụ "Toán"); tổ trưởng thấy đơn và bố trí người thay cho người cùng `department`. `campus_id` là cơ sở làm việc (hiệu trưởng cấp trường thì để trống). `email` duy nhất toàn hệ thống vì đăng nhập chỉ nhận email và mật khẩu |
| `Delegation` | Ủy quyền duyệt đơn | `id`, `tenant_id`, `principal_id`, `delegate_id`, `campus_id`, `valid_from`, `valid_to`, `revoked_at?` | Hiệu trưởng ủy cho một thành viên BGH (`delegate_id`) theo cơ sở, trong khoảng ngày. Hiệu lực khi chưa thu hồi và `valid_from` ≤ hôm nay ≤ `valid_to` (tính cả hai đầu, giờ Việt Nam). Thu hồi bằng đặt `revoked_at`, không xóa dòng |
| `Teacher` | Giáo viên | `id`, `tenant_id`, `name`, `department`, `subjects[]`, `max_periods_week` | `department` là tổ chuyên môn |
| `Class` | Lớp học | `id`, `tenant_id`, `name`, `grade` | Ví dụ 8A |
| `TimetableSlot` | Một tiết cố định hằng tuần trong thời khóa biểu của giáo viên | `id`, `tenant_id`, `teacher_id` (`User.id`), `class_id`, `subject`, `weekday` (1 = thứ Hai … 6 = thứ Bảy), `period`, `room?` | Dữ liệu thật do T-025 nạp; seed mẫu cho dev. Định dạng nạp ở `docs/api-contract.md` |
| `CasePeriod` | Một tiết của ca cần được dạy thay hoặc dạy bù (bố trí theo từng tiết) | `id`, `tenant_id`, `case_id`, `date`, `slot_id?` (`TimetableSlot`), `class_id?`, `subject?`, `period?`, `status`, `makeup_date?`, `created_at` | Sinh khi duyệt: thời khóa biểu của người nghỉ × các ngày trong khoảng nghỉ khớp thứ. Người nghỉ không có thời khóa biểu thì có MỘT tiết đại diện cả ca (`slot_id`, `period`... trống). `status`: `open`, `assigned`, `exemption_requested`, `makeup`, `done`. Duy nhất theo (`case_id`, `date`, `slot_id`) |
| `Exam` | Tiết hoặc tuần kiểm tra | `id`, `tenant_id`, `class_id`, `date`, `period?`, `kind` | Dùng cho cảnh báo gián đoạn |
| `Holiday` | Ngày nghỉ lễ | `date`, `name` | Dùng khi đếm ngày làm việc |
| `LeaveType` | Loại nghỉ | `code`, `name`, `yearly_quota_days`, `needs_attachment` | Cấu hình trong pack |
| `LeaveBalance` | Số dư phép | `teacher_id`, `leave_type`, `year`, `used_days`, `quota_days` | Tính bằng code, không do LLM |
| `Case` | Một ca xin nghỉ, đối tượng trung tâm | `id`, `tenant_id`, `requester_id`, `campus_id?`, `leave_type`, `date_from`, `date_to`, `reason`, `urgent`, `state`, `version`, `created_at` | `state` xem §2. `campus_id` là cơ sở của người tạo lúc tạo đơn và quyết định ai duyệt được. `version` bắt đầu từ 1 và tăng 1 sau mỗi lần ghi thành công. `urgent` chỉ là cờ ưu tiên, không đổi luồng |
| `PolicyChunk` | Đoạn văn bản chính sách đã nhúng | `id`, `doc_id`, `article`, `text`, `embedding[384]` | pgvector, embedding `multilingual-e5-small` |
| `Citation` | Trích dẫn gắn vào câu trả lời | `chunk_id`, `quote`, `verified` | `verified=true` chỉ khi verifier khớp nguyên văn |
| `SubstituteProposal` | Một lần bố trí người dạy thay cho MỘT TIẾT (giữ tên thực thể ban đầu) | `id`, `tenant_id`, `case_id`, `case_period_id?`, `teacher_id`, `rank`, `reason`, `violations[]`, `status`, `exemption_reason?`, `created_at` | `status`: `assigned` (đã bố trí), `exemption_requested` (người thay xin miễn, kèm `exemption_reason`), `done` (báo hoàn thành), `released` (được miễn: đã đổi người hoặc chuyển dạy bù). `teacher_id` là `User.id` của người được bố trí. Mỗi ca chỉ có một bản ghi đang hiệu lực (`assigned` hoặc `exemption_requested`). `reason` và `violations[]` để trống khi người điều phối bố trí tay (gợi ý tất định ở `src/core/ranking.py` hiện trên thẻ `period_plan`/`replan`) |
| `Impact` | Hệ quả của ca nghỉ | `case_id`, `affected_slots[]`, `has_exam`, `missing_periods` | Do code tính |
| `ApprovalStep` | Một quyết định duyệt | `id`, `case_id`, `level`, `approver_id`, `decision`, `note`, `decided_at` | `level` luôn là 1 (chỉ còn một bước, giữ cột cho tương thích). `decision`: `approve`, `reject`, `request_changes`. Khi duyệt theo ủy quyền, `approver_id` là BGH; hiệu trưởng ủy quyền nằm trong `AuditLog` (`acting_for`). Không có `tenant_id`: luôn truy cập qua `Case` đã lọc theo tenant |
| `Notification` | Thông báo trong ứng dụng | `id`, `user_id`, `case_id`, `kind`, `priority`, `read_at` | Chỉ in-app, không email/Zalo. **Chưa làm** |
| `AuditLog` | Nhật ký bất biến | `id`, `tenant_id`, `case_id?`, `actor_id`, `action`, `tool_result`, `pack_version`, `at` | Chỉ thêm, không sửa, không xóa; trigger DB chặn UPDATE, DELETE và TRUNCATE. `case_id` trống với thao tác ủy quyền (`delegation.create`, `delegation.revoke`) |
| `Pack` | Cấu hình miền | `id`, `version`, `yaml` | Xem `docs/pack-schema.md` |

## 2. Trạng thái của `Case`

Khớp sơ đồ FSM trong `docs/architecture_diagram.md` §3. Tên trạng thái giữ phong cách cũ (snake_case, `awaiting_*`).

| Trạng thái | Nghĩa | Ai chuyển vào |
|---|---|---|
| `draft` | Đơn đang soạn, chưa gửi | Người tạo đơn |
| `submitted` | Chờ định tuyến lại. **Chỉ dành cho đường quay về về sau (chưa làm).** Khi gửi duyệt, ca không dừng ở đây mà vào `awaiting_approval` ngay (nhật ký ghi `submitted` trong `tool_result.via`) | (chưa có đường vào trong code) |
| `changes_requested` | Người duyệt yêu cầu sửa; người tạo được sửa đơn | Người duyệt (`request_changes`) |
| `awaiting_approval` | Chờ duyệt, MỘT bước: hiệu trưởng, hoặc BGH có ủy quyền hiệu lực cho cơ sở của đơn | Người tạo bấm Gửi duyệt (hoặc gửi lại sau khi sửa) |
| `awaiting_substitute` | Đã duyệt, chờ bố trí người dạy thay | Người duyệt (`approve`) |
| `substitute_assigned` | Đã bố trí người dạy thay, chờ người đó báo hoàn thành (hoặc xin miễn) | Người điều phối (`assign`), hoặc xử lý xin miễn giữ/đổi người |
| `exemption_requested` | Người thay xin miễn/đổi kèm lý do chính đáng, chờ người điều phối xử lý | Người thay (`request_exemption`) |
| `makeup_pending` | Chờ dạy bù: không tìm được người thay, hoặc xin miễn được xử lý bằng dạy bù | Người điều phối (`schedule_makeup`, hoặc `resolve_exemption` với `makeup`) |
| `completed` | Hoàn thành (trạng thái cuối) | Người thay (`report_done`), hoặc người điều phối xác nhận đã dạy bù (`report_done` từ `makeup_pending`) |
| `rejected` | Bị từ chối (trạng thái cuối) | Người duyệt (`reject`) |
| `cancelled` | Người tạo đã hủy (trạng thái cuối). **Không có ở ontology bản đầu, thêm cho `DELETE /cases/{id}`** | Người tạo đơn, chỉ trước khi duyệt xong |

**Bố trí theo từng tiết.** Từ `awaiting_substitute` trở đi, mỗi hành động (`assign`, `report_done`, `request_exemption`, `resolve_exemption`, `schedule_makeup`) chạy trên TỪNG TIẾT (`CasePeriod`) bằng engine `src/core/period_fsm.py`; trạng thái của ca (các dòng `awaiting_substitute`, `substitute_assigned`, `exemption_requested`, `makeup_pending`, `completed` ở bảng trên) **được tổng hợp từ các tiết**, theo thứ tự ưu tiên: còn tiết `open` → `awaiting_substitute`; có tiết `exemption_requested` → `exemption_requested`; còn tiết `assigned` → `substitute_assigned`; chỉ còn tiết `makeup` (chưa `done`) → `makeup_pending`; mọi tiết `done` → `completed`. Tiết: `open` → `assigned` | `makeup`; `assigned` → `done` | `exemption_requested`; `exemption_requested` → `assigned` (giữ hoặc đổi người) | `makeup`; `makeup` → `done`. Quyền điều phối: tổ trưởng cùng tổ; hiệu trưởng và BGH được ủy quyền chỉ dự phòng khi tổ không còn tổ trưởng khác (đã xác nhận với trường 18/11, `approval.leadership_backup_only`); người xin nghỉ không tự xử lý; người thay chỉ thao tác trên tiết của mình. Ca chỉ có một tiết (không có thời khóa biểu) thì hành vi giống bố trí một người cho cả ca.

Bỏ so với bản trước: `L1_review`, `L2_review`, `urgent_review` (không còn bước tổ trưởng, cấp 2 và lộ trình đột xuất).

Hành động (đối số của engine `src/core/fsm.py`; từ `assign` trở xuống, bảng này mô tả hành vi cấp ca khi ca chỉ có một tiết, còn thực tế chạy theo từng tiết như trên):

| Hành động | Từ | Sang | Ai làm |
|---|---|---|---|
| `submit` | `draft`, `changes_requested` | `awaiting_approval` | Người tạo đơn (`teacher`, `dept_head`, `bgh`; hiệu trưởng không tạo đơn) |
| `approve` | `awaiting_approval` | `awaiting_substitute` | Hiệu trưởng; hoặc BGH có ủy quyền hiệu lực cho cơ sở của đơn (không áp dụng cho đơn của chính BGH) |
| `reject` | `awaiting_approval` | `rejected` | Như `approve` |
| `request_changes` | `awaiting_approval` | `changes_requested` | Như `approve`; bắt buộc kèm `note` |
| `cancel` | `draft`, `changes_requested`, `awaiting_approval` (và `submitted`) | `cancelled` | Người tạo đơn |
| `assign` | `awaiting_substitute` | `substitute_assigned` | Người điều phối: tổ trưởng cùng tổ với người xin nghỉ; hiệu trưởng, BGH có ủy quyền cho cơ sở của đơn chỉ khi tổ không còn tổ trưởng khác (đã xác nhận 18/11) |
| `report_done` | `substitute_assigned` | `completed` | Người thay được bố trí |
| `report_done` | `makeup_pending` | `completed` | Người điều phối (như `assign`) |
| `request_exemption` | `substitute_assigned` | `exemption_requested` | Người thay được bố trí; bắt buộc kèm lý do |
| `resolve_exemption` (`option`) | `exemption_requested` | `substitute_assigned` nếu `keep` (giữ phân công) hoặc `replace` (chọn giáo viên khác, kèm `teacher_id`); `makeup_pending` nếu `makeup` (xếp lịch dạy bù) | Người điều phối |
| `schedule_makeup` | `awaiting_substitute` | `makeup_pending` | Người điều phối: không tìm được người thay thì chuyển ca sang chờ dạy bù |

Quy tắc bất biến:
- Không có chuyển trạng thái nào xảy ra mà không có hành động của người (HITL). Kiểm tra bằng code ở state machine, không chỉ trong prompt.
- Mọi lần ghi trên ca (tạo, sửa, chuyển trạng thái, bố trí, xin miễn, xử lý xin miễn, dạy bù) ghi đúng một dòng `AuditLog` trong cùng giao dịch, kèm `version` mới trong `tool_result`; lỗi giữa chừng thì cả ca lẫn audit rollback. Khi hành động được thực hiện theo ủy quyền, `tool_result.acting_for` là id hiệu trưởng đã ủy quyền.
- **Duyệt một bước, định tuyến theo cơ sở.** Không có ngưỡng số ngày hay loại nghỉ, không có cấp 2. Người duyệt hợp lệ là hiệu trưởng của tenant (mọi cơ sở) hoặc BGH có ủy quyền hiệu lực cho `campus_id` của đơn. Một người duyệt là đủ; người thứ hai thao tác sau đó nhận `409` (lệch `version` hoặc ca không còn chờ duyệt). Nghỉ đột xuất chỉ là cờ ưu tiên (`urgent`), không đổi luồng.
- Không ai tự duyệt đơn của chính mình. Tổ trưởng không duyệt. Đơn của BGH chỉ hiệu trưởng duyệt (không có duyệt chéo giữa các BGH, kể cả BGH có ủy quyền). Đơn của giáo viên và tổ trưởng do hiệu trưởng hoặc BGH ủy quyền duyệt. Đơn không có `campus_id` chỉ hiệu trưởng duyệt được.
- Người xin nghỉ không tự bố trí người thay hay xử lý xin miễn cho đơn của mình (kể cả khi là tổ trưởng hay BGH).
- **Người thay không từ chối tùy ý.** Sau khi được bố trí họ chỉ có hai lựa chọn: báo hoàn thành, hoặc gửi lý do chính đáng để xin miễn/đổi. Không có hành động "từ chối".
- `request_changes` đưa ca sang `changes_requested`. Người tạo sửa đơn ở trạng thái này rồi gửi lại, ca về `awaiting_approval`. Chỉ sửa được đơn ở `draft` hoặc `changes_requested`.
- Hủy (`DELETE`): chỉ người tạo đơn, ở `draft`, `changes_requested`, `awaiting_approval`. Sau khi duyệt xong (`awaiting_substitute` trở đi) trả `409` "chưa hỗ trợ" (PRD §5 cần cả hai bên). Người duyệt không dùng `DELETE`, dùng `reject`.
- Hết đề xuất hoặc quá hạn ở `awaiting_substitute` đưa ca về `submitted` và báo người điều phối. **Chưa làm.**
- Mọi thao tác ghi trên `Case` đều mang `version` (khóa lạc quan): `submit`, `PATCH`, `decision`, `assignment`, `report-done`, `exemption`, `exemption/resolve`, `makeup`, hủy. Lệch `version` thì trả `409`, để hai người thao tác cùng lúc không ghi đè nhau (kiểm tra cả trên PostgreSQL với 8 yêu cầu duyệt đồng thời: đúng một thắng).

## 3. Vai trò và quyền

Tên vai trò là chuỗi lấy từ cấu hình, không phải enum. `registrar` (giáo vụ) **không còn trong luồng**: không có route nào dùng, không còn tài khoản mẫu.

| `role` | Xem | Làm |
|---|---|---|
| `teacher` | Đơn của mình; ca mình được bố trí dạy thay | Tạo, sửa nháp, gửi, hủy đơn của mình; báo hoàn thành hoặc xin miễn khi được bố trí dạy thay |
| `dept_head` (tổ trưởng) | Như `teacher`, cộng đơn của người cùng `department` (tổ). Không có `department` thì chỉ thấy đơn của mình | Tạo và gửi đơn như `teacher`; bố trí người thay và xử lý xin miễn/dạy bù cho đơn cùng tổ; **không duyệt** |
| `bgh` (thành viên Ban Giám hiệu) | Như `teacher`, cộng ca của các cơ sở đang được ủy quyền hiệu lực | Tạo và gửi đơn như `teacher`; duyệt đơn của cơ sở được ủy quyền (trừ đơn của BGH); bố trí người thay, xử lý xin miễn và dạy bù cho cơ sở được ủy quyền; xem ủy quyền của mình |
| `principal` (hiệu trưởng) | Toàn trường (mọi cơ sở) | **Không tạo hay gửi đơn** (xin nghỉ ngoài hệ thống; trả `403` nêu rõ). Duyệt mọi đơn (duy nhất duyệt đơn của BGH); bố trí và xử lý xin miễn/dạy bù; tạo, xem, thu hồi ủy quyền |
| `admin` (điều phối viên) | Toàn trường | Sửa pack YAML; không duyệt, không tạo đơn |

Mọi truy vấn lọc theo `tenant_id` của người dùng. Ca ngoài phạm vi xem (khác tenant, khác tổ, khác cơ sở không được ủy quyền, đơn người khác) trả `404`, không lộ việc ca có tồn tại. Ngoại lệ: BGH từng được ủy quyền cho cơ sở của ca nhưng nay **hết hạn hoặc bị thu hồi** nhận `403` nêu rõ lý do khi cố thao tác. Phạm vi của vai trò điều phối suy từ cấu hình: vai trò duyệt (`approver_role`) là cả trường, vai trò ủy quyền (`delegate_role`) theo cơ sở được ủy quyền, các vai trò còn lại trong `coordinator_roles` theo tổ. `admin` xem cả trường (đang viết tạm trong code, chuyển vào pack khi chốt vai trò).

## 4. Quan hệ chính

```mermaid
erDiagram
    TENANT ||--o{ USER : has
    TENANT ||--o{ CAMPUS : has
    TENANT ||--o{ TEACHER : has
    TENANT ||--|| PACK : uses
    CAMPUS ||--o{ USER : works_at
    CAMPUS ||--o{ CASE : routes
    CAMPUS ||--o{ DELEGATION : scopes
    USER ||--o{ DELEGATION : grants_or_receives
    TEACHER ||--o{ TIMETABLE_SLOT : teaches
    SCHOOL_CLASS ||--o{ TIMETABLE_SLOT : attends
    TEACHER ||--o{ LEAVE_BALANCE : owns
    TEACHER ||--o{ CASE : requests
    CASE ||--o{ APPROVAL_STEP : has
    CASE ||--o{ SUBSTITUTE_PROPOSAL : has
    CASE ||--|| IMPACT : has
    CASE ||--o{ AUDIT_LOG : records
    CASE ||--o{ NOTIFICATION : triggers
    POLICY_CHUNK ||--o{ CITATION : cited_by
```

## 5. Việc chưa chốt (cần nhóm quyết)
- **Giới hạn số lần xin miễn (PRD #10)**: code đang đếm theo **(ca, người thay)**, không theo tiết (một yêu cầu gồm nhiều tiết tính một lần), mặc định 1 lần, cấu hình ở `substitute.max_exemption_requests` (`null` = không giới hạn). Con số 1 và cách đếm này chờ phỏng vấn nhà trường.
- **Ca có thời khóa biểu nhưng không tiết nào trong khoảng nghỉ**: hiện vẫn có một tiết đại diện để người điều phối xử lý; có thể nên cho hoàn thành ngay vì không có tiết nào cần thay.
- **Trường có học thứ Bảy không?** Thời khóa biểu cho phép `weekday` 6, nên sinh tiết có thể có thứ Bảy, trong khi `working_days` hiển thị chỉ tính T2 đến T6. Cần hỏi nhà trường (T-007/T-008) để chốt một quy ước chung cho cả hai.
- **Thứ Bảy và ngày lễ khi sinh tiết**: tính thứ Bảy (thời khóa biểu cho phép `weekday` 6), loại Chủ nhật; chưa trừ ngày lễ (chưa có bảng `Holiday`). Số ngày làm việc để hiển thị (`working_days`) vẫn chỉ tính T2 đến T6.
- Sửa ngày nghỉ hoặc thời khóa biểu sau khi duyệt không sinh lại tiết (chỉ sinh một lần khi duyệt).
- **Hiệu trưởng cấp trường hay theo cơ sở?** Code đang giả định MỘT hiệu trưởng cấp trường duyệt mọi cơ sở (`principal` không gắn `campus_id`). Nếu mỗi cơ sở có hiệu trưởng riêng thì phải gắn `campus_id` cho `principal` và giới hạn phạm vi duyệt theo cơ sở; chưa làm.
- **Quy trình v2 chưa kiểm chứng với trường.** Cần phỏng vấn để xác nhận: một bước duyệt, BGH duyệt theo ủy quyền, tổ trưởng không duyệt, người thay không được từ chối, và các tên vai trò. Code đọc từ cấu hình nên đổi vai trò không cần sửa code.
- Ai duyệt khi hiệu trưởng vắng mà chưa ủy quyền cho cơ sở nào? Hiện đơn chờ đến khi có người duyệt hợp lệ.
- **Department nên là thực thể** (quan hệ giáo viên–tổ, đổi tổ trưởng; hiệu trưởng hoặc BGH được ủy quyền phân giáo viên vào tổ và chỉ định tổ trưởng), thay vì chuỗi `users.department` như hiện tại. Chuỗi chỉ đủ khi tổ ít đổi; chuyển tổ và đổi tổ trưởng cần lịch sử và quyền riêng. Đề xuất: giữ chuỗi cho MVP, chuyển thành thực thể sau phỏng vấn (T-007/T-008).
- **Gợi ý người thay**: lọc điều kiện cứng trước (có tiết trống, đúng chuyên môn), rồi mới xếp hạng cho người điều phối chọn. Tiêu chí xếp hạng sẽ bổ sung sau nên **chưa cố định trọng số trong schema**. Hệ thống chỉ gợi ý, không tự phân công; người điều phối quyết định (HITL).
- Cho phép nhiều bản ghi bố trí chờ cùng lúc (khi có xếp hạng đề xuất 2–3 người) hay chỉ một? Hiện chỉ một bản ghi đang hiệu lực mỗi ca.
- Hủy ca đã duyệt (cần cả người tạo và người duyệt) chưa có luồng.
- `Teacher.max_periods_week` và `max_periods_day`: lấy từ pack hay từ dữ liệu từng giáo viên? Đề xuất: giá trị mặc định ở pack, ghi đè theo giáo viên.
- Có lưu `Attachment` (giấy tờ nghỉ) không? PRD chưa nêu; đề xuất bỏ khỏi MVP.
- S-08 (điều chỉnh TKB) cần thêm thực thể (`Room`, số tiết theo môn). Chốt ở G0 theo Known Ambiguities #8.

## 6. Chưa làm trong code (đến thời điểm đồng bộ này)
- **Thông báo in-app** (`Notification`, `GET /notifications`): chưa làm; chưa có nhắc việc hay ưu tiên cho đơn `urgent`.
- `impact` (hệ quả thời khóa biểu, kiểm tra) và `citations` (RAG): `GET /cases/{id}` trả `impact: null` và `citations: []`.
- Xếp hạng người dạy thay (S-02..S-04): người điều phối bố trí tay; `reason` và `violations[]` để trống. Chỗ nối thuật toán ở `src/services/substitutes.py`.
- Hết đề xuất hoặc quá hạn (S-06), nhắc lại sau 24 giờ; đường quay về `submitted`.
- Hủy ca sau khi duyệt xong.
- Ngày lễ: số ngày làm việc (`working_days`, chỉ để hiển thị) mới trừ thứ Bảy và Chủ nhật, **chưa trừ ngày lễ** (chưa có bảng `Holiday`).
- Lọc `department` và `campus` ở `GET /cases`; bảng `Tenant`, `Teacher` và khóa ngoại tenant.
- Hiệu trưởng theo cơ sở (xem §5).
