# API contract (REST)

**Mã việc:** T-003   **Trạng thái:** DRAFT, chờ cả nhóm review   **Nguồn:** `docs/prd.md` §4–§6, `docs/ontology.md`

Backend và frontend dùng contract này làm chuẩn để làm song song. Khi code đã có, Swagger UI (`/docs`) là nguồn chính thức; file này chỉ chốt hình dạng ban đầu. Khi đổi API, sửa file này trong cùng PR.

**Đã đồng bộ với code** (nhánh `feature/case-fsm`): phần Xác thực, Ca nghỉ, Duyệt, Dạy thay và `audit` mô tả đúng những gì server đang làm, kèm ví dụ response thật ở cuối file. Khi file này và code khác nhau thì theo code.

## Quy ước chung
- Tiền tố `/api/v1`, JSON UTF-8, thời gian ISO 8601, ngày `YYYY-MM-DD`.
- Xác thực: `Authorization: Bearer <JWT>`. JWT chứa `user_id`, `tenant_id`, `role`.
- Mọi truy vấn tự lọc theo `tenant_id` trong JWT; client không gửi `tenant_id`.
- Ca ngoài phạm vi xem (khác tenant, khác tổ với tổ trưởng, đơn của người khác với giáo viên) trả `404`, không lộ việc ca có tồn tại.
- Mọi thao tác ghi thành công trên ca trả về ca mới (có `version` mới); các thao tác sau khi duyệt xong (`assignment`, `substitute-response`) trả cả `approval_steps` và `substitutes` như `GET /cases/{id}`.
- **Mọi** hành động ghi trên `Case` (`PATCH`, `submit`, `decision`, `assignment`, `substitute-response`, `DELETE`) gửi kèm `version` (khóa lạc quan): trong body với POST/PATCH, và trong header `If-Match` với DELETE. Lệch `version` thì trả `409 version_conflict`. Mỗi lần ghi thành công tăng `version` và trả về giá trị mới.
- Chạy lâu (5–20 giây): trả `202` kèm `job_id`, client hỏi lại hoặc nhận qua `/cases/{id}`.

## Định dạng lỗi
```json
{ "error": { "code": "validation_failed", "message": "Thiếu trường date_from", "fields": ["date_from"] } }
```

| HTTP | `code` | Khi nào |
|---|---|---|
| 400 | `validation_failed` | Thiếu hoặc sai trường |
| 401 | `unauthenticated` | Chưa đăng nhập hoặc token hết hạn |
| 403 | `forbidden` | Sai vai trò (kể cả sai cấp duyệt hoặc không phải người được đề nghị), tự duyệt đơn của mình, không phải người tạo đơn khi sửa/gửi/hủy, hoặc token lệch tenant |
| 404 | `not_found` | Không có ca hoặc không được xem (khác tenant, khác tổ, đơn của người khác) |
| 409 | `version_conflict` / `invalid_transition` | Lệch `version`, hoặc chuyển trạng thái không hợp lệ (kể cả sửa ca không còn ở `draft`/`changes_requested`, hủy ca đã duyệt xong) |
| 422 | `citation_unverified` | Verifier chặn trích dẫn không khớp |
| 503 | `llm_unavailable` | Hết quota và model dự phòng cũng lỗi; ca không mất |

## Endpoint

### Xác thực
| Method | Path | Mô tả |
|---|---|---|
| POST | `/auth/login` | Nhận `{email, password}`, trả `{access_token, user}`. `user` gồm `id`, `tenant_id`, `email`, `name`, `role`, `teacher_id`, `department`. Sai email hoặc mật khẩu: `401` cùng một thông điệp |
| GET | `/me` | Thông tin người dùng và vai trò (cùng các trường như `user` ở trên, gồm `department`) |

### Chat tạo đơn (giáo viên) — US-001
| Method | Path | Mô tả |
|---|---|---|
| POST | `/chat` | Gửi `{session_id, message}`. Trả `{response, parsed_leave?, citations[], balance?, missing_fields[], session_id}`. Thiếu trường thì `missing_fields` không rỗng và `response` là câu hỏi lại |
| POST | `/chat/resume` | Resume sau interrupt: `{session_id, resume: "approve" \| "reject"}` (đã có trong `src/api/routes.py`) |

`parsed_leave` = `{leave_type, date_from, date_to, working_days, reason, urgent}`. `working_days` do code tính, không do LLM (code hiện tại mới trừ thứ Bảy và Chủ nhật, **chưa trừ ngày lễ**).

### Ca nghỉ
| Method | Path | Vai trò | Mô tả |
|---|---|---|---|
| POST | `/cases` | teacher | Tạo `draft` từ `parsed_leave` (`leave_type`, `date_from`, `date_to`, `reason`, `urgent`); `201`, `version` = 1. Khoảng ngày không có ngày làm việc nào: `400` |
| GET | `/cases` | mọi vai trò | Danh sách ca được phép xem, mới nhất trước; lọc `state`, `from`, `to` (ca còn chạm vào khoảng). Giáo viên thấy đơn của mình và đơn có đề nghị dạy thay gửi cho mình; tổ trưởng thấy đơn cùng tổ; giáo vụ, hiệu trưởng, admin thấy cả trường. Chưa có lọc `department` |
| GET | `/cases/{id}` | theo quyền xem | Chi tiết: đơn, `approval_steps`, `substitutes` (các đề nghị dạy thay), `impact` (hiện `null`), `citations` (hiện `[]`) |
| PATCH | `/cases/{id}` | teacher (người tạo) | Sửa khi `draft` hoặc `changes_requested` (không đổi trạng thái); body có `version` và các trường cần sửa |
| POST | `/cases/{id}/submit` | teacher (người tạo) | Gửi duyệt hoặc gửi lại sau khi sửa (hành động rủi ro số 1, cần người bấm); body `{version}`. Ca được **định tuyến ngay**: `L1_review`, hoặc `urgent_review` khi đơn đột xuất; gửi lại từ `changes_requested` định tuyến lại từ cấp 1 |
| DELETE | `/cases/{id}` | teacher (người tạo) | Hủy ca (header `If-Match: <version>`), ca sang `cancelled`. Chỉ trước khi duyệt xong; sau đó `409` (cần cả hai bên, PRD §5, chưa hỗ trợ). Người duyệt không dùng DELETE mà dùng `reject` |

### Duyệt (HITL) — US-003, US-004
| Method | Path | Vai trò | Mô tả |
|---|---|---|---|
| POST | `/cases/{id}/decision` | dept_head, principal | `{action: "approve" \| "reject" \| "request_changes", note, version}`. Cấp tự suy ra từ trạng thái hiện tại; vai trò phải đúng cấp đang chờ (sai cấp: `403`), không tự duyệt đơn của mình. `note` bắt buộc khi `request_changes`. Tổ trưởng chỉ duyệt được đơn cùng tổ (đơn tổ khác: `404`) |

### Dạy thay — US-002, US-006
| Method | Path | Vai trò | Mô tả |
|---|---|---|---|
| GET | `/cases/{id}/substitutes` | registrar | Các đề nghị dạy thay hiện có của ca (`id`, `teacher_id`, `rank`, `reason`, `violations[]`, `status`). **Chưa có xếp hạng**: chưa trả 2–3 đề xuất kèm lịch người thay; chỗ nối thuật toán ở `src/services/substitutes.py` |
| POST | `/cases/{id}/assignment` | registrar | Chốt người thay `{teacher_id, version}`. Chỉ khi ca ở `awaiting_substitute`. `teacher_id` phải là người dùng cùng tenant, vai trò giáo viên, không phải người xin nghỉ (sai: `400` với `fields: ["teacher_id"]`). Tạo đề nghị `proposed` (đề nghị `proposed` cũ thành `expired`), `version` tăng, ca **vẫn ở `awaiting_substitute`** chờ người đó phản hồi |
| POST | `/cases/{id}/substitute-response` | teacher được đề nghị | `{action: "accept" \| "decline", version}`. `accept`: đề nghị `accepted`, ca sang `completed`. `decline`: đề nghị `declined`, ca **giữ `awaiting_substitute`** để giáo vụ chốt lại; **chưa tự chuyển người kế tiếp**. Giáo viên không liên quan thấy `404`; người xin nghỉ hoặc người từng được đề nghị nhưng không còn đề nghị đang chờ: `403`; chưa có đề nghị nào: `409` |

### Thông báo và audit — US-009
| Method | Path | Mô tả |
|---|---|---|
| GET | `/notifications` | Thông báo in-app của người dùng, lọc `unread` |
| POST | `/notifications/{id}/read` | Đánh dấu đã đọc |
| GET | `/cases/{id}/audit` | Audit trail của ca (chỉ đọc), theo thứ tự thời gian: `id`, `action` (`case.create`, `case.update`, `case.submit`, `case.approve`, `case.reject`, `case.request_changes`, `case.cancel`, `case.assign`, `case.substitute_accept`, `case.substitute_decline`), `actor_id`, `tool_result` (`from`, `to`, `version`, ...), `pack_version`, `at` |

### Quản trị và số liệu
| Method | Path | Vai trò | Mô tả |
|---|---|---|---|
| GET | `/balances/me` | teacher | Số dư phép theo loại nghỉ |
| GET | `/packs/current` | admin | Pack đang dùng |
| PUT | `/packs/current` | admin | Nạp pack mới, xác thực schema trước khi áp dụng |
| GET | `/health` | không | Kiểm tra sống |

## Ma trận quyền (tóm tắt)
| Endpoint | teacher | registrar | dept_head | principal | admin |
|---|---|---|---|---|---|
| `/chat`, `POST /cases`, `/submit`, `PATCH`, `DELETE /cases/{id}` | có (người tạo đơn) | không | không | không | không |
| `/decision` | không | không | có (cấp 1, cùng tổ) | có (cấp 2) | không |
| `/substitutes`, `/assignment` | không | có | không | không | không |
| `/substitute-response` | có (người được đề nghị) | không | không | không | không |
| `GET /cases`, `GET /cases/{id}`, `/audit` | đơn của mình hoặc có đề nghị dạy thay gửi cho mình | cả trường | đơn cùng tổ | cả trường | cả trường |
| `/packs/current` | không | không | không | không | có |

## Ví dụ (response thật)
Lấy từ server chạy trên PostgreSQL với tài khoản seed dev (`scripts/seed_dev_users.py`, mật khẩu dev công khai trong repo, không dùng cho production). `id` và thời điểm là giá trị thật của lần chạy; `access_token` rút gọn; ở ví dụ `substitute-response` phần `approval_steps` được thay bằng chú thích.

### POST /auth/login
Request: `{"email": "teacher@demo.vn", "password": "dev-only-password"}`. Response `200`:
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5...",
  "user": {
    "id": "u-teacher",
    "tenant_id": "demo-school",
    "email": "teacher@demo.vn",
    "name": "Giáo viên Mẫu (Toán)",
    "role": "teacher",
    "teacher_id": "t-001",
    "department": "Toán"
  }
}
```

### GET /me
Người dùng hiện tại (tổ trưởng tổ Toán). `department` null với vai trò không thuộc tổ.
```json
{
  "id": "u-dept-head",
  "tenant_id": "demo-school",
  "email": "dept_head@demo.vn",
  "name": "Tổ trưởng Toán",
  "role": "dept_head",
  "teacher_id": null,
  "department": "Toán"
}
```

### POST /cases (teacher) — `201`
Request:
```json
{
  "leave_type": "annual",
  "date_from": "2026-11-23",
  "date_to": "2026-11-27",
  "reason": "Việc gia đình",
  "urgent": false
}
```
Response (`working_days` do code tính, T2-T6, chưa trừ ngày lễ):
```json
{
  "id": "fb2f4fa7d50c4ae8bcb3ddad6f4b93f4",
  "tenant_id": "demo-school",
  "requester_id": "u-teacher",
  "leave_type": "annual",
  "date_from": "2026-11-23",
  "date_to": "2026-11-27",
  "working_days": 5,
  "reason": "Việc gia đình",
  "urgent": false,
  "state": "draft",
  "version": 1,
  "created_at": "2026-11-17T09:29:37.132257Z"
}
```

### POST /cases/{id}/submit (teacher)
Request `{"version": 1}`. Ca được định tuyến ngay (5 ngày làm việc, tổ trưởng duyệt trước):
```json
{
  "id": "fb2f4fa7d50c4ae8bcb3ddad6f4b93f4",
  "tenant_id": "demo-school",
  "requester_id": "u-teacher",
  "leave_type": "annual",
  "date_from": "2026-11-23",
  "date_to": "2026-11-27",
  "working_days": 5,
  "reason": "Việc gia đình",
  "urgent": false,
  "state": "L1_review",
  "version": 2,
  "created_at": "2026-11-17T09:29:37.132257Z"
}
```

### POST /cases/{id}/decision (dept_head, principal)
Request:
```json
{
  "action": "approve",
  "note": "Đồng ý",
  "version": 2
}
```
Response: ca sang cấp 2 vì vượt ngưỡng 3 ngày, `version` tăng 1:
```json
{
  "id": "fb2f4fa7d50c4ae8bcb3ddad6f4b93f4",
  "tenant_id": "demo-school",
  "requester_id": "u-teacher",
  "leave_type": "annual",
  "date_from": "2026-11-23",
  "date_to": "2026-11-27",
  "working_days": 5,
  "reason": "Việc gia đình",
  "urgent": false,
  "state": "L2_review",
  "version": 3,
  "created_at": "2026-11-17T09:29:37.132257Z"
}
```

### POST /cases/{id}/assignment (registrar)
Request (ca đang `awaiting_substitute`, `version` 4):
```json
{
  "teacher_id": "u-teacher2",
  "version": 4
}
```
Response `200` (hình dạng giống `GET /cases/{id}`): ca vẫn `awaiting_substitute`, có một đề nghị `proposed`, `impact` và `citations` chưa có:
```json
{
  "id": "fb2f4fa7d50c4ae8bcb3ddad6f4b93f4",
  "tenant_id": "demo-school",
  "requester_id": "u-teacher",
  "leave_type": "annual",
  "date_from": "2026-11-23",
  "date_to": "2026-11-27",
  "working_days": 5,
  "reason": "Việc gia đình",
  "urgent": false,
  "state": "awaiting_substitute",
  "version": 5,
  "created_at": "2026-11-17T09:29:37.132257Z",
  "approval_steps": [
    {
      "level": 1,
      "approver_id": "u-dept-head",
      "decision": "approve",
      "note": "Đồng ý",
      "decided_at": "2026-11-17T09:29:37.197281Z"
    },
    {
      "level": 2,
      "approver_id": "u-principal",
      "decision": "approve",
      "note": null,
      "decided_at": "2026-11-17T09:29:37.226028Z"
    }
  ],
  "substitutes": [
    {
      "id": "fd87a41ddc844ec79504a67f4b7bbee3",
      "case_id": "fb2f4fa7d50c4ae8bcb3ddad6f4b93f4",
      "teacher_id": "u-teacher2",
      "rank": 1,
      "reason": null,
      "violations": [],
      "status": "proposed",
      "created_at": "2026-11-17T09:29:37.247985Z"
    }
  ],
  "impact": null,
  "citations": []
}
```

### POST /cases/{id}/substitute-response (giáo viên được đề nghị)
Request: `{"action": "accept", "version": 7}` (hoặc `"decline"`). Response cùng hình dạng như trên; sau khi một người từ chối và giáo vụ chốt người khác (rank 2) rồi người đó chấp nhận:
```json
{
  "id": "fb2f4fa7d50c4ae8bcb3ddad6f4b93f4",
  "tenant_id": "demo-school",
  "requester_id": "u-teacher",
  "leave_type": "annual",
  "date_from": "2026-11-23",
  "date_to": "2026-11-27",
  "working_days": 5,
  "reason": "Việc gia đình",
  "urgent": false,
  "state": "completed",
  "version": 8,
  "created_at": "2026-11-17T09:29:37.132257Z",
  "approval_steps": "... (như ở trên, 2 bước) ...",
  "substitutes": [
    {
      "id": "fd87a41ddc844ec79504a67f4b7bbee3",
      "case_id": "fb2f4fa7d50c4ae8bcb3ddad6f4b93f4",
      "teacher_id": "u-teacher2",
      "rank": 1,
      "reason": null,
      "violations": [],
      "status": "declined",
      "created_at": "2026-11-17T09:29:37.247985Z"
    },
    {
      "id": "41126e69951147899bf8f2dcf05c6c3d",
      "case_id": "fb2f4fa7d50c4ae8bcb3ddad6f4b93f4",
      "teacher_id": "u-teacher-van",
      "rank": 2,
      "reason": null,
      "violations": [],
      "status": "accepted",
      "created_at": "2026-11-17T09:29:37.296398Z"
    }
  ],
  "impact": null,
  "citations": []
}
```

### DELETE /cases/{id} (teacher) — header `If-Match: 3`
Response `200`: ca sang `cancelled`, `version` tăng.
```json
{
  "id": "c9155b7538be46a18aa17bdb5b2a97b9",
  "tenant_id": "demo-school",
  "requester_id": "u-teacher",
  "leave_type": "annual",
  "date_from": "2026-11-23",
  "date_to": "2026-11-24",
  "working_days": 2,
  "reason": "Việc gia đình",
  "urgent": false,
  "state": "cancelled",
  "version": 4,
  "created_at": "2026-11-17T09:29:37.361914Z"
}
```

### GET /cases/{id}/audit
Hai dòng đầu của một ca (`tool_result.version` là `version` sau khi ghi):
```json
[
  {
    "id": 2,
    "action": "case.submit",
    "actor_id": "u-teacher",
    "tool_result": {
      "from": "draft",
      "to": "L1_review",
      "version": 2,
      "via": [
        "submitted"
      ]
    },
    "pack_version": 1,
    "at": "2026-11-17T09:29:37.154831Z"
  },
  {
    "id": 3,
    "action": "case.approve",
    "actor_id": "u-dept-head",
    "tool_result": {
      "from": "L1_review",
      "to": "L2_review",
      "version": 3,
      "level": 1,
      "note": "Đồng ý"
    },
    "pack_version": 1,
    "at": "2026-11-17T09:29:37.198669Z"
  }
]
```

### Lỗi
Lệch `version` (`409`):
```json
{
  "error": {
    "code": "version_conflict",
    "message": "Phiên bản đã đổi (hiện tại 3, bạn gửi 2); tải lại rồi thử lại"
  }
}
```
Sai vai trò cho cấp đang chờ (`403`):
```json
{
  "error": {
    "code": "forbidden",
    "message": "Cấp 2 do vai trò 'principal' duyệt, không phải 'dept_head'"
  }
}
```
Ca ngoài phạm vi xem, ví dụ tổ trưởng tổ khác (`404`):
```json
{
  "error": {
    "code": "not_found",
    "message": "Không tìm thấy ca nghỉ"
  }
}
```

## Chưa làm (đến thời điểm đồng bộ này)
- `impact` và `citations`: `GET /cases/{id}` trả `impact: null`, `citations: []`.
- Xếp hạng người dạy thay: `GET /cases/{id}/substitutes` chỉ trả các đề nghị đã có (giáo vụ chốt tay qua `assignment`); chưa có đề xuất 2-3 người kèm `reason` và `violations[]`.
- Người thay từ chối thì **chưa tự chuyển người kế tiếp**: ca giữ `awaiting_substitute` để giáo vụ chốt lại. Chưa có hết đề xuất, quá hạn, nhắc lại sau 24 giờ.
- Hủy ca sau khi duyệt xong: trả `409` (cần cả người tạo và người duyệt, PRD §5).
- Số ngày làm việc chưa trừ ngày lễ (chưa có bảng `Holiday`).
- Lọc `department` ở `GET /cases`. Chưa có `/notifications`, `/balances/me`, `/packs/current`; `/chat` và `/chat/resume` chưa gắn xác thực.

## Việc chưa chốt
- Có cần WebSocket hoặc SSE để đẩy tiến độ xử lý không, hay hỏi lại định kỳ? Đề xuất: hỏi lại mỗi 2 giây ở MVP.
- Nhắc lại sau 24 giờ (S-06) do job nền hay do client? Đề xuất: job nền dùng Redis.
- S-08 (điều chỉnh TKB) cần endpoint riêng; chốt sau G0.
