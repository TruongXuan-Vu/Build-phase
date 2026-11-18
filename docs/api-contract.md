# API contract (REST)

**Mã việc:** T-003   **Trạng thái:** DRAFT, chờ cả nhóm review   **Nguồn:** `docs/prd.md` §4–§6, `docs/ontology.md`

Backend và frontend dùng contract này làm chuẩn để làm song song. Khi code đã có, Swagger UI (`/docs`) là nguồn chính thức; file này chỉ chốt hình dạng ban đầu. Khi đổi API, sửa file này trong cùng PR.

**Đã đồng bộ với code theo Quy trình v2** (nhánh `feature/case-fsm`): Xác thực, Ca nghỉ, Duyệt, Bố trí người thay, Ủy quyền và `audit` mô tả đúng những gì server đang làm, kèm ví dụ response thật ở cuối file. Quy trình v2 là ý kiến của thành viên nhóm, đã được xác nhận, **chưa kiểm chứng với trường**. Khi file này và code khác nhau thì theo code.

## Quy ước chung
- Tiền tố `/api/v1`, JSON UTF-8, thời gian ISO 8601, ngày `YYYY-MM-DD`.
- Xác thực: `Authorization: Bearer <JWT>`. JWT chứa `user_id`, `tenant_id`, `role`.
- Mọi truy vấn tự lọc theo `tenant_id` trong JWT; client không gửi `tenant_id`.
- Ca ngoài phạm vi xem (khác tenant, khác tổ với tổ trưởng, khác cơ sở không được ủy quyền với BGH, đơn của người khác với giáo viên) trả `404`, không lộ việc ca có tồn tại. Ngoại lệ: BGH từng được ủy quyền cho cơ sở của ca nay hết hạn hoặc bị thu hồi nhận `403` nêu rõ lý do.
- Mọi thao tác ghi thành công trên ca trả về ca mới (có `version` mới); các thao tác sau khi duyệt xong (`assignment`, `report-done`, `exemption`, `exemption/resolve`, `makeup`) trả cả `approval_steps` và `substitutes` như `GET /cases/{id}`.
- **Mọi** hành động ghi trên `Case` (`PATCH`, `submit`, `decision`, `assignment`, `report-done`, `exemption`, `exemption/resolve`, `makeup`, `DELETE`) gửi kèm `version` (khóa lạc quan): trong body với POST/PATCH, và trong header `If-Match` với DELETE. Lệch `version` thì trả `409 version_conflict`. Mỗi lần ghi thành công tăng `version` và trả về giá trị mới.
- Chạy lâu (5–20 giây): trả `202` kèm `job_id`, client hỏi lại hoặc nhận qua `/cases/{id}`.

## Định dạng lỗi
```json
{ "error": { "code": "validation_failed", "message": "Thiếu trường date_from", "fields": ["date_from"] } }
```

| HTTP | `code` | Khi nào |
|---|---|---|
| 400 | `validation_failed` | Thiếu hoặc sai trường |
| 401 | `unauthenticated` | Chưa đăng nhập hoặc token hết hạn |
| 403 | `forbidden` | Sai vai trò (route), hiệu trưởng cố tạo/gửi đơn, tổ trưởng cố duyệt, BGH từng được ủy quyền cho cơ sở của đơn nhưng nay hết hạn hoặc bị thu hồi, đơn của BGH mà người duyệt không phải hiệu trưởng, tự duyệt hoặc tự bố trí đơn của mình, không phải người tạo đơn khi sửa/gửi/hủy, không phải người thay được bố trí, hoặc token lệch tenant |
| 404 | `not_found` | Không có ca hoặc không được xem (khác tenant, khác tổ, BGH chưa được ủy quyền cho cơ sở của ca, đơn của người khác) |
| 409 | `version_conflict` / `invalid_transition` | Lệch `version` (kể cả người duyệt thứ hai khi đã có người duyệt trước), hoặc chuyển trạng thái không hợp lệ (kể cả sửa ca không còn ở `draft`/`changes_requested`, hủy ca đã duyệt xong, thao tác sai trạng thái) |
| 422 | `citation_unverified` | Verifier chặn trích dẫn không khớp |
| 503 | `llm_unavailable` | Hết quota và model dự phòng cũng lỗi; ca không mất |

## Endpoint

### Xác thực
| Method | Path | Mô tả |
|---|---|---|
| POST | `/auth/login` | Nhận `{email, password}`, trả `{access_token, user}`. `user` gồm `id`, `tenant_id`, `email`, `name`, `role`, `teacher_id`, `department`, `campus_id`. Sai email hoặc mật khẩu: `401` cùng một thông điệp |
| GET | `/me` | Thông tin người dùng và vai trò (cùng các trường như `user` ở trên, gồm `department`, `campus_id`) |

### Chat tạo đơn (giáo viên) — US-001
| Method | Path | Mô tả |
|---|---|---|
| POST | `/chat` | Gửi `{session_id, message}`. Trả `{response, parsed_leave?, citations[], balance?, missing_fields[], session_id}`. Thiếu trường thì `missing_fields` không rỗng và `response` là câu hỏi lại |
| POST | `/chat/resume` | Resume sau interrupt: `{session_id, resume: "approve" \| "reject"}` (đã có trong `src/api/routes.py`) |

`parsed_leave` = `{leave_type, date_from, date_to, working_days, reason, urgent}`. `working_days` do code tính, không do LLM (code hiện tại mới trừ thứ Bảy và Chủ nhật, **chưa trừ ngày lễ**); chỉ để hiển thị, **không** dùng để định tuyến duyệt. `/chat` và `/chat/resume` hiện chưa gắn xác thực.

### Ca nghỉ
Người tạo đơn là `teacher`, `dept_head` hoặc `bgh` (như nhau). `principal` (hiệu trưởng) **không tạo hay gửi đơn** (xin nghỉ ngoài hệ thống): `403` nêu rõ.

| Method | Path | Vai trò | Mô tả |
|---|---|---|---|
| POST | `/cases` | teacher, dept_head, bgh | Tạo `draft` từ `parsed_leave` (`leave_type`, `date_from`, `date_to`, `reason`, `urgent`); `201`, `version` = 1; lưu `campus_id` của người tạo. Khoảng ngày không có ngày làm việc nào: `400` |
| GET | `/cases` | mọi vai trò | Danh sách ca được phép xem, mới nhất trước; lọc `state`, `from`, `to` (ca còn chạm vào khoảng). Mỗi người thấy đơn của mình và ca mình được bố trí dạy thay; tổ trưởng thêm đơn cùng tổ; BGH thêm ca của các cơ sở đang được ủy quyền hiệu lực; hiệu trưởng và admin thấy cả trường. Chưa có lọc `department`, `campus` |
| GET | `/cases/{id}` | theo quyền xem | Chi tiết: đơn, `approval_steps`, `substitutes` (các lần bố trí người thay), `impact` (hiện `null`), `citations` (hiện `[]`) |
| PATCH | `/cases/{id}` | teacher, dept_head, bgh (người tạo) | Sửa khi `draft` hoặc `changes_requested` (không đổi trạng thái); body có `version` và các trường cần sửa |
| POST | `/cases/{id}/submit` | teacher, dept_head, bgh (người tạo) | Gửi duyệt hoặc gửi lại sau khi sửa (hành động rủi ro số 1, cần người bấm); body `{version}`. Ca vào `awaiting_approval` ngay (một bước duyệt, định tuyến theo cơ sở). Nghỉ đột xuất (`urgent`) không đổi luồng |
| DELETE | `/cases/{id}` | teacher, dept_head, bgh (người tạo) | Hủy ca (header `If-Match: <version>`), ca sang `cancelled`. Chỉ ở `draft`, `changes_requested`, `awaiting_approval`; sau khi duyệt xong `409` (cần cả hai bên, PRD §5, chưa hỗ trợ). Người duyệt không dùng DELETE mà dùng `reject` |

### Duyệt (HITL) — US-003, US-004
Duyệt MỘT bước, định tuyến theo cơ sở của đơn. Không còn cấp 2, không còn ngưỡng số ngày.

| Method | Path | Vai trò | Mô tả |
|---|---|---|---|
| POST | `/cases/{id}/decision` | principal, bgh | `{action: "approve" \| "reject" \| "request_changes", note, version}`. Người duyệt hợp lệ: hiệu trưởng (mọi cơ sở), hoặc BGH có ủy quyền hiệu lực cho `campus_id` của đơn. Một người duyệt là đủ; người đến sau nhận `409`. Đơn của BGH chỉ hiệu trưởng duyệt; không tự duyệt đơn của mình; tổ trưởng nhận `403` ở route. `note` bắt buộc khi `request_changes`. Khi duyệt theo ủy quyền, `acting_for` (hiệu trưởng ủy quyền) được ghi vào audit. Ca vào `awaiting_substitute`, `rejected` hoặc `changes_requested` |

### Ủy quyền duyệt — Quy trình v2
Hiệu trưởng ủy cho một thành viên BGH duyệt đơn của một cơ sở trong khoảng ngày. Hiệu lực khi chưa thu hồi và `valid_from` ≤ hôm nay ≤ `valid_to` (tính cả hai đầu, giờ Việt Nam). Tạo và thu hồi ghi audit (`delegation.create`, `delegation.revoke`). Nhiều ủy quyền hiệu lực chồng nhau cho cùng một cơ sở là hợp lệ: chỉ cần một cái là duyệt được; `acting_for` ghi hiệu trưởng của ủy quyền bắt đầu sớm nhất (trùng ngày bắt đầu thì theo `id`). Ủy quyền đã hết hạn hoặc bị thu hồi không chặn ủy quyền mới.

| Method | Path | Vai trò | Mô tả |
|---|---|---|---|
| POST | `/delegations` | principal | `{delegate_id, campus_id, valid_from, valid_to}`; `201`. `delegate_id` phải là người dùng cùng tenant có vai trò `bgh`, `campus_id` thuộc tenant, `valid_to` ≥ `valid_from` (sai: `400` kèm `fields`) |
| GET | `/delegations` | principal, bgh | Hiệu trưởng xem tất cả ủy quyền của tenant; BGH chỉ xem ủy quyền của mình; lọc `active=true\|false`. Mỗi phần tử có `active` (đang hiệu lực hôm nay) |
| DELETE | `/delegations/{id}` | principal | Thu hồi bằng đặt `revoked_at` (không xóa dòng); có hiệu lực ngay. Thu hồi lần hai: `409` |

### Bố trí người thay, xin miễn, dạy bù — US-002, US-006
Sau duyệt ca vào `awaiting_substitute`. **Người điều phối** là tổ trưởng (đơn cùng tổ với người xin nghỉ), hiệu trưởng, hoặc BGH có ủy quyền hiệu lực cho cơ sở của đơn; người xin nghỉ không tự xử lý đơn của mình. **Người thay không được từ chối tùy ý**: chỉ báo hoàn thành hoặc gửi lý do chính đáng để xin miễn/đổi (không còn `substitute-response`).

| Method | Path | Vai trò | Mô tả |
|---|---|---|---|
| GET | `/cases/{id}/substitutes` | dept_head, principal, bgh | Các lần bố trí người thay của ca (`id`, `teacher_id`, `rank`, `reason`, `violations[]`, `status`, `exemption_reason`). **Chưa có xếp hạng**: chưa trả 2–3 đề xuất kèm lịch người thay (khi làm: lọc điều kiện cứng trước rồi mới xếp hạng, tiêu chí và trọng số bổ sung sau; chỉ gợi ý, người điều phối quyết định); chỗ nối thuật toán ở `src/services/substitutes.py` |
| POST | `/cases/{id}/assignment` | dept_head, principal, bgh | Bố trí người thay `{teacher_id, version}`; chỉ khi ca ở `awaiting_substitute`. `teacher_id` phải là người dùng cùng tenant, vai trò `teacher` hoặc `dept_head`, không phải người xin nghỉ (sai: `400`, `fields: ["teacher_id"]`). Ca sang `substitute_assigned`, bản ghi `status: assigned` |
| POST | `/cases/{id}/report-done` | người thay được bố trí; hoặc người điều phối khi ca ở `makeup_pending` | `{version}`. `substitute_assigned` → `completed` (người thay báo xong, bản ghi `done`); `makeup_pending` → `completed` (người điều phối xác nhận đã dạy bù). Người khác: `403` (người không liên quan không thấy ca: `404`) |
| POST | `/cases/{id}/exemption` | người thay được bố trí | `{reason, version}` (`reason` bắt buộc). `substitute_assigned` → `exemption_requested`, bản ghi `status: exemption_requested` kèm `exemption_reason` |
| POST | `/cases/{id}/exemption/resolve` | dept_head, principal, bgh | `{option: "keep" \| "replace" \| "makeup", teacher_id?, note?, version}`. `keep` giữ phân công; `replace` chọn giáo viên khác (bắt buộc `teacher_id`, khác người hiện tại, bản ghi cũ thành `released`); cả hai về `substitute_assigned`. `makeup` xếp dạy bù: sang `makeup_pending` (bản ghi cũ `released`) |
| POST | `/cases/{id}/makeup` | dept_head, principal, bgh | `{note?, makeup_date?, version}`. Không tìm được người thay: `awaiting_substitute` → `makeup_pending`. `note` và `makeup_date` được ghi vào audit |

### Thông báo và audit — US-009
| Method | Path | Mô tả |
|---|---|---|
| GET | `/notifications` | Thông báo in-app của người dùng, lọc `unread`. **Chưa làm** |
| POST | `/notifications/{id}/read` | Đánh dấu đã đọc. **Chưa làm** |
| GET | `/cases/{id}/audit` | Audit trail của ca (chỉ đọc), theo thứ tự thời gian: `id`, `action` (`case.create`, `case.update`, `case.submit`, `case.approve`, `case.reject`, `case.request_changes`, `case.cancel`, `case.assign`, `case.report_done`, `case.request_exemption`, `case.resolve_exemption`, `case.schedule_makeup`), `actor_id`, `tool_result` (`from`, `to`, `version`, `acting_for?`, ...), `pack_version`, `at` |

### Quản trị và số liệu
| Method | Path | Vai trò | Mô tả |
|---|---|---|---|
| GET | `/balances/me` | teacher | Số dư phép theo loại nghỉ |
| GET | `/packs/current` | admin | Pack đang dùng |
| PUT | `/packs/current` | admin | Nạp pack mới, xác thực schema trước khi áp dụng |
| GET | `/health` | không | Kiểm tra sống |

## Ma trận quyền (tóm tắt)
| Endpoint | teacher | dept_head | bgh | principal | admin |
|---|---|---|---|---|---|
| `/chat`, `POST /cases`, `/submit`, `PATCH`, `DELETE /cases/{id}` | có (người tạo) | có (người tạo) | có (người tạo) | **không** (xin nghỉ ngoài hệ thống) | không |
| `/decision` | không | **không** | có, nếu có ủy quyền hiệu lực cho cơ sở của đơn (không áp dụng đơn của BGH) | có (mọi cơ sở, kể cả đơn của BGH) | không |
| `/assignment`, `/exemption/resolve`, `/makeup`, `/substitutes` | không | có (đơn cùng tổ) | có, nếu có ủy quyền hiệu lực cho cơ sở | có | không |
| `/report-done` | có (người thay được bố trí) | có (người thay, hoặc điều phối khi `makeup_pending`) | có (điều phối khi `makeup_pending`) | có (điều phối khi `makeup_pending`) | không |
| `/exemption` | có (người thay được bố trí) | có (người thay được bố trí) | không | không | không |
| `POST`/`DELETE /delegations` | không | không | không | có | không |
| `GET /delegations` | không | không | có (của mình) | có (tất cả) | không |
| `GET /cases`, `GET /cases/{id}`, `/audit` | đơn của mình; ca được bố trí | như teacher, cộng đơn cùng tổ | như teacher, cộng cơ sở được ủy quyền hiệu lực | cả trường | cả trường |
| `/packs/current` | không | không | không | không | có |

## Ví dụ (response thật)
Lấy từ server chạy trên PostgreSQL với tài khoản seed dev (`scripts/seed_dev_users.py`: 2 cơ sở, hiệu trưởng, BGH có ủy quyền cho cơ sở A, tổ trưởng, giáo viên; mật khẩu dev công khai trong repo, không dùng cho production). `id` và thời điểm là giá trị thật của lần chạy; `access_token` rút gọn; vài khối `approval_steps` dài được thay bằng chú thích.

### POST /auth/login
Request: `{"email": "teacher@demo.vn", "password": "dev-only-password"}`. Response `200`:
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5...",
  "user": {
    "id": "u-teacher",
    "tenant_id": "demo-school",
    "email": "teacher@demo.vn",
    "name": "Giáo viên Mẫu (Toán, A)",
    "role": "teacher",
    "teacher_id": "t-001",
    "department": "Toán",
    "campus_id": "campus-a"
  }
}
```

### GET /me
BGH ở cơ sở A:
```json
{
  "id": "u-bgh",
  "tenant_id": "demo-school",
  "email": "bgh@demo.vn",
  "name": "BGH Cơ sở A",
  "role": "bgh",
  "teacher_id": null,
  "department": null,
  "campus_id": "campus-a"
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
Response (`campus_id` lấy từ người tạo; `working_days` chỉ để hiển thị):
```json
{
  "id": "8576a09a9da84e37b5ab0f5631bf9f44",
  "tenant_id": "demo-school",
  "requester_id": "u-teacher",
  "campus_id": "campus-a",
  "leave_type": "annual",
  "date_from": "2026-11-23",
  "date_to": "2026-11-27",
  "working_days": 5,
  "reason": "Việc gia đình",
  "urgent": false,
  "state": "draft",
  "version": 1,
  "created_at": "2026-11-17T10:58:25.545715Z"
}
```

### POST /cases/{id}/submit
Request `{"version": 1}`. Ca vào bước duyệt duy nhất:
```json
{
  "id": "8576a09a9da84e37b5ab0f5631bf9f44",
  "tenant_id": "demo-school",
  "requester_id": "u-teacher",
  "campus_id": "campus-a",
  "leave_type": "annual",
  "date_from": "2026-11-23",
  "date_to": "2026-11-27",
  "working_days": 5,
  "reason": "Việc gia đình",
  "urgent": false,
  "state": "awaiting_approval",
  "version": 2,
  "created_at": "2026-11-17T10:58:25.545715Z"
}
```

### POST /cases/{id}/decision (principal, bgh)
Request:
```json
{
  "action": "approve",
  "note": "Đồng ý",
  "version": 2
}
```
Response: ca sang `awaiting_substitute` (một bước là đủ):
```json
{
  "id": "8576a09a9da84e37b5ab0f5631bf9f44",
  "tenant_id": "demo-school",
  "requester_id": "u-teacher",
  "campus_id": "campus-a",
  "leave_type": "annual",
  "date_from": "2026-11-23",
  "date_to": "2026-11-27",
  "working_days": 5,
  "reason": "Việc gia đình",
  "urgent": false,
  "state": "awaiting_substitute",
  "version": 3,
  "created_at": "2026-11-17T10:58:25.545715Z"
}
```

Duyệt bởi BGH có ủy quyền (response cùng hình dạng) và dòng audit tương ứng, có `acting_for`:
```json
{
  "id": 8,
  "action": "case.approve",
  "actor_id": "u-bgh",
  "tool_result": {
    "from": "awaiting_approval",
    "to": "awaiting_substitute",
    "version": 3,
    "acting_for": "u-principal"
  },
  "pack_version": 1,
  "at": "2026-11-17T10:58:25.688314Z"
}
```

### POST /delegations (principal) — `201`
Request:
```json
{
  "delegate_id": "u-bgh-b",
  "campus_id": "campus-b",
  "valid_from": "2026-11-17",
  "valid_to": "2026-12-17"
}
```
Response:
```json
{
  "id": "ad65c8e30489425288056fd9825af527",
  "tenant_id": "demo-school",
  "principal_id": "u-principal",
  "delegate_id": "u-bgh-b",
  "campus_id": "campus-b",
  "valid_from": "2026-11-17",
  "valid_to": "2026-12-17",
  "revoked_at": null,
  "active": true
}
```

### DELETE /delegations/{id} (principal)
Thu hồi: `revoked_at` có giá trị, `active` thành `false`:
```json
{
  "id": "ad65c8e30489425288056fd9825af527",
  "tenant_id": "demo-school",
  "principal_id": "u-principal",
  "delegate_id": "u-bgh-b",
  "campus_id": "campus-b",
  "valid_from": "2026-11-17",
  "valid_to": "2026-12-17",
  "revoked_at": "2026-11-17T10:58:25.892299Z",
  "active": false
}
```

### POST /cases/{id}/assignment (tổ trưởng cùng tổ, hiệu trưởng, BGH ủy quyền)
Request (ca `awaiting_substitute`, `version` 3):
```json
{
  "teacher_id": "u-teacher2",
  "version": 3
}
```
Response `200` (hình dạng giống `GET /cases/{id}`): ca sang `substitute_assigned`, có một bản ghi `assigned`; `impact` và `citations` chưa có:
```json
{
  "id": "8576a09a9da84e37b5ab0f5631bf9f44",
  "tenant_id": "demo-school",
  "requester_id": "u-teacher",
  "campus_id": "campus-a",
  "leave_type": "annual",
  "date_from": "2026-11-23",
  "date_to": "2026-11-27",
  "working_days": 5,
  "reason": "Việc gia đình",
  "urgent": false,
  "state": "substitute_assigned",
  "version": 4,
  "created_at": "2026-11-17T10:58:25.545715Z",
  "approval_steps": [
    {
      "level": 1,
      "approver_id": "u-principal",
      "decision": "approve",
      "note": "Đồng ý",
      "decided_at": "2026-11-17T10:58:25.591619Z"
    }
  ],
  "substitutes": [
    {
      "id": "e9284a6a148e42c4a2ea4142f589b44d",
      "case_id": "8576a09a9da84e37b5ab0f5631bf9f44",
      "teacher_id": "u-teacher2",
      "rank": 1,
      "reason": null,
      "violations": [],
      "status": "assigned",
      "exemption_reason": null,
      "created_at": "2026-11-17T10:58:25.620178Z"
    }
  ],
  "impact": null,
  "citations": []
}
```

### POST /cases/{id}/report-done (người thay)
Request `{"version": 4}`. Response: ca `completed`, bản ghi `done`:
```json
{
  "id": "8576a09a9da84e37b5ab0f5631bf9f44",
  "tenant_id": "demo-school",
  "requester_id": "u-teacher",
  "campus_id": "campus-a",
  "leave_type": "annual",
  "date_from": "2026-11-23",
  "date_to": "2026-11-27",
  "working_days": 5,
  "reason": "Việc gia đình",
  "urgent": false,
  "state": "completed",
  "version": 5,
  "created_at": "2026-11-17T10:58:25.545715Z",
  "approval_steps": "... (như ở trên, 1 bước) ...",
  "substitutes": [
    {
      "id": "e9284a6a148e42c4a2ea4142f589b44d",
      "case_id": "8576a09a9da84e37b5ab0f5631bf9f44",
      "teacher_id": "u-teacher2",
      "rank": 1,
      "reason": null,
      "violations": [],
      "status": "done",
      "exemption_reason": null,
      "created_at": "2026-11-17T10:58:25.620178Z"
    }
  ],
  "impact": null,
  "citations": []
}
```

### POST /cases/{id}/exemption (người thay xin miễn)
Request:
```json
{
  "reason": "Trùng lịch họp phụ huynh",
  "version": 4
}
```
Response: ca `exemption_requested`:
```json
{
  "id": "1bf2f9813fad489ebea1b4d21b909fe7",
  "tenant_id": "demo-school",
  "requester_id": "u-teacher",
  "campus_id": "campus-a",
  "leave_type": "annual",
  "date_from": "2026-11-23",
  "date_to": "2026-11-24",
  "working_days": 2,
  "reason": "Việc gia đình",
  "urgent": false,
  "state": "exemption_requested",
  "version": 5,
  "created_at": "2026-11-17T10:58:25.714825Z",
  "approval_steps": "... (1 bước duyệt) ...",
  "substitutes": [
    {
      "id": "d478f0ae3f784fb8988cdb5c6586e67e",
      "case_id": "1bf2f9813fad489ebea1b4d21b909fe7",
      "teacher_id": "u-teacher2",
      "rank": 1,
      "reason": null,
      "violations": [],
      "status": "exemption_requested",
      "exemption_reason": "Trùng lịch họp phụ huynh",
      "created_at": "2026-11-17T10:58:25.754065Z"
    }
  ],
  "impact": null,
  "citations": []
}
```

### POST /cases/{id}/exemption/resolve (đổi người)
Request:
```json
{
  "option": "replace",
  "teacher_id": "u-teacher-van",
  "note": "Đổi sang cô Văn",
  "version": 5
}
```
Response: bản ghi cũ `released`, người mới `assigned`, ca về `substitute_assigned`:
```json
{
  "id": "1bf2f9813fad489ebea1b4d21b909fe7",
  "tenant_id": "demo-school",
  "requester_id": "u-teacher",
  "campus_id": "campus-a",
  "leave_type": "annual",
  "date_from": "2026-11-23",
  "date_to": "2026-11-24",
  "working_days": 2,
  "reason": "Việc gia đình",
  "urgent": false,
  "state": "substitute_assigned",
  "version": 6,
  "created_at": "2026-11-17T10:58:25.714825Z",
  "approval_steps": "... (1 bước duyệt) ...",
  "substitutes": [
    {
      "id": "d478f0ae3f784fb8988cdb5c6586e67e",
      "case_id": "1bf2f9813fad489ebea1b4d21b909fe7",
      "teacher_id": "u-teacher2",
      "rank": 1,
      "reason": null,
      "violations": [],
      "status": "released",
      "exemption_reason": "Trùng lịch họp phụ huynh",
      "created_at": "2026-11-17T10:58:25.754065Z"
    },
    {
      "id": "4553a19801994d0f9401da606d38f9fd",
      "case_id": "1bf2f9813fad489ebea1b4d21b909fe7",
      "teacher_id": "u-teacher-van",
      "rank": 2,
      "reason": null,
      "violations": [],
      "status": "assigned",
      "exemption_reason": null,
      "created_at": "2026-11-17T10:58:25.789855Z"
    }
  ],
  "impact": null,
  "citations": []
}
```

### POST /cases/{id}/makeup (không tìm được người thay)
Request:
```json
{
  "note": "Dạy bù sáng thứ Bảy",
  "makeup_date": "2026-12-05",
  "version": 3
}
```
Response: ca `makeup_pending`, chưa có bản ghi bố trí:
```json
{
  "id": "5de1262811224e89bf9b629e9b628719",
  "tenant_id": "demo-school",
  "requester_id": "u-teacher",
  "campus_id": "campus-a",
  "leave_type": "annual",
  "date_from": "2026-11-23",
  "date_to": "2026-11-24",
  "working_days": 2,
  "reason": "Việc gia đình",
  "urgent": false,
  "state": "makeup_pending",
  "version": 4,
  "created_at": "2026-11-17T10:58:25.798286Z",
  "approval_steps": [
    {
      "level": 1,
      "approver_id": "u-principal",
      "decision": "approve",
      "note": null,
      "decided_at": "2026-11-17T10:58:25.822665Z"
    }
  ],
  "substitutes": [],
  "impact": null,
  "citations": []
}
```

### Lỗi
Hiệu trưởng cố tạo đơn (`403`):
```json
{
  "error": {
    "code": "forbidden",
    "message": "Hiệu trưởng xin nghỉ ngoài hệ thống, không tạo hay gửi đơn trong hệ thống"
  }
}
```
Tổ trưởng cố duyệt (`403`):
```json
{
  "error": {
    "code": "forbidden",
    "message": "Tổ trưởng không duyệt đơn; chỉ hiệu trưởng hoặc BGH được ủy quyền"
  }
}
```
BGH có ủy quyền nhưng đã bị thu hồi hoặc hết hạn (`403`):
```json
{
  "error": {
    "code": "forbidden",
    "message": "Ủy quyền cho cơ sở của đơn này đã hết hạn hoặc bị thu hồi"
  }
}
```
Lệch `version` (`409`):
```json
{
  "error": {
    "code": "version_conflict",
    "message": "Phiên bản đã đổi (hiện tại 2, bạn gửi 1); tải lại rồi thử lại"
  }
}
```
Ca ngoài phạm vi xem, ví dụ BGH chưa có ủy quyền cho cơ sở (`404`):
```json
{
  "error": {
    "code": "not_found",
    "message": "Không tìm thấy ca nghỉ"
  }
}
```

## Chưa làm (đến thời điểm đồng bộ này)
- **Thông báo in-app** (`/notifications`): chưa làm; đơn `urgent` chỉ có cờ, chưa có ưu tiên thông báo.
- `impact` và `citations`: `GET /cases/{id}` trả `impact: null`, `citations: []`.
- Xếp hạng người thay: `GET /cases/{id}/substitutes` chỉ trả các lần đã bố trí (người điều phối bố trí tay qua `assignment`); chưa có đề xuất 2–3 người kèm `reason` và `violations[]`.
- Hết đề xuất, quá hạn, nhắc lại sau 24 giờ; đường quay về `submitted`.
- Hủy ca sau khi duyệt xong: trả `409` (cần cả người tạo và người duyệt, PRD §5).
- Số ngày làm việc chưa trừ ngày lễ (chưa có bảng `Holiday`).
- Lọc `department` và `campus` ở `GET /cases`. Chưa có `/balances/me`, `/packs/current`; `/chat` và `/chat/resume` chưa gắn xác thực.
- Hiệu trưởng theo cơ sở: code giả định một hiệu trưởng cấp trường duyệt mọi cơ sở (xem Việc chưa chốt).

## Việc chưa chốt
- **Hiệu trưởng cấp trường hay theo cơ sở?** Đang giả định cấp trường (`principal` không gắn cơ sở, duyệt mọi cơ sở). Nếu mỗi cơ sở có hiệu trưởng riêng thì phải giới hạn phạm vi duyệt theo cơ sở.
- Quy trình v2 (một bước duyệt, ủy quyền BGH theo cơ sở, người thay không được từ chối) cần kiểm chứng với trường; code đọc vai trò từ cấu hình nên đổi tên vai trò không cần sửa code.
- Có cần WebSocket hoặc SSE để đẩy tiến độ xử lý không, hay hỏi lại định kỳ? Đề xuất: hỏi lại mỗi 2 giây ở MVP.
- Nhắc lại sau 24 giờ (S-06) do job nền hay do client? Đề xuất: job nền dùng Redis.
- S-08 (điều chỉnh TKB) cần endpoint riêng; chốt sau G0.
