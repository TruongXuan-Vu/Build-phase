# API contract (REST)

**Mã việc:** T-003   **Trạng thái:** DRAFT, chờ cả nhóm review   **Nguồn:** `docs/prd.md` §4–§6, `docs/ontology.md`

Backend và frontend dùng contract này làm chuẩn để làm song song. Khi code đã có, Swagger UI (`/docs`) là nguồn chính thức; file này chỉ chốt hình dạng ban đầu. Khi đổi API, sửa file này trong cùng PR.

## Quy ước chung
- Tiền tố `/api/v1`, JSON UTF-8, thời gian ISO 8601, ngày `YYYY-MM-DD`.
- Xác thực: `Authorization: Bearer <JWT>`. JWT chứa `user_id`, `tenant_id`, `role`.
- Mọi truy vấn tự lọc theo `tenant_id` trong JWT; client không gửi `tenant_id`.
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
| 403 | `forbidden` | Sai vai trò hoặc sai tenant |
| 404 | `not_found` | Không có ca hoặc không được xem |
| 409 | `version_conflict` / `invalid_transition` | Lệch `version` hoặc chuyển trạng thái không hợp lệ |
| 422 | `citation_unverified` | Verifier chặn trích dẫn không khớp |
| 503 | `llm_unavailable` | Hết quota và model dự phòng cũng lỗi; ca không mất |

## Endpoint

### Xác thực
| Method | Path | Mô tả |
|---|---|---|
| POST | `/auth/login` | Nhận `{email, password}`, trả `{access_token, user}` |
| GET | `/me` | Thông tin người dùng và vai trò |

### Chat tạo đơn (giáo viên) — US-001
| Method | Path | Mô tả |
|---|---|---|
| POST | `/chat` | Gửi `{session_id, message}`. Trả `{response, parsed_leave?, citations[], balance?, missing_fields[], session_id}`. Thiếu trường thì `missing_fields` không rỗng và `response` là câu hỏi lại |
| POST | `/chat/resume` | Resume sau interrupt: `{session_id, resume: "approve" \| "reject"}` (đã có trong `src/api/routes.py`) |

`parsed_leave` = `{leave_type, date_from, date_to, working_days, reason, urgent}`. `working_days` do code tính (có lịch nghỉ lễ), không do LLM.

### Ca nghỉ
| Method | Path | Vai trò | Mô tả |
|---|---|---|---|
| POST | `/cases` | teacher | Tạo `draft` từ `parsed_leave` |
| GET | `/cases` | mọi vai trò | Danh sách ca được phép xem; lọc `state`, `from`, `to`, `department` |
| GET | `/cases/{id}` | theo quyền | Chi tiết: đơn, `impact`, `substitutes`, `approval_steps`, `citations` |
| PATCH | `/cases/{id}` | teacher | Sửa khi `draft` hoặc `changes_requested`; body có `version` |
| POST | `/cases/{id}/submit` | teacher | Gửi duyệt hoặc gửi lại sau khi sửa (hành động rủi ro số 1, cần người bấm); body `{version}` |
| DELETE | `/cases/{id}` | teacher, người duyệt | Hủy ca (header `If-Match: <version>`); sau khi duyệt cần cả hai bên (PRD §5) |

### Duyệt (HITL) — US-003, US-004
| Method | Path | Vai trò | Mô tả |
|---|---|---|---|
| POST | `/cases/{id}/decision` | dept_head, principal | `{action: "approve" \| "reject" \| "request_changes", note, version}`. Cấp tự suy ra từ trạng thái hiện tại |

### Dạy thay — US-002, US-006
| Method | Path | Vai trò | Mô tả |
|---|---|---|---|
| GET | `/cases/{id}/substitutes` | registrar | 2–3 đề xuất kèm `reason`, `violations[]`, lịch người thay |
| POST | `/cases/{id}/assignment` | registrar | Chốt người thay `{teacher_id, version}` |
| POST | `/cases/{id}/substitute-response` | teacher được đề xuất | `{action: "accept" \| "decline", version}`; từ chối thì tự chuyển người kế tiếp |

### Thông báo và audit — US-009
| Method | Path | Mô tả |
|---|---|---|
| GET | `/notifications` | Thông báo in-app của người dùng, lọc `unread` |
| POST | `/notifications/{id}/read` | Đánh dấu đã đọc |
| GET | `/cases/{id}/audit` | Audit trail của ca (chỉ đọc) |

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
| `/chat`, `POST /cases`, `/submit` | có | không | không | không | không |
| `/decision` | không | không | có (cấp 1) | có (cấp 2) | không |
| `/substitutes`, `/assignment` | không | có | không | không | không |
| `/substitute-response` | có (người được đề xuất) | không | không | không | không |
| `/packs/current` | không | không | không | không | có |

## Việc chưa chốt
- Có cần WebSocket hoặc SSE để đẩy tiến độ xử lý không, hay hỏi lại định kỳ? Đề xuất: hỏi lại mỗi 2 giây ở MVP.
- Nhắc lại sau 24 giờ (S-06) do job nền hay do client? Đề xuất: job nền dùng Redis.
- S-08 (điều chỉnh TKB) cần endpoint riêng; chốt sau G0.
