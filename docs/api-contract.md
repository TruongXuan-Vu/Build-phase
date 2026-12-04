# API contract (REST)

**Mã việc:** T-003   **Trạng thái:** DRAFT, chờ cả nhóm review   **Nguồn:** `docs/prd.md` §4–§6, `docs/ontology.md`

Backend và frontend dùng contract này làm chuẩn để làm song song. Khi code đã có, Swagger UI (`/docs`) là nguồn chính thức; file này chỉ chốt hình dạng ban đầu. Khi đổi API, sửa file này trong cùng PR.

**Đã đồng bộ với code theo Quy trình v2** (nhánh `feature/case-fsm`): Xác thực, Ca nghỉ, Duyệt, Bố trí người thay và `audit` mô tả đúng những gì server đang làm, kèm ví dụ response thật ở cuối file. Quy trình v2 đã xác nhận với trường (phỏng vấn 18/11/2026). Khi file này và code khác nhau thì theo code.

## Quy ước chung
- Tiền tố `/api/v1`, JSON UTF-8, thời gian ISO 8601, ngày `YYYY-MM-DD`.
- Xác thực: `Authorization: Bearer <JWT>`. JWT chứa `user_id`, `tenant_id`, `role`, mã cùng giờ bắt đầu của phiên đăng nhập (`sid`, `sst`), và số lần mật khẩu đã đổi tính tới lúc đăng nhập (`pv`).
- Mọi truy vấn tự lọc theo `tenant_id` trong JWT; client không gửi `tenant_id`.
- **Vai trò của route đọc từ domain pack** (`PACK_PATH`, mặc định `packs/truong-thcs.yaml`), tại thời điểm request: tạo/sửa/gửi/hủy đơn = `approval.requester_roles`; `/assignment`, `/exemption/resolve`, `/makeup`, `/substitutes` = `approval.coordinator_roles`; `/decision` và `/cancel-request/decision` = `approver_role` và `co_approver_role`; `/plan`, `/resubmit` = `approval.coordinator_roles`. Tên vai trò trong tài liệu này (`teacher`, `dept_head`, `bgh`, `principal`) là của pack Trường mẫu; đổi tên chỉ cần sửa YAML, tên cũ nhận `403`. Pack thiếu khóa vai trò bắt buộc hoặc sai thì server **không khởi động** (lỗi nêu đường dẫn khóa). Pack không có khối `substitute` (vd `packs/bo07.yaml`) thì `coordinator_roles` rỗng: các route bố trí trả `403` cho mọi người.
- Ca ngoài phạm vi xem (khác tenant, khác tổ với tổ trưởng, đơn của người khác với giáo viên) trả `404`, không lộ việc ca có tồn tại. Ban Giám hiệu (`approver_role`, `co_approver_role`) và admin xem cả trường (một cơ sở).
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
| 401 | `unauthenticated` | Chưa đăng nhập, token hết hạn, phiên đã đăng xuất, hoặc mật khẩu đã đổi sau khi đăng nhập (kể cả `/chat` và `/chat/resume`) |
| 403 | `forbidden` | Sai vai trò (route), hiệu trưởng cố tạo/gửi đơn, tổ trưởng cố duyệt, đơn của BGH mà người duyệt không phải hiệu trưởng, tự duyệt hoặc tự bố trí đơn của mình, không phải người tạo đơn khi sửa/gửi/hủy, không phải người thay được bố trí, hoặc token lệch tenant |
| 404 | `not_found` | Không có ca hoặc không được xem (khác tenant, khác tổ, đơn của người khác); `session_id` của `/chat` hoặc `/chat/resume` không phải thread của chính người gọi (kể cả không tồn tại) |
| 409 | `version_conflict` / `invalid_transition` | Lệch `version` (kể cả người duyệt thứ hai khi đã có người duyệt trước), hoặc chuyển trạng thái không hợp lệ (kể cả sửa ca không còn ở `draft`/`changes_requested`, hủy ca đã duyệt xong, thao tác sai trạng thái) |
| 422 | `citation_unverified` | Verifier chặn trích dẫn không khớp |
| 429 | `too_many_attempts` | Nhập sai mật khẩu quá nhiều lần, xem "Giới hạn dò mật khẩu" |
| 503 | `llm_unavailable` | Hết quota và model dự phòng cũng lỗi; ca không mất |

## Endpoint

### Xác thực
| Method | Path | Mô tả |
|---|---|---|
| POST | `/auth/login` | Nhận `{email, password, role?}`, trả `{access_token, user}`. `user` gồm `id`, `tenant_id`, `email`, `name`, `role` (vai trò ĐANG DÙNG trong phiên), `roles` (`[{role, label}]`, mọi vai trò của người này, vai trò chính trước; người có hơn một vai trò thì màn S0 cho chọn), `teacher_id`, `department`, `campus_id`. Bỏ trống `role` = vai trò chính; gửi vai trò người này không có: `403`. Sai email hoặc mật khẩu: `401` cùng một thông điệp; sai quá nhiều lần: `429` |
| POST | `/auth/change-password` | **Cần Bearer token.** `{current_password, new_password}`: tự đổi mật khẩu, trả như `/auth/login` kèm cookie mới (phiên mới, cùng vai trò đang dùng). Mọi phiên mở trước đó của người này nhận `401`, cả access token và token làm mới. Mật khẩu mới ít nhất 10 ký tự, khác mật khẩu hiện tại, không có quy tắc nào khác. Sai quy tắc hoặc sai mật khẩu hiện tại: `400 validation_failed`, `fields` là `new_password` hoặc `current_password` (không phải `401`, để client không hiểu là hết phiên). Sai mật khẩu hiện tại tính là một lần nhập sai |
| POST | `/auth/switch-role` | **Cần Bearer token.** `{role}`: cấp token mới cho một vai trò khác của chính người này (không nhập lại mật khẩu), trả như `/auth/login`. Vai trò không có: `403`. Vai trò phụ bị gỡ thì token của vai trò đó nhận `401` |
| POST | `/auth/refresh` | **Không cần Bearer token; cần cookie và header `X-Requested-With`.** Giữ đăng nhập qua tải lại trang: `/auth/login` và `/auth/switch-role` đặt thêm cookie httpOnly `p069_refresh` (`Path=/api/v1/auth`, `SameSite` theo `AUTH_COOKIE_SAMESITE`, `Secure` khi production hoặc `SameSite=none`) chứa token làm mới; body của hai endpoint đó không đổi. `/auth/refresh` đọc cookie, trả `{access_token, user}` như `/auth/login` cho đúng vai trò đang dùng và thay cookie bằng token mới (gia hạn `REFRESH_EXPIRE_HOURS`, không quá `REFRESH_MAX_DAYS` kể từ lúc đăng nhập). Không có cookie, cookie hết hạn, phiên đã đăng xuất, tài khoản không còn, hoặc vai trò đã bị gỡ: `401 unauthenticated`. Thiếu header `X-Requested-With`: `403 forbidden` (chống CSRF). Token làm mới không dùng làm Bearer được và ngược lại. Hai tab làm mới cùng lúc bằng một cookie đều được: cookie cũ vẫn dùng được tới khi hết hạn hoặc phiên đăng xuất |
| POST | `/auth/logout` | **Không cần Bearer token; cần header `X-Requested-With`** (thiếu: `403`). Kết thúc phiên đăng nhập của cookie và xóa cookie, trả `204`. Phiên là một lần `/auth/login`; `/auth/refresh` và `/auth/switch-role` cấp token trong cùng phiên. Từ lúc đó mọi token của phiên, gồm access token và các bản bị chép, nhận `401`; phiên khác của cùng người vẫn dùng được. Cookie đã hết hạn vẫn kết thúc được phiên của nó. Không có cookie thì không biết phiên nào, server chỉ trả `204`. Gọi lại nhiều lần vẫn `204`. Server lưu phiên đã đăng xuất ở bảng `revoked_logins` tới hạn tổng của phiên (`REFRESH_MAX_DAYS` kể từ lúc đăng nhập); dòng quá hạn bị xóa ở lần đăng xuất sau. Token phát trước bản có bảng này không có `sid`, nên sau khi nâng cấp mọi người phải đăng nhập lại một lần |
| GET | `/me` | Thông tin người dùng và vai trò (cùng các trường như `user` ở trên, gồm `roles`, `department`, `campus_id`) |

**Giới hạn dò mật khẩu.** Trong 15 phút, 5 lần sai cho cùng một tên đăng nhập từ cùng một địa chỉ, hoặc 20 lần sai cho cùng một tên đăng nhập từ mọi địa chỉ, thì `/auth/login` và `/auth/change-password` trả `429 too_many_attempts` cho tên đó, kể cả khi mật khẩu đúng; `message` ghi còn bao nhiêu phút. Lần bị từ chối không tính thêm. Không giới hạn theo địa chỉ, vì cả trường dùng chung một địa chỉ. Tên đăng nhập không tồn tại trả lời y như tên có thật. Đăng nhập được hoặc tự đổi mật khẩu được thì xóa các lần sai của tên đó ở địa chỉ đó; quản trị cấp lại mật khẩu thì xóa ở mọi địa chỉ. Các lần sai nằm ở bảng `login_failures`, dùng chung cho mọi tiến trình.

### Tài khoản
Chỉ `admin`, trong trường của mình; vai trò khác: `403`.

| Method | Path | Mô tả |
|---|---|---|
| GET | `/accounts` | `[{id, name, role_labels, department, email, last_login_at}]`, mọi tài khoản của trường, xếp theo tên. `email` là tên đăng nhập. `last_login_at` là lần `/auth/login` thành công gần nhất, `null` là chưa đăng nhập |
| POST | `/users/{id}/reset-password` | Máy chủ tạo mật khẩu 12 ký tự không có chữ dễ đọc nhầm và trả `{password}` đúng một lần, chỉ lưu bản băm. Mọi phiên của người đó nhận `401`. Người của trường khác hoặc không có: `404`. Chính mình: `403` (dùng `/auth/change-password`) |

Nhật ký ghi `account.change_password` và `account.reset_password`, `tool_result` là `{user_id, name}` của tài khoản bị đổi; không có mật khẩu hay bản băm.

### Danh bạ trong trường (T-045) — chọn theo tên thay vì gõ id
| Method | Path | Vai trò | Mô tả |
|---|---|---|---|
| GET | `/campuses` | mọi người đăng nhập | `[{id, name}]` của trường mình, xếp theo tên |
| GET | `/users` | principal, bgh, dept_head, admin (người duyệt, người điều phối, quản trị; đọc từ pack) | `[{id, name, role, roles, role_labels, department, campus_id, campus_name}]` (không có email). Lọc `role` (khớp cả vai trò phụ), `q` (tên, không phân biệt dấu và hoa thường), `campus_id`, `department`, `limit` (mặc định 50, tối đa 200). Vai trò khác: `403` |

### Trường và thời khóa biểu (giao diện v2)
Chỉ đọc, mọi người đăng nhập (kể cả `admin`), luôn trong trường của người gọi.

| Method | Path | Mô tả |
|---|---|---|
| GET | `/school` | `{name, now, today, days[], periods[], classes[], leave_types[{code, name}], roles[{code, label}], assistant_enabled}`. `now` là giờ máy chủ `+07:00`; `days` là thứ có dạy (1 = thứ Hai), `classes` và số tiết lấy từ thời khóa biểu còn hiệu lực; `periods` theo giờ chuông mùa của hôm nay: `{period, session: morning \| afternoon, label: "Tiết 1" \| "Chiều · Tiết 1", short: "1" \| "C1", starts_at: "06:45", ends_at: "07:30"}`; `name` là tên trong pack |
| GET | `/timetable?week_of=YYYY-MM-DD&class_id=6A` hoặc `&teacher_id=<users.id>` | Tuần chứa `week_of`: `{week_start, days[{date, holiday}], periods[], slots[], changes[]}`. Phải có đúng một trong `class_id` và `teacher_id`, không thì `400 validation_failed`; lớp hoặc người không thuộc trường: tuần trống. `periods` theo giờ chuông mùa của tuần đó |

- `slots[]` = `{slot_id, date, period, class_id, subject, teacher_id, teacher_name}`: thời khóa biểu gốc có hiệu lực ở từng ngày. Ngày lễ (`days[].holiday` là tên ngày lễ) không có tiết. Một ô có hai giáo viên cho hai dòng.
- `changes[]` = `{case_id, period_id, date, period, class_id, subject, kind, status, absent_teacher_id, absent_teacher_name, teacher_id, teacher_name, label}`. `kind`: `leave` (chưa có ai) \| `substitute` \| `self_study` (lớp tự học, cần dạy bù) \| `makeup` (ô dạy bù đã hẹn giờ, `teacher_id` là người nghỉ). `status`: `pending` (chờ duyệt hoặc chờ bố trí) \| `proposed` (phương án chưa có hiệu lực) \| `committed`. Tiết đã hẹn giờ dạy bù có hai dòng cùng `period_id`. `teacher_name` trống đúng khi `teacher_id` trống. Không có loại nghỉ và lý do.

| Ai thấy `changes` nào | Đơn chờ duyệt | Đã duyệt, tiết chưa có người hoặc bị giữ lại | Tiết đã có người, tự học, dạy bù |
|---|---|---|---|
| Người xin nghỉ | tiết của mình `pending`, không biết ai được dự kiến | `pending` | thấy |
| Người duyệt, tổ trưởng cùng tổ, `admin` (cùng luật `sees_plan` với `GET /cases/{id}`) | `proposed` kèm tên, hoặc `pending` | `proposed` kèm tên (tiết giữ lại có phương án), hoặc `pending` | thấy, kèm "đang xin miễn" |
| Người khác trong trường, kể cả người được dự kiến | không | không | thấy ai dạy lớp đó |

Đơn nháp, cần sửa, bị từ chối hoặc đã hủy không tạo thay đổi nào.

### Chat tạo đơn (giáo viên) — US-001
| Method | Path | Mô tả |
|---|---|---|
| POST | `/chat` | **Cần Bearer token** (thiếu: `401`). Gửi `{message, session_id?, viewing_thread_id?}` (`viewing_thread_id`: luồng đang mở khi nhắn, vd `case:<id>`, để Trợ lý hiểu "ca này"; server kiểm tra quyền xem, không hợp lệ thì bỏ qua); bỏ trống `session_id` thì vào **cuộc trò chuyện duy nhất** của người gọi (không có "phiên mới"; `session_id` lấy từ `GET /assistant/conversation` hoặc response) — trước đây là mở thread mới; có `session_id` thì phải là thread của chính người gọi (do server cấp), nếu không `404 not_found` (không phân biệt thread của người khác với thread không tồn tại; client không tự đặt được id mới). Trả `{response, parsed_leave?, citations[], balance?, missing_fields[], session_id}`. Thiếu trường thì `missing_fields` không rỗng và `response` là câu hỏi lại |
| POST | `/chat/stream` | **Cần Bearer token** (thiếu: `401`). Cùng đầu vào và quy tắc `session_id` với `/chat` nhưng trả `text/event-stream` (header `Cache-Control: no-cache`, `X-Accel-Buffering: no`): `meta`, các `status` (nhãn tiếng Việt, không có tên công cụ), `card` (thẻ dựng từ DB cho đúng người gọi), rồi đúng một trong `done` \| `interrupt` \| `error`. Lỗi trước khi stream bắt đầu (`401`, `404`, `400`) vẫn là HTTP như `/chat`; lỗi giữa chừng là sự kiện `error` chung, không lộ chi tiết. Cứ 15 giây lặng thì có dòng `: keep-alive`. `done` có `citations[]` (đoạn quy chế đã tra: `id`, `source`, `title`, `text`, `verified`, `url`; docs/policy-rag.md). Trợ lý chỉ đọc và soạn nháp (T-015, T-021; tool: `list_my_cases`, `get_case_status`, `list_my_substitute_periods`, `lookup_policy`, `draft_leave_request`, `check_leave_balance` (số dư phép C-03), `count_working_days` (đếm ngày làm việc, nêu ngày lễ đã trừ), `suggest_substitutes` (người điều phối xem gợi ý người thay cho tiết chưa bố trí, cùng quyền như nút; chỉ gợi ý), `get_handover_note` (xem ghi chú bàn giao bài dạy của một tiết, cùng phạm vi xem như thẻ), `read_school_data` (thời khóa biểu của mình, của lớp; danh sách giáo viên: cùng quyền như giao diện)): soạn đơn thì phát thẻ `leave_draft` có nút "Tạo đơn nháp" (`POST /cases`); yêu cầu duyệt, bố trí, hủy thì trả lời là bấm nút trên thẻ. Không có `OPENAI_API_KEY` thì Trợ lý tắt: `done.response` là một câu cố định báo chưa cấu hình. Chi tiết từng sự kiện: `docs/card-schema.md` mục 7. `/chat` JSON vẫn giữ |
| POST | `/chat/resume` | **Cần Bearer token** (thiếu: `401`). Resume sau interrupt: `{session_id, resume: "approve" \| "reject"}`; chỉ chủ của thread, người khác hoặc `session_id` không có: `404 not_found` (đã có trong `src/api/routes.py`). Thread không còn câu hỏi chờ xác nhận (đã trả lời, đã có tin mới thay thế, bấm hai lần, hoặc chưa từng hỏi): `409 nothing_pending` "Không còn việc nào chờ xác nhận", không chạy gì, không ghi gì vào cuộc trò chuyện |
| GET | `/assistant/conversation` | Cuộc trò chuyện liên tục của người gọi: `{session_id, messages[{id, role: user\|assistant\|summary, text, created_at}], memory_count, pending}`; `pending` = `{question, action, resume_path}` khi Trợ lý còn chờ xác nhận (mở lại khung vẫn hiện nút Đồng ý / Không), `null` khi không; hết chờ khi người dùng resume hoặc nhắn tin mới. `pending` đọc từ checkpoint của graph: checkpointer lỗi thì `pending=null` (lịch sử và `memory_count` vẫn trả). Trên Postgres, câu hỏi còn chờ sống qua khởi động lại và thấy được từ mọi tiến trình. `session_id` cố định theo người dùng, không đổi khi khởi động lại. Trao đổi cũ (quá `ASSISTANT_HISTORY_MAX_MESSAGES`=40 tin hoặc cũ hơn `ASSISTANT_HISTORY_MAX_AGE_DAYS`=7 ngày; giữ `ASSISTANT_HISTORY_KEEP_RECENT`=10 tin mới nhất) được tóm tắt vào trí nhớ và thay bằng một tin `summary` "Đã tóm tắt trao đổi trước <ngày>…" |
| GET | `/assistant/memory` | Các điều trợ lý nhớ về người gọi `[{id, text, created_at}]` (nút "Nhớ · N"); tối đa `ASSISTANT_MEMORY_MAX_ITEMS`=30 điều. Trí nhớ được đưa vào ngữ cảnh mỗi lượt chat |
| DELETE | `/assistant/memory/{id}` | Quên một điều: `204`; không có hoặc của người khác: `404` như nhau |
| DELETE | `/assistant/memory` | Quên hết: `{deleted}` |
| POST | `/cases/{id}/handover/draft-file?filename=<tên file>` | Thân request là nội dung file giáo án (`.docx`, `.pdf` có chữ, `.txt`; tối đa 5 MB; không multipart). Trả thẻ `handover_draft` như `/handover/draft`, không ghi gì. `.doc`, ảnh, PDF scan, file hỏng: `400 validation_failed` (`fields: ["file"]`) kèm cách làm |

Xác nhận trước việc báo cho người khác: câu "gửi đơn giúp tôi" (không kèm ngày) làm Trợ lý gọi tool `submit_my_leave` — dừng ở interrupt (`/chat`: `response` là câu hỏi xác nhận và `confirmation: {question, action, resume_path}`, không có tên công cụ hay tham số nội bộ; `/chat/stream`: sự kiện `interrupt` có `question`, `action`: "Gửi đơn tới " + người duyệt theo pack, vd "Gửi đơn tới Hiệu trưởng hoặc Thành viên Ban Giám hiệu"; câu hỏi nêu ai phân công dạy thay: tổ trưởng cùng tổ, hoặc Ban Giám hiệu khi người xin nghỉ là tổ trưởng duy nhất của tổ hay là thành viên Ban Giám hiệu). Chỉ khi `POST /chat/resume` với `approve` đơn mới được gửi (cùng hàm với nút "Gửi duyệt", có `version` chốt lúc hỏi: đơn đổi giữa chừng thì không gửi). Không có đơn nháp / nhiều đơn nháp / vai trò không xin nghỉ: trả lý do, không hỏi. Client hủy stream giữa chừng (nút Dừng): không lưu câu trả lời dở; lượt sau chạy lại từ đầu.

`parsed_leave` = `{leave_type, date_from, date_to, working_days, reason, urgent}`. `working_days` do code tính, không do LLM (trừ thứ Bảy, Chủ nhật và ngày lễ trong `data/holidays_vn.csv`, `src/services/calendar.py`); chỉ để hiển thị, **không** dùng để định tuyến duyệt. `working_days` luôn là số ngày **T2 đến T6** (hiển thị); danh sách tiết của ca (`periods`) thì theo thời khóa biểu thật, nên có tiết thứ Bảy nếu thời khóa biểu có (xem mục "Bố trí theo từng tiết"). Chủ thread (tenant, người dùng) lưu **trong bộ nhớ** cùng vòng đời với checkpointer của graph: khởi động lại server thì `session_id` cũ nhận `404`.

### Luồng và thẻ (khung "Trợ lý") — `docs/card-schema.md`
Chỉ đọc. Hợp đồng đầy đủ ở `docs/card-schema.md`; ví dụ JSON ở `tests/fixtures/cards/`. Agent KHÔNG có tool ghi: mọi thao tác ghi đi qua nút trên thẻ, gọi các endpoint có `version` ở dưới. Thẻ không lưu trong DB mà dựng lại từ trạng thái ca/tiết + vai trò người xem; nút sinh từ dữ liệu, không do LLM viết, nên vẫn bấm được khi LLM lỗi.

| Method | Path | Mô tả |
|---|---|---|
| GET | `/threads` | Luồng ở sidebar của người gọi: `[{id, case_id, delegation_id, title, subtitle, group, unread, urgent, updated_at}]`. `urgent` là cờ nghỉ đột xuất của ca; khi `approval.urgent.pin_to_top` bật, luồng đột xuất trong nhóm `need_action` đứng đầu (C-15). `id` là `case:<id>`; `delegation_id` luôn `null` (đã bỏ ủy quyền 02/12/2026, giữ trường cho hợp đồng cũ); `group` là `need_action` \| `waiting_others` \| `done`. Lọc `?group=` (sai: `400`), `?limit=` (tối đa 200). Xếp theo nhóm rồi lần thay đổi gần nhất; luồng đã xong chỉ hiện 14 ngày |
| GET | `/threads/{id}` | `{thread, cards[]}`. Phạm vi xem giống `GET /cases/{id}` (tenant, vai trò); ngoài phạm vi hoặc không có việc gì với ca: `404` |
| GET | `/cases/{id}/cards` | `cards[]` của ca (cùng nội dung với `GET /threads/case:{id}`). Mỗi thẻ: `id`, `type` (`own_request` \| `pending_approval` \| `period_plan` \| `replan` \| `assigned_to_me` \| `makeup_pending`), `version`, `title`, `subtitle`, `badge {label, tone}`, `blocks[]`, `actions[]`, `stamp`. Mỗi nút: `id`, `label`, `kind`, `method`, `path`, `headers?`, `body_template` (đã có `version`), `inputs[]`, `confirm?`, `disabled_reason` (`null` = bấm được). Nút bấm được thì endpoint thật chấp nhận; nút khóa vẫn được trả về kèm lý do (riêng "Xin miễn" hết lượt thì ẩn). Người xin nghỉ không thấy lý do xin miễn ở bất kỳ thẻ nào |

### Ca nghỉ
Người tạo đơn là `teacher`, `dept_head` hoặc `bgh` (như nhau). `principal` (hiệu trưởng) **không tạo hay gửi đơn** (xin nghỉ ngoài hệ thống): `403` nêu rõ.

| Method | Path | Vai trò | Mô tả |
|---|---|---|---|
| POST | `/cases` | teacher, dept_head, bgh | Tạo `draft` từ `parsed_leave` (`leave_type`, `date_from`, `date_to`, `reason`, `urgent`); `201`, `version` = 1; lưu `campus_id` của người tạo. Khoảng ngày không có ngày làm việc nào: `400` |
| GET | `/cases` | mọi vai trò | Danh sách ca được phép xem, mới nhất trước; lọc `state`, `from`, `to` (ca còn chạm vào khoảng). Mỗi người thấy đơn của mình và ca mình được bố trí dạy thay; tổ trưởng thêm đơn cùng tổ; Ban Giám hiệu (hiệu trưởng, phó hiệu trưởng) và admin thấy cả trường. Chưa có lọc `department`, `campus` |
| GET | `/cases/{id}` | theo quyền xem | Chi tiết: đơn, `approval_steps`, `periods` (các tiết cần dạy thay, sinh khi duyệt), `substitutes` (các lần bố trí người thay, mỗi lần gắn một tiết qua `case_period_id`), `impact` (hiện `null`), `citations` (hiện `[]`) |
| PATCH | `/cases/{id}` | teacher, dept_head, bgh (người tạo) | Sửa khi `draft` hoặc `changes_requested` (không đổi trạng thái); body có `version` và các trường cần sửa |
| POST | `/cases/{id}/submit` | teacher, dept_head, bgh (người tạo) | Gửi duyệt hoặc gửi lại sau khi sửa (hành động rủi ro số 1, cần người bấm); body `{version}`. Ca vào `awaiting_approval` ngay (một bước duyệt, định tuyến theo cơ sở). Nghỉ đột xuất (`urgent`) không đổi luồng |
| DELETE | `/cases/{id}` | teacher, dept_head, bgh (người tạo) | Hủy ca (header `If-Match: <version>`), ca sang `cancelled`. Chỉ ở `draft`, `changes_requested`, `awaiting_approval`; sau khi duyệt xong `409` (cần cả hai bên, PRD §5, chưa hỗ trợ). Người duyệt không dùng DELETE mà dùng `reject` |

### Duyệt (HITL) — US-003, US-004
Duyệt MỘT bước bởi Ban Giám hiệu: hiệu trưởng (`approver_role`) hoặc phó hiệu trưởng (`co_approver_role`), cùng quyền,
KHÔNG có ủy quyền (đã bỏ `/delegations`, gọi vào nhận `404`), một cơ sở. Ai quyết định trước thì người kia nhận `409`
nêu tên người đã quyết định; nếu ca rời chỗ chờ vì giáo viên rút đơn thì `409` nói rút đơn (không nêu quyết định của
vòng trước). Đơn của phó hiệu trưởng chỉ hiệu trưởng duyệt; không tự duyệt; tổ trưởng nhận `403`.

**Nghỉ trùng việc đã nhận.** Duyệt đơn (kể cả duyệt một phần) thì trong cùng giao dịch: tiết dạy thay người đó đang nhận trong ngày nghỉ về `open` ở ca kia, giờ dạy bù đã hẹn trong ngày nghỉ bị bỏ để hẹn lại; nhật ký ca kia ghi `cover.on_leave`, `GET /cover/open-periods` trả `reopened.kind = "on_leave"`. Đơn bị từ chối thì không đổi gì. Trong lúc đơn chờ duyệt, `POST /cover/periods/{id}/confirm` cho tiết trùng ngày trả `409` và `needs_reply` là `false`; `decline` vẫn nhận.

**Gói phương án trước duyệt.** Gửi duyệt sinh các tiết của ca (từ thời khóa biểu, như trước đây sinh lúc duyệt). Khi
đơn chờ duyệt hoặc bị trả lại, tổ trưởng cùng tổ (hoặc BGH điều phối dự phòng) chuẩn bị phương án bằng `POST /cases/{id}/plan`:
mỗi tiết một người dự kiến (bản ghi `substitute_proposals.status = "planned"`). Người dự kiến CHƯA được báo (không thấy
ca, không có thẻ); người xin nghỉ không thấy phương án (chi tiết, nhật ký `case.plan`, `/substitutes` đều lọc). Duyệt:
tiết không bị giữ có phương án hợp lệ thì thành phân công (`assigned`, người thay được báo); tiết bị giữ (`hold`) vẫn
`open`, `held = true`, là việc của tổ trưởng (bố trí hoặc dạy bù như thường, lúc đó người thay mới được báo). Phương án
trùng lịch phát sinh sau khi lập thì không chốt và bị bỏ (thẻ không còn "Dự kiến"), tiết để `open` và audit ghi
`plan_conflicts`. Yêu cầu sửa xóa tiết và phương án (giáo viên có thể đổi ngày); lần gửi sau sinh lại. Từ chối và rút
đơn trước duyệt cũng xóa tiết và phương án. Nhật ký `case.approve` với người không thấy gói (người xin nghỉ, người thay)
bỏ `partial`, `plan_conflicts` và `held` của từng tiết.

| Method | Path | Vai trò | Mô tả |
|---|---|---|---|
| POST | `/cases/{id}/decision` | principal, bgh | `{action: "approve" \| "reject" \| "request_changes" \| "return", note, version, hold?, hold_period_ids?, partial?}`. `note` bắt buộc với `request_changes` và `return`. `return` trả gói cho tổ trưởng (ca `returned`; người xin nghỉ chỉ thấy "Đang được bố trí lại", không thấy lý do). Duyệt một phần: `hold = [{date, period}]` hoặc `hold_period_ids = [id tiết]` (không giữ được mọi tiết; tiết không thuộc ca hoặc lặp: `400`). `partial: true` (nút "duyệt một phần" gửi kèm) mà không có tiết giữ lại: `400` với `fields: ["hold_period_ids"]`, không ngầm duyệt cả gói. Ca vào trạng thái tổng hợp từ các tiết sau khi chốt gói (`awaiting_substitute` nếu còn tiết open, `substitute_assigned` nếu mọi tiết đã có người), `rejected`, `changes_requested` hoặc `returned` |
| POST | `/cases/{id}/plan` | coordinator_roles | Chỉ khi `awaiting_approval` hoặc `returned` (sau duyệt: `409`, dùng `/assignment`). `{version, assignments: [{period_id, teacher_id?, note?}]}` (không có `teacher_id` = bỏ phương án của tiết) hoặc `{version, teacher_id, period_ids?, note?}` (trống = mọi tiết chưa có phương án). Người hợp lệ, không trùng lịch, chọn lệch gợi ý đứng đầu phải có `note` (`400`). Dạy bù chốt sau duyệt. Trạng thái ca không đổi, `version` tăng; audit `case.plan` |
| POST | `/cases/{id}/resubmit` | coordinator_roles | `{version, note?}`: tổ trưởng gửi lại gói đã bị trả; ca về `awaiting_approval` |
| POST | `/cases/{id}/cancel-request` | requester_roles (người tạo) | `{version, reason}`: xin hủy nghỉ khi đơn đã duyệt và chưa có tiết nào dạy xong; là cờ `cancel_requested_at` trên ca, không đổi trạng thái |
| POST | `/cases/{id}/cancel-request/decision` | principal, bgh | `{version, action: "approve" \| "reject", note?}`: đồng ý (ca `cancelled`, người thay được giải phóng) hoặc không. Có tiết dạy xong trong lúc chờ thì `approve` trả `409`, chỉ còn `reject`. Đơn của phó hiệu trưởng chỉ hiệu trưởng quyết định |

`GET /cases/{id}` và `/periods`: mỗi tiết có `held` và `planned_teacher_id`, chỉ khác rỗng với BGH, quản trị và tổ
trưởng cùng tổ. Nút trên thẻ: BGH có `approve`, `approve_partial`, `return`, `request_changes`, `reject` (chờ duyệt) và
`approve_cancel`, `deny_cancel` (có yêu cầu xin hủy); tổ trưởng có thẻ `period_plan` với `plan_save`, `plan_pick` và
`resubmit` (khi bị trả lại, luồng vào `need_action`); người xin nghỉ có `request_cancel` sau duyệt.

### Bố trí người thay, xin miễn, dạy bù THEO TỪNG TIẾT — US-002, US-006
Khi ca được duyệt (cùng giao dịch với `approve`), hệ thống **sinh các tiết cần dạy thay** từ thời khóa biểu của người xin nghỉ: mọi tiết của người đó rơi vào các ngày trong `[date_from, date_to]` khớp thứ (tính cả thứ Bảy, loại Chủ nhật và ngày lễ). Người xin nghỉ **không có thời khóa biểu**, hoặc không có tiết nào rơi vào khoảng nghỉ, thì ca có **MỘT tiết đại diện cả ca** (`slot_id`, `period`, `class_id`, `subject` là `null`, `date` = `date_from`) để luồng cũ vẫn chạy: bố trí một người cho cả ca.

**Người điều phối** là tổ trưởng cùng tổ với người xin nghỉ. Ban Giám hiệu (hiệu trưởng, phó hiệu trưởng) **chỉ điều phối dự phòng**: khi tổ của người xin nghỉ không có tổ trưởng nào khác (không có, hoặc tổ trưởng là người xin nghỉ); ngoài trường hợp đó nhận `403` và nút trên thẻ bị khóa kèm lý do (**đã xác nhận với trường 18/11**, `approval.leadership_backup_only`). Tổ trưởng không duyệt đơn; người xin nghỉ không tự xử lý đơn của mình. **Người thay không được từ chối tùy ý** và chỉ thao tác trên các tiết được bố trí cho chính mình: báo hoàn thành hoặc gửi lý do chính đáng để xin miễn/đổi (không còn `substitute-response`).

**Trạng thái của từng tiết** (`periods[].status`): `open` → `assigned` (bố trí) | `makeup` (xếp dạy bù); `assigned` → `done` (người thay báo xong) | `exemption_requested` (người thay xin miễn, kèm lý do); `exemption_requested` → `assigned` (giữ phân công hoặc đổi người) | `makeup`; `makeup` → `done` (người điều phối xác nhận đã dạy bù).

**Trạng thái của ca** (`state`) được tổng hợp từ các tiết, theo thứ tự ưu tiên: còn tiết `open` → `awaiting_substitute`; có tiết `exemption_requested` → `exemption_requested`; còn tiết `assigned` → `substitute_assigned`; chỉ còn tiết `makeup` (chưa `done`) → `makeup_pending`; mọi tiết `done` → `completed`. Mỗi hành động tăng `version` của ca đúng 1 (kể cả khi `state` không đổi) và ghi đúng một dòng audit cấp ca.

Yêu cầu có nhiều tiết là **nguyên tử**: một tiết sai trạng thái (`409`), sai người (`403`) hay sai dữ liệu (`400`) thì cả yêu cầu thất bại, không tiết nào đổi và không ghi audit. Thứ tự lỗi: `version` lệch (`409`) → ca chưa được duyệt hoặc đã kết thúc (`409`) → tiết sai trạng thái (`409`) → sai người (`403`) → dữ liệu bố trí không hợp lệ (`400`).

| Method | Path | Vai trò | Mô tả |
|---|---|---|---|
| GET | `/cases/{id}/periods` | ai xem được ca | Danh sách tiết: `id`, `case_id`, `date`, `slot_id`, `class_id`, `subject`, `period`, `status`, `makeup_date`, `teacher_id` (người thay hiện tại, `null` nếu chưa bố trí hoặc dạy bù), `proposal_id`, `exemption_reason` (khi đang xin miễn; **`null` với người xin nghỉ**), `exemptions_left` (số lần xin miễn còn lại trong ca của người gọi: chỉ có ở tiết đang do chính người gọi dạy (`assigned` hoặc `exemption_requested`) và khi cấu hình có giới hạn; `null` ở mọi trường hợp khác, UI ẩn nút xin miễn khi bằng 0). Sắp theo ngày rồi số tiết. `GET /cases/{id}` trả cùng danh sách ở `periods` |
| GET | `/cases/{id}/substitutes` | dept_head, principal, bgh | Các lần bố trí người thay của ca (`id`, `case_period_id`, `teacher_id`, `rank`, `reason`, `violations[]`, `status`, `exemption_reason`), sắp theo tiết rồi `rank`; `rank` đếm trong từng tiết. **Chưa có xếp hạng**: chưa trả 2–3 đề xuất kèm lịch người thay (khi làm: lọc điều kiện cứng trước rồi mới xếp hạng, tiêu chí và trọng số bổ sung sau; chỉ gợi ý, người điều phối quyết định); chỗ nối thuật toán ở `src/services/substitutes.py` |
| POST | `/cases/{id}/assignment` | dept_head, principal, bgh | `{version, assignments: [{period_id, teacher_id, note?} \| {period_id, makeup_date?, note?}]}`: mỗi mục bố trí một người thay cho một tiết đang `open`, hoặc (không có `teacher_id`) xếp tiết đó dạy bù. **Bố trí một phần được**; mỗi `period_id` chỉ xuất hiện một lần và phải thuộc ca. **Dạng cũ vẫn dùng được**: `{teacher_id, version}` = bố trí một người cho mọi tiết đang `open`. Người thay phải là người dùng cùng tenant, có một vai trò (chính hoặc phụ) thuộc `approval.substitute_roles` (pack Trường: `teacher`, `dept_head`), không phải người xin nghỉ, **cùng cơ sở với đơn** (pack `substitute.hard_constraints.same_campus`; đơn không có cơ sở thì lấy cơ sở của người xin nghỉ, cả hai đều trống thì không xét và thẻ phương án ghi cảnh báo), và **không trùng lịch, không đang nghỉ** (xem dưới); sai: `400 validation_failed` với `fields: ["teacher_id"]` (dạng cũ, người thay không hợp lệ) hoặc `["assignments"]` (dạng mới, hoặc trùng lịch ở cả hai dạng). Tiết không `open`: `409`. **Chọn lệch gợi ý phải có lý do**: chọn người khác người đứng đầu gợi ý của tiết (cùng engine với thẻ phương án) mà không có `note` (của mục; dạng cũ: `note` ở gốc body, `{teacher_id, note, version}`) hoặc `note` chỉ có khoảng trắng thì `400 validation_failed`, `fields: ["assignments"]` (dạng cũ: `["note"]`), thông điệp tiếng Việt nêu tiết thiếu lý do (ngày dd/mm/yyyy). Chọn đúng người đứng đầu thì không cần; hệ thống đề xuất dạy bù mà chọn một người thay thì cũng cần lý do. Lý do lưu ở `SubstituteProposal.reason` và trong dòng nhật ký (`tool_result.periods[].reason`, `suggested_teacher_id` (hoặc `suggested_makeup: true`)) |
| POST | `/cases/{id}/report-done` | người thay được bố trí; hoặc người điều phối với tiết `makeup` | `{version, period_ids?, makeup_date?}`. `assigned` → `done` (người thay báo xong, bản ghi bố trí thành `done`; **chỉ tiết có ngày ≤ hôm nay giờ Việt Nam**, sớm hơn: `409 invalid_transition` nêu tiết nào) hoặc `makeup` → `done` (người điều phối xác nhận đã dạy bù; **bắt buộc có `makeup_date`**, gửi kèm hoặc đã có sẵn trên tiết, và không sớm hơn ngày của tiết gốc, sai: `400 validation_failed`, `fields: ["makeup_date"]`; gửi kèm thì ghi đè ngày cũ; không bị chặn theo ngày hôm nay). `period_ids` bỏ trống = mọi tiết hợp lệ của người gọi; có `period_ids` thì mọi tiết phải hợp lệ. Mọi tiết `done` thì ca `completed`. Người khác: `403` (người không liên quan không thấy ca: `404`) |
| POST | `/cases/{id}/exemption` | người thay được bố trí | `{reason, version, period_ids?}` (`reason` bắt buộc). Các tiết `assigned` của người gọi (hoặc `period_ids`) chuyển `exemption_requested` kèm `exemption_reason`; **chỉ các tiết đó đổi trạng thái**. Tiết của người khác: `403`; không có tiết nào `assigned`: `409`; **vượt giới hạn số lần xin miễn trong ca** (xem dưới): `409 invalid_transition`, không ghi gì; tiết còn trong hạn trả lời phân công (`respond_by` chưa qua, chưa xác nhận): `409`, phải dùng từ chối (`POST /cover/periods/{id}/decline`) |
| POST | `/cases/{id}/exemption/resolve` | dept_head, principal, bgh | `{option: "keep" \| "replace" \| "makeup", teacher_id?, note?, makeup_date?, version, period_ids?}`. `replace` chọn người khác người đứng đầu gợi ý thì bắt buộc có `note` (như `/assignment`; `400` với `fields: ["note"]`). Áp cho các tiết `exemption_requested` (hoặc `period_ids`). `keep` giữ phân công (coi như đã xác nhận: người thay không từ chối được nữa); `replace` chọn giáo viên khác (bắt buộc `teacher_id`, khác người đang giữ từng tiết, và không trùng lịch; bản ghi cũ thành `released`); `makeup` xếp dạy bù (`makeup_date` tùy chọn, bản ghi cũ thành `released`) |
| POST | `/cases/{id}/makeup` | dept_head, principal, bgh | `{note?, makeup_date?, version}`. Chuyển mọi tiết đang `open` sang `makeup` (không tìm được người thay). Không còn tiết `open`: `409`. `note` và `makeup_date` được ghi vào audit |

**Giới hạn số lần xin miễn.** Đếm theo **(ca, người thay)**: số yêu cầu `exemption` mà người đó đã gửi trong ca, **không** theo tiết (một yêu cầu gồm nhiều tiết tính MỘT lần; người thay khác trong cùng ca có lượt riêng; ca khác có lượt riêng). Giới hạn lấy từ cấu hình `substitute.max_exemption_requests` (mặc định 1, theo `packs/truong-thcs.yaml`; chờ phỏng vấn, PRD #10; `null` = không giới hạn). Vượt giới hạn: `409 invalid_transition`, thông điệp nêu số lần đã dùng, không ghi gì. Xử lý `keep` vẫn được nhưng **không hoàn lại lượt**: người đó không xin miễn lại được. Số lượt còn lại trả ở `periods[].exemptions_left` cho người thay.

**Người thay đang nghỉ.** Khi bố trí hoặc đổi người (`replace`), nếu người thay có **ca nghỉ khác** (trạng thái không phải `draft`, `rejected`, `cancelled`; kể cả đang chờ duyệt) bao ngày của tiết thì `400 validation_failed`, `fields: ["assignments"]` (`["teacher_id"]` với `resolve` + `replace`), thông điệp nêu khoảng nghỉ và tiết bị trùng. Kiểm cả tiết đại diện (theo ngày).

**Phạm vi xem của người thay.** Người thay thấy ca (`GET /cases`, `/cases/{id}`, `/periods`) khi còn tiết do mình giữ ở trạng thái `assigned`, `exemption_requested` hoặc `done`; người đã bị `released` (được miễn, bị đổi người hoặc chuyển dạy bù) **không còn thấy ca** (`404`). **Người xin nghỉ không thấy `exemption_reason`** của người thay (`null`) ở `GET /cases/{id}` (`periods` và `substitutes`), `GET /cases/{id}/periods` và `GET /cases/{id}/substitutes` (kể cả khi người xin nghỉ là tổ trưởng hay BGH), và trường `reason` trong dòng audit `case.request_exemption` của `GET /cases/{id}/audit` bị bỏ.

**Thứ Bảy.** `working_days` (hiển thị) chỉ tính T2 đến T6, còn danh sách tiết theo thời khóa biểu thật: có tiết thứ Bảy nếu `timetable_slots` có `weekday` 6. Hai con số có thể lệch nhau; chưa chốt trường có học thứ Bảy không (`docs/ontology.md` §5).

**Trùng lịch.** Không bố trí một giáo viên vào tiết mà họ đã có lịch dạy ở `timetable_slots` (cùng thứ và cùng số tiết), hoặc đã nhận dạy thay một tiết khác (bản ghi `assigned` hoặc `exemption_requested`) cùng ngày và cùng số tiết, kể cả ở ca khác hoặc ngay trong cùng yêu cầu. Trùng thì `400 validation_failed`, `fields: ["assignments"]` (với `exemption/resolve` + `replace`: `["teacher_id"]`), thông điệp nêu giáo viên và tiết. Tiết đại diện (không có số tiết) không kiểm được trùng lịch.

**Tranh chấp.** Hai người cùng đổi một ca với cùng `version`: một người thành công, người kia `409 version_conflict`. Trạng thái tiết cũng đổi có điều kiện (`WHERE status = <trạng thái cũ>`) và `rank` duy nhất theo `(case_period_id, rank)`, nên hai yêu cầu không thể cùng bố trí một tiết.

#### Thời khóa biểu (`timetable_slots`) — định dạng cho T-025
Mỗi dòng là một tiết cố định hằng tuần của một giáo viên. Người nạp (M4, T-025) ghi thẳng vào bảng; chưa có endpoint nạp.

| Cột | Kiểu | Ghi chú |
|---|---|---|
| `id` | chuỗi (≤ 64) | duy nhất; ví dụ `slot-<teacher_id>-<weekday>-<period>` (thêm lớp nếu một người dạy hai lớp cùng tiết) |
| `tenant_id` | chuỗi | tenant của trường |
| `teacher_id` | chuỗi | `users.id` của giáo viên (không phải mã giáo viên `teacher_id` trên hồ sơ người dùng) |
| `class_id` | chuỗi (≤ 32) | lớp, ví dụ `6A` |
| `subject` | chuỗi (≤ 64) | môn, ví dụ `Toán` |
| `weekday` | số nguyên 1 đến 6 | 1 = thứ Hai … 6 = thứ Bảy (ràng buộc CHECK) |
| `period` | số nguyên ≥ 1 | tiết thứ mấy trong ngày |
| `room` | chuỗi (≤ 32), tùy chọn | phòng |

Ví dụ CSV nạp: `id,tenant_id,teacher_id,class_id,subject,weekday,period,room` rồi `slot-u-teacher-1-1,demo-school,u-teacher,6A,Toán,1,1,P101`. Seed mẫu cho dev: `scripts/seed_dev_users.py` (`DEV_TIMETABLE`).

### Bàn giao bài dạy từ giáo án — hướng B

Người xin nghỉ để lại ghi chú cho người dạy thay THEO TỪNG TIẾT của ca (tên bài để ghi sổ đầu bài, nội dung, bài tập, lưu ý). Nguồn là giáo án/lời của người xin nghỉ, không tra chương trình hay SGK. Chỉ có tiết thật (có số tiết, tức đơn đã gửi và người nghỉ có thời khóa biểu); tiết đại diện cả ca không nhận ghi chú. Bản nháp do Trợ lý đề xuất **không ghi gì**; chỉ nút xác nhận mới ghi. Lớp, môn, tiết, ngày luôn lấy từ `case_periods`, LLM chỉ gán chữ vào khóa tiết.

| Method | Path | Ai | Mô tả |
|---|---|---|---|
| POST | `/cases/{id}/handover/draft` | Người xin nghỉ (vai trò trong `requester_roles`) | Body `{text}` (giáo án dán vào, ≤ 20000 ký tự; chỉ văn bản dán, chưa nhận file .docx/.pdf). Trả `Card` kiểu `handover_draft` (200), **không ghi DB**. Có LLM thì LLM tách (output Pydantic `LLMHandover`); chỉ gán vào tiết có thật, khóa tiết lạ vào mục "Chưa gán tiết" (không lưu). Không có LLM hoặc LLM lỗi thì bản nháp không có ghi chú, kèm lời nhắc nhập tay; chữ gốc theo đoạn nằm ở "Chưa gán tiết". Không có ghi chú nào thì thẻ không có nút lưu (nhập tay từng tiết bằng `PATCH`). `403` không phải người xin nghỉ; `409 invalid_transition` đơn chưa gửi, đã kết thúc hoặc hết tiết chưa diễn ra; `400` văn bản trống/quá dài |
| POST | `/cases/{id}/handover` | Người xin nghỉ | Nút xác nhận của bản nháp. Body `{notes: [{period_id, lesson_title?, content?, homework?, remarks?, version}], source?}`; `version` = 0 nếu tiết chưa có ghi chú, nếu đã có phải bằng `version` hiện tại (lệch: `409 version_conflict`). Kiểm hết rồi mới ghi: một mục sai thì không ghi mục nào. Ghi audit `handover.save` (id tiết, version, nguồn; KHÔNG có nội dung). Trả danh sách `HandoverOut` |
| PATCH | `/cases/{id}/handover/{period_id}` | Người xin nghỉ | Nhập tay hoặc sửa ghi chú của MỘT tiết (không cần LLM). Body `{version, lesson_title?, content?, homework?, remarks?}`; cùng luật version. Trả danh sách một phần tử |
| GET | `/cases/{id}/handover` | Người xin nghỉ, người điều phối/duyệt của ca (mọi tiết); người thay (chỉ tiết mình đang giữ) | Danh sách `HandoverOut`: `id, case_id, period_id, date, period, class_id, subject, lesson_title, content, homework, remarks, source, version, updated_by, updated_at`. Người khác `404` |

Ghi được từ lúc đơn chờ duyệt; người dạy thay chỉ đọc được sau khi duyệt. Đơn bị yêu cầu sửa rồi gửi lại: tiết còn trùng ngày, tiết, lớp, môn thì giữ ghi chú, tiết bị bỏ thì ghi chú mất theo. Đơn bị từ chối hoặc rút thì xóa ghi chú.

Chỉ ghi/sửa được tiết chưa diễn ra (`date` ≥ hôm nay giờ Việt Nam) và chưa `done`; quá hạn: `409 invalid_transition`. Nhiều tiết cùng một yêu cầu: tiết trùng `period_id`, tiết không thuộc ca, ghi chú trống: `400 validation_failed`. Nội dung giáo án không ghi vào `audit_log` hay log ứng dụng. Trợ lý có thêm tool chỉ đọc `get_handover_note` (tiết, lớp, ngày; cùng phạm vi xem như thẻ), ví dụ "tiết 3 lớp 8A mai dạy gì?".

### Thông báo và audit — US-009
| Method | Path | Mô tả |
|---|---|---|
| GET | `/notifications` | Thông báo in-app của người dùng, lọc `unread`. **Chưa làm** |
| POST | `/notifications/{id}/read` | Đánh dấu đã đọc. **Chưa làm** |
| GET | `/audit` | **Nhật ký toàn trường (T-044).** Ban Giám hiệu (hiệu trưởng, phó hiệu trưởng) và admin: mọi dòng của trường; vai trò khác `403`. Lọc `case_id`, `actor_id`, `action` (`case` = mọi thao tác trên ca, `case.assign` = đúng một thao tác), `from`, `to` (ngày giờ Việt Nam, tính cả hai đầu), `q` (tên người làm hoặc người xin nghỉ không phân biệt dấu, mã ca, hoặc nhãn thao tác như "duyệt đơn"). Mới nhất trước; `limit` (mặc định 50, tối đa 200) và `before_id` (con trỏ). Trả `{items: [{id, at, action, action_label, actor_id, actor_name, case_id, requester_name, tool_result}], next_before_id}`; `next_before_id` `null` = hết |
| GET | `/cases/{id}/audit` | Audit trail của ca (chỉ đọc), theo thứ tự thời gian: `id`, `action` (`case.create`, `case.update`, `case.submit`, `case.approve`, `case.reject`, `case.request_changes`, `case.cancel`, `case.assign`, `case.report_done`, `case.request_exemption`, `case.resolve_exemption`, `case.schedule_makeup`), `actor_id`, `tool_result` (`from`, `to`, `version`, ...), `pack_version`, `at` |

### Quản trị và số liệu
| Method | Path | Vai trò | Mô tả |
|---|---|---|---|
| GET | `/balances/me` | teacher | Số dư phép theo loại nghỉ (chưa có endpoint; Trợ lý trả số dư qua tool `check_leave_balance`) |
| GET | `/stats/substitutes?year=` | principal, bgh, dept_head (người cùng tổ), admin | Đã có. Mỗi người thuộc `substitute_roles`: `substitute_done`, `substitute_pending` (tiết dạy thay trong năm học 1/8 đến 31/7), `timetable_periods_per_week`, `standard_periods_per_week`, `standard_periods_per_year` (định mức 19 x 35 của pack; **chỉ thống kê**, đã xác nhận 18/11). Vai trò khác: `403` |
| GET | `/packs/current` | admin | Pack đang dùng. **Chưa làm** |
| PUT | `/packs/current` | admin | Nạp pack mới, xác thực schema trước khi áp dụng. **Chưa làm** |
| GET | `/health` | không | Kiểm tra sống, kèm chế độ Trợ lý: `agent_mode` (`llm` \| `disabled`), `llm_provider`, `model_generate`/`model_classify`/`model_judge` (chỉ khi `llm`), `policy_search` (`vector` \| `keyword`), `embedding_model`. Không bao giờ trả key (docs/llm-provider.md) |

## Ma trận quyền (tóm tắt)
Tên cột là vai trò của pack Trường mẫu; route thật đọc vai trò từ pack (xem Quy ước chung).

| Endpoint | teacher | dept_head | bgh | principal | admin |
|---|---|---|---|---|---|
| `/chat`, `POST /cases`, `/submit`, `PATCH`, `DELETE /cases/{id}` | có (người tạo) | có (người tạo) | có (người tạo) | **không** (xin nghỉ ngoài hệ thống) | không |
| `/decision` | không | **không** | có (cùng quyền với hiệu trưởng; trừ đơn của BGH) | có (kể cả đơn của BGH) | không |
| `/assignment`, `/exemption/resolve`, `/makeup`, `/substitutes` | không | có (đơn cùng tổ) | dự phòng: tổ không còn tổ trưởng khác | dự phòng: tổ không còn tổ trưởng khác | không |
| `/report-done` | có (người thay được bố trí) | có (người thay, hoặc điều phối khi `makeup_pending`) | có (điều phối khi `makeup_pending`) | có (điều phối khi `makeup_pending`) | không |
| `POST /cases/{id}/handover/draft`, `POST /cases/{id}/handover`, `PATCH /cases/{id}/handover/{period_id}` | có (người xin nghỉ) | có (người xin nghỉ) | có (người xin nghỉ) | không | không |
| `GET /cases/{id}/handover` | ghi chú của tiết mình được thay; ghi chú của đơn mình | như teacher, cộng đơn cùng tổ | cả trường | cả trường | cả trường |
| `/exemption` | có (người thay được bố trí) | có (người thay được bố trí) | không | không | không |
| `GET /cases`, `GET /cases/{id}`, `/audit` | đơn của mình; ca được bố trí | như teacher, cộng đơn cùng tổ | cả trường | cả trường | cả trường |
| `GET /audit` (nhật ký toàn trường) | không | không | cả trường | cả trường | cả trường |
| `GET /users` | không | có | có | có | có |
| `GET /school`, `GET /timetable` | có | có | có | có | có |
| `/packs/current` (chưa làm) | không | không | không | không | có |
| `GET /threads`, `GET /threads/{id}`, `GET /cases/{id}/cards` | có (ca của mình, ca được bố trí) | có (ca cùng tổ) | có (cả trường) | có (cả trường) | có (chỉ xem) |

## Ví dụ (response thật)
Lấy từ server chạy trên PostgreSQL với tài khoản seed dev (`scripts/seed_dev_users.py`, bản trước 02/12/2026: 2 cơ sở, hiệu trưởng, BGH, tổ trưởng, giáo viên; mật khẩu dev công khai trong repo, không dùng cho production). `id` và thời điểm là giá trị thật của lần chạy; `access_token` rút gọn; vài khối `approval_steps` dài được thay bằng chú thích.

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

### GET /cases/{id}/periods — sau khi duyệt
Ca của `u-teacher` nghỉ T2 đến T6 (23/11 đến 27/11) với thời khóa biểu mẫu của dev: 4 tiết (T2 tiết 1, T2 tiết 3, T4 tiết 2, T6 tiết 4), đều `open`. Dưới đây rút gọn còn hai tiết đầu; `id` là giá trị thật của lần chạy:
```json
[
  {
    "id": "4a7f452f44f04b52a9339f4b92041a52",
    "case_id": "dc858285cac34a739230a3f7fad4cc58",
    "date": "2026-11-23",
    "slot_id": "slot-u-teacher-1-1",
    "class_id": "6A",
    "subject": "Toán",
    "period": 1,
    "status": "open",
    "makeup_date": null,
    "teacher_id": null,
    "proposal_id": null,
    "exemption_reason": null
  },
  {
    "id": "9fff7210ee7e4b5ba3c5bf924e2bb2ad",
    "case_id": "dc858285cac34a739230a3f7fad4cc58",
    "date": "2026-11-23",
    "slot_id": "slot-u-teacher-1-3",
    "class_id": "7A",
    "subject": "Toán",
    "period": 3,
    "status": "open",
    "makeup_date": null,
    "teacher_id": null,
    "proposal_id": null,
    "exemption_reason": null
  }
]
```

### GET /cases/{id}/periods — người thay thấy số lượt xin miễn còn lại
`u-teacher-van` gọi sau khi được bố trí hai tiết đầu (cấu hình mặc định, giới hạn 1 lần xin miễn trong ca); với người khác `exemptions_left` là `null`:
```json
[
  {
    "id": "5136116388b9429aa07f72c4f31f1938",
    "case_id": "98fe6b9e52594cc29484a6476544becb",
    "date": "2026-11-09",
    "slot_id": "slot-u-teacher-1-1",
    "class_id": "6A",
    "subject": "Toán",
    "period": 1,
    "status": "assigned",
    "makeup_date": null,
    "teacher_id": "u-teacher-van",
    "proposal_id": "666d6367231149fc9094cb7548fe67c5",
    "exemption_reason": null,
    "exemptions_left": 1
  },
  {
    "id": "ffe699d4fee84c7580d913c435a8738d",
    "case_id": "98fe6b9e52594cc29484a6476544becb",
    "date": "2026-11-09",
    "slot_id": "slot-u-teacher-1-3",
    "class_id": "7A",
    "subject": "Toán",
    "period": 3,
    "status": "assigned",
    "makeup_date": null,
    "teacher_id": "u-teacher-van",
    "proposal_id": "6e80213d6c2248bca2ce3bd8c125a014",
    "exemption_reason": null,
    "exemptions_left": 1
  },
  {
    "id": "057bc8391648467ab8b9a3ec6f5018e5",
    "case_id": "98fe6b9e52594cc29484a6476544becb",
    "date": "2026-11-11",
    "slot_id": "slot-u-teacher-3-2",
    "class_id": "6A",
    "subject": "Toán",
    "period": 2,
    "status": "makeup",
    "makeup_date": "2026-11-18",
    "teacher_id": null,
    "proposal_id": null,
    "exemption_reason": null,
    "exemptions_left": null
  },
  {
    "id": "cd119c98e9db4deb9e375079c9ba0581",
    "case_id": "98fe6b9e52594cc29484a6476544becb",
    "date": "2026-11-13",
    "slot_id": "slot-u-teacher-5-4",
    "class_id": "7A",
    "subject": "Toán",
    "period": 4,
    "status": "open",
    "makeup_date": null,
    "teacher_id": null,
    "proposal_id": null,
    "exemption_reason": null,
    "exemptions_left": null
  }
]
```

### POST /cases/{id}/assignment — bố trí một phần, một tiết dạy bù (tổ trưởng cùng tổ)
Request (ca `awaiting_substitute`, `version` 3): tiết 1 và 3 cho `u-teacher-van`, tiết T4 dạy bù ngày 02/12, còn tiết T6 để lại:
```json
{
  "assignments": [
    {
      "period_id": "<id tiết T2 tiết 1>",
      "teacher_id": "u-teacher-van"
    },
    {
      "period_id": "<id tiết T2 tiết 3>",
      "teacher_id": "u-teacher-van"
    },
    {
      "period_id": "<id tiết T4 tiết 2>",
      "makeup_date": "2026-12-02",
      "note": "Không có người thay"
    }
  ],
  "version": 3
}
```
Response `200` (hình dạng giống `GET /cases/{id}`, rút gọn): `version` 4, **`state` vẫn là `awaiting_substitute`** vì còn tiết `open`; `impact` và `citations` chưa có:
```json
{
  "state": "awaiting_substitute",
  "version": 4,
  "periods": [
    {
      "id": "4a7f452f44f04b52a9339f4b92041a52",
      "date": "2026-11-23",
      "period": 1,
      "class_id": "6A",
      "subject": "Toán",
      "status": "assigned",
      "makeup_date": null,
      "teacher_id": "u-teacher-van",
      "exemption_reason": null
    },
    {
      "id": "9fff7210ee7e4b5ba3c5bf924e2bb2ad",
      "date": "2026-11-23",
      "period": 3,
      "class_id": "7A",
      "subject": "Toán",
      "status": "assigned",
      "makeup_date": null,
      "teacher_id": "u-teacher-van",
      "exemption_reason": null
    },
    {
      "id": "e6008cf11aac4251871607d5a90f1fca",
      "date": "2026-11-25",
      "period": 2,
      "class_id": "6A",
      "subject": "Toán",
      "status": "makeup",
      "makeup_date": "2026-12-02",
      "teacher_id": null,
      "exemption_reason": null
    },
    {
      "id": "8d24337dba214b44b363a8e224e2a40c",
      "date": "2026-11-27",
      "period": 4,
      "class_id": "7A",
      "subject": "Toán",
      "status": "open",
      "makeup_date": null,
      "teacher_id": null,
      "exemption_reason": null
    }
  ],
  "substitutes": [
    {
      "id": "742971e94aa94e53b7d00b8c17028360",
      "case_id": "dc858285cac34a739230a3f7fad4cc58",
      "case_period_id": "4a7f452f44f04b52a9339f4b92041a52",
      "teacher_id": "u-teacher-van",
      "rank": 1,
      "reason": null,
      "violations": [],
      "status": "assigned",
      "exemption_reason": null,
      "created_at": "2026-11-18T03:19:50.310760Z"
    }
  ],
  "impact": null,
  "citations": []
}
```
Dòng audit tương ứng (`case.assign`, `version` 4) có danh sách tiết đã đổi:
```json
{
  "from": "awaiting_substitute",
  "to": "awaiting_substitute",
  "version": 4,
  "periods": [
    {
      "period_id": "4a7f452f44f04b52a9339f4b92041a52",
      "from": "open",
      "to": "assigned",
      "teacher_id": "u-teacher-van"
    },
    {
      "period_id": "9fff7210ee7e4b5ba3c5bf924e2bb2ad",
      "from": "open",
      "to": "assigned",
      "teacher_id": "u-teacher-van"
    },
    {
      "period_id": "e6008cf11aac4251871607d5a90f1fca",
      "from": "open",
      "to": "makeup",
      "makeup_date": "2026-12-02"
    }
  ],
  "teacher_id": "u-teacher-van",
  "makeup_date": "2026-12-02"
}
```
Dạng cũ `{"teacher_id": "u-teacher-van", "version": 8}` vẫn dùng được và áp cho mọi tiết còn `open` (ví dụ tiết T6).

### POST /cases/{id}/assignment — trùng lịch (`400`)
`u-teacher2` đang dạy T2 tiết 1 nên không dạy thay tiết đó được; không tiết nào đổi, không ghi audit:
```json
{
  "error": {
    "code": "validation_failed",
    "message": "Giáo viên u-teacher2 không dạy thay được: đã có tiết dạy của mình vào tiết 1 ngày 2026-11-23",
    "fields": [
      "assignments"
    ]
  }
}
```

### POST /cases/{id}/exemption — người thay xin miễn một tiết
Request (người thay `u-teacher-van`, chỉ tiết T2 tiết 3):
```json
{
  "reason": "Họp phụ huynh",
  "period_ids": [
    "<id tiết T2 tiết 3>"
  ],
  "version": 4
}
```
Response `200`, chỉ tiết đó đổi sang `exemption_requested` (kèm `exemption_reason`), các tiết khác giữ nguyên; `state` vẫn `awaiting_substitute` vì còn tiết `open`:
```json
[
  {
    "id": "4a7f452f44f04b52a9339f4b92041a52",
    "date": "2026-11-23",
    "period": 1,
    "class_id": "6A",
    "subject": "Toán",
    "status": "assigned",
    "makeup_date": null,
    "teacher_id": "u-teacher-van",
    "exemption_reason": null
  },
  {
    "id": "9fff7210ee7e4b5ba3c5bf924e2bb2ad",
    "date": "2026-11-23",
    "period": 3,
    "class_id": "7A",
    "subject": "Toán",
    "status": "exemption_requested",
    "makeup_date": null,
    "teacher_id": "u-teacher-van",
    "exemption_reason": "Họp phụ huynh"
  },
  {
    "id": "e6008cf11aac4251871607d5a90f1fca",
    "date": "2026-11-25",
    "period": 2,
    "class_id": "6A",
    "subject": "Toán",
    "status": "makeup",
    "makeup_date": "2026-12-02",
    "teacher_id": null,
    "exemption_reason": null
  },
  {
    "id": "8d24337dba214b44b363a8e224e2a40c",
    "date": "2026-11-27",
    "period": 4,
    "class_id": "7A",
    "subject": "Toán",
    "status": "open",
    "makeup_date": null,
    "teacher_id": null,
    "exemption_reason": null
  }
]
```

### POST /cases/{id}/exemption/resolve — đổi người cho một tiết
Request (tổ trưởng cùng tổ): đổi tiết T2 tiết 3 sang `u-teacher2` (rảnh tiết đó):
```json
{
  "option": "replace",
  "teacher_id": "u-teacher2",
  "period_ids": [
    "<id tiết T2 tiết 3>"
  ],
  "version": 5
}
```
Dòng audit tương ứng (`case.resolve_exemption`, bản ghi cũ trong `released`, bản mới `rank` 2 của tiết đó):
```json
{
  "from": "awaiting_substitute",
  "to": "awaiting_substitute",
  "version": 6,
  "periods": [
    {
      "period_id": "9fff7210ee7e4b5ba3c5bf924e2bb2ad",
      "from": "exemption_requested",
      "to": "assigned",
      "teacher_id": "u-teacher2"
    }
  ],
  "option": "replace",
  "teacher_id": "u-teacher2",
  "released": [
    "6e3cbbc1c2a34cf1bfc2652d82542ae8"
  ],
  "proposal_id": "2221b503cbb947cfaff79de5555cf269",
  "rank": 2
}
```

### POST /cases/{id}/report-done — người điều phối xác nhận dạy bù, ca hoàn thành
Sau khi người thay báo xong các tiết của mình (`{"period_ids": [...]}` hoặc bỏ trống; chỉ tiết có ngày ≤ hôm nay), tổ trưởng xác nhận tiết dạy bù. Tiết dạy bù đã có `makeup_date` từ lúc xếp lịch nên chỉ cần `{"version": 10}`; chưa có thì phải gửi `{"makeup_date": "2026-11-18", "version": 10}` (không sớm hơn ngày của tiết gốc). Mọi tiết `done` nên ca sang `completed`. Dòng audit (có `makeup_date`):
```json
{
  "id": 11,
  "action": "case.report_done",
  "actor_id": "u-dept-head",
  "tool_result": {
    "from": "makeup_pending",
    "to": "completed",
    "version": 11,
    "periods": [
      {
        "period_id": "057bc8391648467ab8b9a3ec6f5018e5",
        "from": "makeup",
        "to": "done",
        "makeup_date": "2026-11-18"
      }
    ],
    "makeup_date": "2026-11-18"
  },
  "pack_version": 1,
  "at": "2026-11-18T04:13:20.377052Z"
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
    "message": "Tổ trưởng chuyên môn không duyệt đơn; chỉ Hiệu trưởng hoặc Phó hiệu trưởng được duyệt"
  }
}
```
Xin miễn quá số lần cho phép trong ca (`409`):
```json
{
  "error": {
    "code": "invalid_transition",
    "message": "Bạn đã xin miễn 1/1 lần trong ca này, không xin thêm được; liên hệ người điều phối"
  }
}
```
Báo hoàn thành tiết chưa tới ngày dạy (`409`):
```json
{
  "error": {
    "code": "invalid_transition",
    "message": "Chưa báo hoàn thành được tiết 1 ngày 2026-11-23: tiết dạy vào ngày 2026-11-23, hôm nay mới là 2026-11-22"
  }
}
```
Xác nhận dạy bù thiếu ngày (`400`):
```json
{
  "error": {
    "code": "validation_failed",
    "message": "Xác nhận dạy bù tiết 1 ngày 2026-11-23 phải có makeup_date (ngày đã dạy bù)",
    "fields": ["makeup_date"]
  }
}
```
Người thay đang nghỉ (`400`):
```json
{
  "error": {
    "code": "validation_failed",
    "message": "Giáo viên u-teacher-van không dạy thay được: đang nghỉ từ 2026-11-23 đến 2026-11-24 (ca 3f9c...), trùng tiết 1 ngày 2026-11-23",
    "fields": ["assignments"]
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
Ca ngoài phạm vi xem, ví dụ tổ trưởng mở đơn của tổ khác (`404`):
```json
{
  "error": {
    "code": "not_found",
    "message": "Không tìm thấy ca nghỉ"
  }
}
```

## Chưa làm (đến thời điểm đồng bộ này)
- **Thẻ**: cảnh báo tiết trùng lịch kiểm tra (khối `checks`/`citation` của `pending_approval` đã có cho người duyệt, xem docs/policy-rag.md mục 5); `unread` chưa có mốc "đã đọc" theo người dùng (xấp xỉ: có việc cần bạn mà người làm gần nhất là người khác); `token` của `/chat/stream` chưa phát (LLM chưa stream từng đoạn).
- **Nạp thời khóa biểu** (`timetable_slots`): chưa có endpoint; nạp bằng script `scripts/import_timetable_xls.py` rồi `scripts/seed_timetable.py` (`docs/timetable-ranking.md`). Bảng có `valid_from`/`valid_to` (mỗi học kỳ một bản) và cho nhiều giáo viên một tiết.
- Ca đã duyệt mà người xin nghỉ **có thời khóa biểu nhưng không có tiết nào** trong khoảng nghỉ vẫn có một tiết đại diện (để người điều phối xử lý cả ca); chưa có luồng "không cần dạy thay".
- Đổi `date_from`/`date_to` hay thời khóa biểu sau khi ca đã duyệt **không sinh lại tiết** (tiết chỉ sinh một lần khi duyệt).
- **Thông báo in-app** (`/notifications`): chưa làm; đơn `urgent` chỉ có cờ, chưa có ưu tiên thông báo.
- `impact` và `citations`: `GET /cases/{id}` trả `impact: null`, `citations: []`.
- Gợi ý người thay: không có endpoint riêng; đề xuất (người chính, dự phòng, lý do, dạy bù) nằm ở `proposal` của từng tiết trong thẻ `period_plan` và `replan` (`GET /cases/{id}/cards`). `GET /cases/{id}/substitutes` vẫn chỉ trả các lần đã bố trí.
- Hết đề xuất, quá hạn, nhắc lại sau 24 giờ; đường quay về `submitted`.
- Lọc `department` và `campus` ở `GET /cases`. Chưa có `/balances/me`, `/packs/current`.
- Vai trò `admin` xem cả trường vẫn **viết cứng** trong `src/services/cases.py` (`EXTRA_VIEW_ALL_ROLES`), chưa đọc từ pack.
- Câu hỏi xác nhận còn chờ của Trợ lý chưa có hạn: người dùng không trả lời thì checkpoint ở lại Postgres tới khi họ nhắn tin mới hoặc bấm nút.
- Chạy với SQLite thì câu hỏi còn chờ chỉ ở trong bộ nhớ: mất khi khởi động lại và chỉ đúng với **một worker**. Postgres không có giới hạn này (`src/services/chat_threads.py`).
- Hiệu trưởng theo cơ sở: code giả định một hiệu trưởng cấp trường duyệt mọi cơ sở (xem Việc chưa chốt).

## Việc chưa chốt
- **Hiệu trưởng cấp trường hay theo cơ sở?** Đang giả định cấp trường (`principal` không gắn cơ sở, duyệt mọi cơ sở). Nếu mỗi cơ sở có hiệu trưởng riêng thì phải giới hạn phạm vi duyệt theo cơ sở.
- Quy trình v2 (một bước duyệt bởi Ban Giám hiệu, không ủy quyền, một cơ sở) cần kiểm chứng với trường; code đọc vai trò từ cấu hình nên đổi tên vai trò không cần sửa code.
- Có cần WebSocket hoặc SSE để đẩy tiến độ xử lý không, hay hỏi lại định kỳ? Đề xuất: hỏi lại mỗi 2 giây ở MVP.
- Nhắc lại sau 24 giờ (S-06) do job nền hay do client? Đề xuất: job nền dùng Redis.
- S-08 (điều chỉnh TKB) cần endpoint riêng; chốt sau G0.
