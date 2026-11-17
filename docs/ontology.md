# Ontology — thực thể, trạng thái, quan hệ

**Mã việc:** T-003   **Trạng thái:** DRAFT, chờ cả nhóm review   **Nguồn:** `docs/prd.md` (§2, §3, §7), `docs/architecture_diagram.md`

File này chốt tên thực thể và trạng thái để mọi người dùng chung một ngôn ngữ trước khi code. Khi đổi, sửa file này trong cùng PR với code.

## 1. Thực thể

| Thực thể | Ý nghĩa | Trường chính | Ghi chú |
|---|---|---|---|
| `Tenant` | Một trường (hoặc một doanh nghiệp ở pack config) | `id`, `name`, `pack_id` | Mọi bảng khác có `tenant_id` (XD-02 rút gọn) |
| `User` | Tài khoản đăng nhập | `id`, `tenant_id`, `email`, `name`, `role`, `teacher_id?`, `department?` | `role` xem §3. `department` là tổ chuyên môn (chuỗi, ví dụ "Toán"); tổ trưởng chỉ thấy và duyệt đơn của người tạo cùng `department`. `email` duy nhất toàn hệ thống vì đăng nhập chỉ nhận email và mật khẩu |
| `Teacher` | Giáo viên | `id`, `tenant_id`, `name`, `department`, `subjects[]`, `max_periods_week` | `department` là tổ chuyên môn |
| `Class` | Lớp học | `id`, `tenant_id`, `name`, `grade` | Ví dụ 8A |
| `TimetableSlot` | Một tiết trong thời khóa biểu | `id`, `tenant_id`, `teacher_id`, `class_id`, `subject`, `weekday`, `period`, `room?` | Dữ liệu mẫu T2 |
| `Exam` | Tiết hoặc tuần kiểm tra | `id`, `tenant_id`, `class_id`, `date`, `period?`, `kind` | Dùng cho cảnh báo gián đoạn |
| `Holiday` | Ngày nghỉ lễ | `date`, `name` | Dùng khi đếm ngày làm việc |
| `LeaveType` | Loại nghỉ | `code`, `name`, `yearly_quota_days`, `needs_attachment` | Cấu hình trong pack |
| `LeaveBalance` | Số dư phép | `teacher_id`, `leave_type`, `year`, `used_days`, `quota_days` | Tính bằng code, không do LLM |
| `Case` | Một ca xin nghỉ, đối tượng trung tâm | `id`, `tenant_id`, `requester_id`, `leave_type`, `date_from`, `date_to`, `reason`, `urgent`, `state`, `version`, `created_at` | `state` xem §2. `version` bắt đầu từ 1 và tăng 1 sau mỗi lần ghi thành công |
| `PolicyChunk` | Đoạn văn bản chính sách đã nhúng | `id`, `doc_id`, `article`, `text`, `embedding[384]` | pgvector, embedding `multilingual-e5-small` |
| `Citation` | Trích dẫn gắn vào câu trả lời | `chunk_id`, `quote`, `verified` | `verified=true` chỉ khi verifier khớp nguyên văn |
| `SubstituteProposal` | Một đề xuất người dạy thay | `id`, `tenant_id`, `case_id`, `teacher_id`, `rank`, `reason`, `violations[]`, `status`, `created_at` | `status`: `proposed`, `accepted`, `declined`, `expired`. `teacher_id` là `User.id` của giáo viên được đề nghị. Khi giáo vụ chốt người mới trong lúc đề nghị cũ còn `proposed` thì đề nghị cũ thành `expired`. `reason` và `violations[]` để trống khi giáo vụ chốt tay (chưa có thuật toán xếp hạng) |
| `Impact` | Hệ quả của ca nghỉ | `case_id`, `affected_slots[]`, `has_exam`, `missing_periods` | Do code tính |
| `ApprovalStep` | Một bước duyệt | `id`, `case_id`, `level` (1 hoặc 2), `approver_id`, `decision`, `note`, `decided_at` | `decision`: `approve`, `reject`, `request_changes`. Không có `tenant_id`: luôn truy cập qua `Case` đã lọc theo tenant |
| `Notification` | Thông báo trong ứng dụng | `id`, `user_id`, `case_id`, `kind`, `priority`, `read_at` | Chỉ in-app, không email/Zalo |
| `AuditLog` | Nhật ký bất biến | `id`, `tenant_id`, `case_id`, `actor_id`, `action`, `tool_result`, `pack_version`, `at` | Chỉ thêm, không sửa, không xóa; trigger DB chặn UPDATE, DELETE và TRUNCATE |
| `Pack` | Cấu hình miền | `id`, `version`, `yaml` | Xem `docs/pack-schema.md` |

## 2. Trạng thái của `Case`

Khớp sơ đồ FSM trong `docs/architecture_diagram.md` §3.

| Trạng thái | Nghĩa | Ai chuyển |
|---|---|---|
| `draft` | Đơn đang soạn, chưa gửi | Giáo viên |
| `submitted` | Chờ định tuyến lại. **Chỉ dùng cho đường quay về từ `awaiting_substitute` (hết đề xuất hoặc quá hạn), chưa làm.** Khi giáo viên gửi duyệt, ca không dừng ở đây mà được định tuyến ngay | (chưa có đường vào trong code) |
| `changes_requested` | Người duyệt yêu cầu sửa; giáo viên được sửa đơn | Người duyệt (`request_changes`) |
| `urgent_review` | Nghỉ đột xuất, bước duyệt đầu tiên của lộ trình rút gọn | Giáo viên bấm Gửi duyệt khi đơn `urgent` và pack bật `urgent` (C-15) |
| `L1_review` | Chờ tổ trưởng | Giáo viên bấm Gửi duyệt (hoặc gửi lại sau khi sửa); định tuyến do code, trong cùng thao tác |
| `L2_review` | Chờ hiệu trưởng (vượt ngưỡng) | Tổ trưởng duyệt cấp 1 |
| `awaiting_substitute` | Đã duyệt xong, chờ người dạy thay (S-06). Giáo vụ chốt người (`assignment`), người đó phản hồi (`substitute-response`) | Người duyệt cuối |
| `completed` | Đã chốt phân công | Người được đề nghị chấp nhận dạy thay |
| `rejected` | Bị từ chối (trạng thái cuối) | Người duyệt |
| `cancelled` | Người tạo đơn đã hủy (trạng thái cuối). **Ontology bản đầu chưa có, thêm cho `DELETE /cases/{id}`** | Người tạo đơn, chỉ trước khi duyệt xong |

Quy tắc bất biến:
- Không có chuyển trạng thái nào xảy ra mà không có hành động của người (HITL). Kiểm tra bằng code ở state machine, không chỉ trong prompt.
- Mọi lần ghi trên ca (tạo, sửa, chuyển trạng thái, chốt người thay, phản hồi) ghi đúng một dòng `AuditLog` trong cùng giao dịch, kèm `version` mới trong `tool_result`; lỗi giữa chừng thì cả ca lẫn audit rollback.
- `submit` định tuyến ngay trong cùng thao tác: `draft` thành `L1_review` (hoặc `urgent_review` khi đơn đột xuất và pack bật `urgent`). Nhật ký ghi `submitted` trong `tool_result.via` như bước đi qua, không lưu thành trạng thái.
- Cấp cần duyệt do cấu hình quyết định, không viết cứng: cấp đầu luôn bắt buộc, cấp sau chỉ bắt buộc khi số ngày làm việc **vượt** `required_if_days_over`. Đơn đột xuất bỏ các cấp trong `skip_levels`.
- `request_changes` (bắt buộc kèm `note`) đưa ca sang `changes_requested`. Giáo viên sửa đơn ở trạng thái này rồi gửi lại, ca được định tuyến lại từ cấp 1 (tính lại theo số ngày mới). Giáo viên chỉ sửa được đơn ở `draft` hoặc `changes_requested`.
- Người duyệt không tự duyệt đơn của chính mình. Mỗi cấp chỉ do đúng vai trò của cấp đó duyệt; sai cấp thì `403`.
- Hủy (`DELETE`): chỉ người tạo đơn, ở `draft`, `changes_requested`, `urgent_review`, `L1_review`, `L2_review`. Sau khi duyệt xong (`awaiting_substitute`) trả `409` "chưa hỗ trợ" (PRD §5 cần cả hai bên). Người duyệt không dùng `DELETE`, dùng `reject`.
- Ở `awaiting_substitute`: `assignment` (giáo vụ) tạo đề nghị `proposed` và ca vẫn ở `awaiting_substitute`; người được đề nghị `accept` thì ca sang `completed`; `decline` thì ca **vẫn ở `awaiting_substitute`** để giáo vụ chốt lại. **Chưa tự chuyển sang người kế tiếp.**
- Hết đề xuất hoặc quá hạn phản hồi ở `awaiting_substitute` đưa ca về `submitted` và báo giáo vụ. **Chưa làm.**
- Mọi thao tác ghi trên `Case` đều mang `version` (khóa lạc quan): `submit`, `PATCH`, `decision`, `assignment`, `substitute-response`, hủy. Lệch `version` thì trả `409`, để hai người thao tác cùng lúc không ghi đè nhau.

## 3. Vai trò và quyền

| `role` | Xem | Làm |
|---|---|---|
| `teacher` | Đơn của mình; đơn có đề nghị dạy thay gửi cho mình | Tạo, sửa nháp, gửi, hủy đơn của mình; chấp nhận hoặc từ chối dạy thay |
| `registrar` (giáo vụ) | Mọi ca trong trường | Xem đề xuất, chốt phân công (`assignment`), xem impact |
| `dept_head` (tổ trưởng) | Đơn của người tạo cùng `department` (tổ) với mình. Không có `department` thì không thấy đơn nào | Duyệt cấp 1 (chỉ đơn cùng tổ) |
| `principal` (hiệu trưởng) | Toàn trường | Duyệt cấp 2 (xuyên tổ) |
| `admin` (điều phối viên) | Toàn bộ trường | Sửa pack YAML |

Mọi truy vấn lọc theo `tenant_id` của người dùng. Ca ngoài phạm vi xem (khác tenant, khác tổ, đơn người khác) trả `404`, không lộ việc ca có tồn tại. Phạm vi xem của vai trò duyệt (`tenant` hoặc `department`) lấy từ cấu hình cấp duyệt (`approval.levels[].scope`); `registrar` và `admin` xem cả trường (đang viết tạm trong code, chuyển vào pack khi chốt vai trò).

## 4. Quan hệ chính

```mermaid
erDiagram
    TENANT ||--o{ USER : has
    TENANT ||--o{ TEACHER : has
    TENANT ||--|| PACK : uses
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
- Tên vai trò, ngưỡng số ngày và số cấp duyệt còn chờ phỏng vấn giáo vụ; code đọc từ cấu hình nên đổi không cần sửa code.
- Hủy ca đã duyệt (cần cả người tạo và người duyệt) chưa có luồng.
- `Teacher.max_periods_week` và `max_periods_day`: lấy từ pack hay từ dữ liệu từng giáo viên? Đề xuất: giá trị mặc định ở pack, ghi đè theo giáo viên.
- Có lưu `Attachment` (giấy tờ nghỉ) không? PRD chưa nêu; đề xuất bỏ khỏi MVP.
- S-08 (điều chỉnh TKB) cần thêm thực thể (`Room`, số tiết theo môn). Chốt ở G0 theo Known Ambiguities #8.

## 6. Chưa làm trong code (đến thời điểm đồng bộ này)
- `impact` (hệ quả thời khóa biểu, kiểm tra) và `citations` (RAG): `GET /cases/{id}` trả `impact: null` và `citations: []`.
- Xếp hạng người dạy thay (S-02..S-04): giáo vụ chốt tay; `reason` và `violations[]` để trống. Chỗ nối thuật toán ở `src/services/substitutes.py`.
- Tự chuyển người kế tiếp khi từ chối; hết đề xuất hoặc quá hạn phản hồi (S-06); nhắc lại sau 24 giờ.
- Hủy ca sau khi duyệt xong.
- Ngày lễ: số ngày làm việc hiện chỉ trừ thứ Bảy và Chủ nhật, **chưa trừ ngày lễ** (chưa có bảng `Holiday`).
- Lọc `department` ở `GET /cases`; bảng `Tenant`, `Teacher` và khóa ngoại tenant.
