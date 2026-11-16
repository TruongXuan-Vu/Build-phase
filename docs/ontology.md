# Ontology — thực thể, trạng thái, quan hệ

**Mã việc:** T-003   **Trạng thái:** DRAFT, chờ cả nhóm review   **Nguồn:** `docs/prd.md` (§2, §3, §7), `docs/architecture_diagram.md`

File này chốt tên thực thể và trạng thái để mọi người dùng chung một ngôn ngữ trước khi code. Khi đổi, sửa file này trong cùng PR với code.

## 1. Thực thể

| Thực thể | Ý nghĩa | Trường chính | Ghi chú |
|---|---|---|---|
| `Tenant` | Một trường (hoặc một doanh nghiệp ở pack config) | `id`, `name`, `pack_id` | Mọi bảng khác có `tenant_id` (XD-02 rút gọn) |
| `User` | Tài khoản đăng nhập | `id`, `tenant_id`, `name`, `role`, `teacher_id?` | `role` xem §3 |
| `Teacher` | Giáo viên | `id`, `tenant_id`, `name`, `department`, `subjects[]`, `max_periods_week` | `department` là tổ chuyên môn |
| `Class` | Lớp học | `id`, `tenant_id`, `name`, `grade` | Ví dụ 8A |
| `TimetableSlot` | Một tiết trong thời khóa biểu | `id`, `tenant_id`, `teacher_id`, `class_id`, `subject`, `weekday`, `period`, `room?` | Dữ liệu mẫu T2 |
| `Exam` | Tiết hoặc tuần kiểm tra | `id`, `tenant_id`, `class_id`, `date`, `period?`, `kind` | Dùng cho cảnh báo gián đoạn |
| `Holiday` | Ngày nghỉ lễ | `date`, `name` | Dùng khi đếm ngày làm việc |
| `LeaveType` | Loại nghỉ | `code`, `name`, `yearly_quota_days`, `needs_attachment` | Cấu hình trong pack |
| `LeaveBalance` | Số dư phép | `teacher_id`, `leave_type`, `year`, `used_days`, `quota_days` | Tính bằng code, không do LLM |
| `Case` | Một ca xin nghỉ, đối tượng trung tâm | `id`, `tenant_id`, `requester_id`, `leave_type`, `date_from`, `date_to`, `reason`, `urgent`, `state`, `version` | `state` xem §2 |
| `PolicyChunk` | Đoạn văn bản chính sách đã nhúng | `id`, `doc_id`, `article`, `text`, `embedding[384]` | pgvector, embedding `multilingual-e5-small` |
| `Citation` | Trích dẫn gắn vào câu trả lời | `chunk_id`, `quote`, `verified` | `verified=true` chỉ khi verifier khớp nguyên văn |
| `SubstituteProposal` | Một đề xuất người dạy thay | `id`, `case_id`, `teacher_id`, `rank`, `reason`, `violations[]`, `status` | `status`: `proposed`, `accepted`, `declined`, `expired` |
| `Impact` | Hệ quả của ca nghỉ | `case_id`, `affected_slots[]`, `has_exam`, `missing_periods` | Do code tính |
| `ApprovalStep` | Một bước duyệt | `id`, `case_id`, `level` (1 hoặc 2), `approver_id`, `decision`, `note`, `decided_at` | `decision`: `approve`, `reject`, `request_changes` |
| `Notification` | Thông báo trong ứng dụng | `id`, `user_id`, `case_id`, `kind`, `priority`, `read_at` | Chỉ in-app, không email/Zalo |
| `AuditLog` | Nhật ký bất biến | `id`, `tenant_id`, `case_id`, `actor_id`, `action`, `tool_result`, `at` | Chỉ thêm, không sửa, không xóa |
| `Pack` | Cấu hình miền | `id`, `version`, `yaml` | Xem `docs/pack-schema.md` |

## 2. Trạng thái của `Case`

Khớp sơ đồ FSM trong `docs/architecture_diagram.md` §3.

| Trạng thái | Nghĩa | Ai chuyển |
|---|---|---|
| `draft` | Đơn đang soạn, chưa gửi | Giáo viên |
| `submitted` | Đã gửi, chờ định tuyến | Giáo viên bấm Gửi duyệt (hoặc gửi lại sau khi sửa) |
| `changes_requested` | Người duyệt yêu cầu sửa; giáo viên được sửa đơn | Người duyệt (`request_changes`) |
| `urgent_review` | Nghỉ đột xuất, rút gọn bước duyệt | Hệ thống theo cấu hình pack (C-15) |
| `L1_review` | Chờ tổ trưởng | Hệ thống định tuyến theo ngưỡng số ngày |
| `L2_review` | Chờ hiệu trưởng (vượt ngưỡng) | Tổ trưởng duyệt |
| `awaiting_substitute` | Đã duyệt, chờ người thay xác nhận (S-06) | Người duyệt cuối |
| `completed` | Đã chốt phân công | Người thay chấp nhận |
| `rejected` | Bị từ chối | Người duyệt |

Quy tắc bất biến:
- Không có chuyển trạng thái nào xảy ra mà không có hành động của người (HITL). Kiểm tra bằng code ở state machine, không chỉ trong prompt.
- Mọi chuyển trạng thái ghi một dòng `AuditLog` trong cùng giao dịch.
- `request_changes` đưa ca sang `changes_requested`. Giáo viên sửa đơn ở trạng thái này rồi gửi lại, ca về `submitted` và được định tuyến lại từ cấp 1. Giáo viên chỉ sửa được đơn ở `draft` hoặc `changes_requested`.
- Hết đề xuất hoặc quá hạn phản hồi ở `awaiting_substitute` đưa ca về `submitted` và báo giáo vụ.
- Mọi thao tác ghi trên `Case` đều mang `version` (khóa lạc quan): `submit`, `PATCH`, `decision`, `assignment`, `substitute-response`, hủy. Lệch `version` thì trả `409`, để hai người thao tác cùng lúc không ghi đè nhau.

## 3. Vai trò và quyền

| `role` | Xem | Làm |
|---|---|---|
| `teacher` | Đơn của mình, đề nghị dạy thay gửi cho mình | Tạo, sửa nháp, gửi, hủy đơn của mình; chấp nhận hoặc từ chối dạy thay |
| `registrar` (giáo vụ) | Mọi ca đang xử lý trong trường | Xem đề xuất, chốt phân công, xem impact |
| `dept_head` (tổ trưởng) | Đơn của tổ mình | Duyệt cấp 1 |
| `principal` (hiệu trưởng) | Toàn trường | Duyệt cấp 2 |
| `admin` (điều phối viên) | Toàn bộ cấu hình, dashboard | Sửa pack YAML |

Mọi truy vấn lọc theo `tenant_id` của người dùng.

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
- `Teacher.max_periods_week` và `max_periods_day`: lấy từ pack hay từ dữ liệu từng giáo viên? Đề xuất: giá trị mặc định ở pack, ghi đè theo giáo viên.
- Có lưu `Attachment` (giấy tờ nghỉ) không? PRD chưa nêu; đề xuất bỏ khỏi MVP.
- S-08 (điều chỉnh TKB) cần thêm thực thể (`Room`, số tiết theo môn). Chốt ở G0 theo Known Ambiguities #8.
