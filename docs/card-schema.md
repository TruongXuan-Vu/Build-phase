# Card schema: thẻ, nút, luồng và sự kiện stream

**Trạng thái:** CHỐT (hợp đồng giữa M1 backend và M2/M3/M4 frontend; không chờ góp ý, sửa khi code đổi)   **Nguồn:** `src/models/cards.py` (hình dạng JSON), `src/services/cards.py` (card builder), `src/core/role_rules.py` (vai trò của route), `src/core/fsm.py` và `src/core/period_fsm.py` (luật), `docs/ui-flow.md` (khung "Trợ lý")   **Fixture:** `tests/fixtures/cards/*.json`   **Types frontend:** `frontend/src/cards/types.ts`

Khi tài liệu này khác code thì **code thắng**. Quy trình v2 đã xác nhận với trường (phỏng vấn 18/11/2026).

## 1. Nguyên tắc

1. **Agent KHÔNG có tool ghi.** Mọi thao tác ghi đi qua nút trên thẻ, gọi REST có `version` (khóa lạc quan). LLM chỉ giải thích, tìm và đề xuất.
2. **Thẻ không lưu riêng.** Backend dựng lại mỗi lần từ: trạng thái ca và từng tiết + vai trò người xem + ủy quyền đang hiệu lực. Không có bảng `cards`.
3. **Nút sinh từ dữ liệu, không do LLM viết.** Vì vậy nút vẫn bấm được khi LLM lỗi. Frontend **không tự suy quyền**: chỉ vẽ `actions` mà server trả về, bấm là gọi đúng `method` + `path` + `body_template`.
4. **Không có luật mới ở card builder.** Mỗi nút hỏi lại đúng engine mà endpoint dùng (`fsm.py`, `period_fsm.py`) và đúng luật vai trò của route (`role_rules.py`). Engine từ chối thì nút khóa và `disabled_reason` là chính thông điệp của engine. Có test đối chiếu từng nút của từng thẻ với endpoint thật (`tests/test_cards/test_actions_match_endpoints.py`): nút bấm được thì endpoint trả 2xx; nút khóa thì endpoint trả 400/403/404/409.
5. **Không bao giờ hiện tên công cụ kỹ thuật hay mã trạng thái cho người dùng.** Mọi chuỗi hiển thị là tiếng Việt. Các trường `code` (vd `status.code`, `badge.tone`) chỉ để chọn màu hoặc biểu tượng, **không in ra màn hình**; luôn in `label`. Test `test_cards_never_show_technical_codes_or_tool_names` chặn các mã phổ biến.
6. Người xin nghỉ **không thấy lý do xin miễn** của người thay, ở mọi thẻ (kể cả thẻ của chính họ, kể cả khi họ là tổ trưởng hay BGH).

## 2. Thẻ (`Card`)

```jsonc
{
  "id": "case:3f9c.../period_plan",   // "<thread_id>/<type>", mỗi loại thẻ tối đa một lần trong một luồng
  "type": "own_request",              // own_request | pending_approval | period_plan | replan | assigned_to_me | makeup_pending | delegation_draft | leave_draft
  "thread_id": "case:3f9c...",
  "case_id": "3f9c...",               // null với delegation_draft
  "delegation_id": null,              // chỉ có ở delegation_draft
  "version": 3,                       // version của ca lúc dựng thẻ (đã nằm sẵn trong body_template của nút); null với ủy quyền
  "title": "Nguyễn Văn An xin nghỉ 23/11 – 24/11",
  "subtitle": "Nghỉ phép năm · Cơ sở A",
  "badge": { "label": "Chờ duyệt", "tone": "info" },   // tone: neutral | info | success | warning | danger
  "blocks": [ /* mục 3 */ ],
  "actions": [ /* mục 4 */ ],
  "stamp": { "text": "Trần Thị Bình đã duyệt đơn lúc 08:35 18/11", "at": "2026-11-18T01:35:00Z", "actor_id": "u-..." }   // hoặc null
}
```

`stamp` là dấu "ai làm gì lúc nào" của lần thay đổi gần nhất liên quan tới thẻ, **kể cả khi người khác đã xử lý trước người xem**: "Trần Thị Bình đã duyệt đơn lúc 08:35 18/11. Đơn đã được xử lý, bạn không cần làm gì thêm"; "Phạm Quốc Dũng đã bố trí bạn dạy thay 2 tiết lúc 09:05 18/11". Người xem là chính người làm thì chủ ngữ là "Bạn". Giờ hiển thị theo giờ Việt Nam; `at` là ISO 8601 UTC.

### 2.1 Mười loại thẻ

| `type` | Ai thấy | Khi nào có | Nội dung chính |
|---|---|---|---|
| `own_request` | Người xin nghỉ | Mọi trạng thái của đơn của mình | Thông tin đơn, ghi chú của người duyệt (khi cần sửa, bị từ chối), các tiết dạy thay (chỉ đọc, không có lý do xin miễn), diễn biến |
| `pending_approval` | Người duyệt, điều phối hoặc quản trị **của ca này** (theo phạm vi: hiệu trưởng và quản trị cả trường; BGH khi có ủy quyền hiệu lực cho cơ sở của ca; tổ trưởng khi cùng tổ với người xin nghỉ). Người chỉ là người thay (kể cả là tổ trưởng của tổ khác) **không** nhận thẻ này, chỉ nhận `assigned_to_me` | Đơn đã gửi (từ chờ duyệt trở đi). Hết chờ duyệt thì còn thẻ nhưng không còn nút, có `stamp` "ai đã duyệt" | Người xin nghỉ, cơ sở, thời gian, lý do; "Bạn duyệt theo ủy quyền của ..." (BGH); bằng chứng quy chế và trích dẫn khi có (khối `checks`, `citation`) |
| `period_plan` | Người điều phối (và quản trị chỉ xem) | Đơn đã duyệt, còn tiết đã bố trí hoặc chưa bố trí hoặc đã xong | Phương án trọn ca theo tiết (khối `period_rows`), đề xuất người thay hoặc dạy bù, hệ quả (`impact_notes`) |
| `replan` | Người điều phối (quản trị chỉ xem) | Có tiết `exemption_requested` | Các tiết xin miễn kèm lý do, người xin miễn; ba cách xử lý: giữ, đổi người, dạy bù |
| `assigned_to_me` | Người thay | Người này đang (hoặc đã) được bố trí ít nhất một tiết của ca | Các tiết của riêng mình, số lượt xin miễn còn lại; báo xong, xin miễn. Khi người nghỉ đã bàn giao: thêm một khối `facts` mỗi tiết của mình, tiêu đề "Bài dạy tiết 3 ngày 24/11 lớp 8A, người nghỉ dặn", dòng đầu "Tên bài (ghi sổ đầu bài)" |
| `makeup_pending` | Người điều phối (quản trị chỉ xem) | Có tiết `makeup` | Các tiết dạy bù, ngày dạy bù; xác nhận đã dạy bù (điều phối viên xác nhận, **không phải người xin nghỉ**) |
| `delegation_draft` | Hiệu trưởng (đủ nút); BGH được ủy quyền (chỉ xem) | Luồng ủy quyền | Người được ủy quyền, cơ sở, hiệu lực cũ → mới đề xuất; gia hạn, thu hồi |
| `leave_draft` | Người hỏi Trợ lý (vai trò được xin nghỉ) | Chỉ trên `/chat/stream`, khi Trợ lý soạn nháp đơn từ lời người dùng (S1). **Không có trong DB**, không có ở `GET /threads`; `thread_id` là `chat:<session_id>` | Loại nghỉ, thời gian, số ngày làm việc, lý do, đột xuất; khối `checks` "Kiểm tra bản nháp" (chỗ cần sửa, lưu ý như cần giấy tờ, ngày đã qua). Hai nút cùng gọi `POST /cases`: `create_draft` "Tạo đơn nháp" với `body_template` đã điền đủ, khóa kèm lý do khi thiếu trường, có chỗ cần sửa, hoặc vai trò không được xin nghỉ; và `edit_create_draft` "Sửa rồi tạo đơn nháp" mở biểu mẫu điền sẵn bốn input bắt buộc (`leave_type` kiểu `choice`, `date_from`, `date_to`, `reason`) để sửa ngay trên thẻ, chỉ khóa khi vai trò không được xin nghỉ (server kiểm tra lại mọi giá trị). Bấm xong thì đơn ở trạng thái Nháp và luồng `case:<id>` có thẻ `own_request` (nút Gửi duyệt) |
| `handover_notes` | Người xin nghỉ (có nút); người điều phối/duyệt của ca (chỉ xem, và chỉ khi đã có ghi chú) | Đơn đã duyệt, có tiết thật (có số tiết). Người xin nghỉ có thẻ này khi còn tiết chưa diễn ra hoặc đã có ghi chú | Mỗi tiết một khối `facts` (tiêu đề "Tiết 3 ngày 24/11 lớp 8A · Toán" lấy từ DB; các dòng "Tên bài (ghi sổ đầu bài)", "Nội dung", "Bài tập", "Lưu ý", dòng trống bị bỏ). Người xin nghỉ có nút `handover_edit_<period_id>` (PATCH, nhập tay hoặc sửa, dùng được khi không có LLM) cho từng tiết chưa diễn ra. Người thay **không** có thẻ này: ghi chú tiết của mình nằm trong thẻ `assigned_to_me` |
| `handover_draft` | Người xin nghỉ | **Kết quả của** `POST /cases/{id}/handover/draft` (không có trong DB, không có ở `GET /threads`/`/cards`); `thread_id` là luồng của ca, `id` = `case:<id>/handover_draft` | Bản nháp Trợ lý tách từ giáo án, mỗi tiết một khối `facts` như trên; khối `impact_notes` cảnh báo (vd Trợ lý lỗi nên đã tách theo luật) và mục "Chưa gán tiết" (không lưu). Một nút chính `confirm_handover` "Lưu ghi chú bàn giao" `POST /cases/{id}/handover` với nội dung đang hiển thị **nhúng sẵn trong `body_template`** (`{source, notes: [{period_id, lesson_title, content, homework, remarks, version}]}`, `version` của từng ghi chú). Không tách được gì thì `actions` rỗng. Nút khóa kèm lý do khi vai trò không được |

Một người có thể có nhiều thẻ trong một luồng: tổ trưởng điều phối thấy `pending_approval` (khóa) + `period_plan` + `replan` + `makeup_pending` khi tiết ở các trạng thái đó; tổ trưởng cũng là người thay của một tiết thì thấy thêm `assigned_to_me`. Người xin nghỉ **chỉ** có `own_request` (kể cả khi họ là tổ trưởng: không tự điều phối đơn của mình).

Pack không có luồng bố trí người thay (không có `approval.coordinator_roles`, vd `packs/bo07.yaml`) thì **không có** thẻ `period_plan`, `replan`, `makeup_pending`; người duyệt chỉ thấy `pending_approval`.

Phạm vi xem **giống `GET /cases/{id}`** (tenant + vai trò): ca ngoài phạm vi là `404`. Đơn nháp và đơn bị hủy khi chưa từng gửi chỉ người tạo thấy. Người thay đã bị `released` hết mọi tiết thì mất luồng.

## 3. Khối (`blocks[]`)

Mỗi khối có `type` để phân biệt.

| `type` | Trường | Ghi chú |
|---|---|---|
| `facts` | `title?`, `rows[{label, value}]` | Cặp nhãn - giá trị |
| `period_rows` | `title?`, `rows[PeriodRow]` | Các tiết |
| `checks` | `title?`, `items[{title, result, level}]` | `level`: `ok` \| `warn`. Bằng chứng kiểm tra do tầng khác cấp (quy chế, người thay khả thi, kiểm tra sắp tới); chưa có nguồn thì không có khối này |
| `citation` | `source`, `quote`, `verified` | Trích dẫn quy chế; `verified` = đã đối chiếu văn bản gốc. Chưa có nguồn thì không có khối này |
| `impact_notes` | `title?`, `items[{text, tone}]` | Hệ quả nếu áp dụng phương án: số tiết dạy thay của mỗi người, số lần lớp đổi giáo viên |
| `timeline` | `title?`, `events[{text, at, actor_id}]` | Diễn biến, mới nhất ở cuối (tối đa 12 sự kiện) |

### 3.1 `PeriodRow`

| Trường | Ý nghĩa |
|---|---|
| `period_id` | id của tiết (dùng trong `period_ids` và `assignments[].period_id`) |
| `date`, `period`, `class_name`, `subject` | Ngày, số tiết (null ở tiết đại diện cả ca), lớp, môn |
| `status` | `{code, label}`: nhãn tiếng Việt (Chưa có người, Đã bố trí, Xin miễn, Dạy bù, Đã xong); `code` chỉ để chọn màu |
| `current_teacher` | `{id, name}` người đang được bố trí hoặc đã dạy; null nếu chưa có |
| `proposal` | Đề xuất tất định (không dùng LLM): `{teacher: {id, name} \| null, makeup_date \| null, reason, fallbacks: [{teacher, reason}], ranking_note, supervisor, warnings}`. `teacher` null = đề xuất dạy bù (kèm `makeup_date`) hoặc chưa gợi ý được. `reason` là lý do bằng chữ theo từng tiêu chí; `fallbacks` là dự phòng theo cùng tiêu chí; `ranking_note` nhắc thứ tự là theo tiêu chí tạm của pack, không phải điểm số (hoặc "Chưa xếp hạng" khi pack tắt xếp hạng). `supervisor` `{id, name} \| null`: khi đề xuất dạy bù vì không ai cùng môn trống tiết (pack `substitute.no_same_subject: makeup`), người trống tiết lên **trông lớp** (không phải người dạy thay; mục `assign_plan` vẫn là dạy bù, ghi chú nêu người trông lớp). `warnings`: mã cảnh báo, hiện có `exam_scheduled_in_affected_slot` (lớp có lịch kiểm tra đúng tiết đó, bảng `exam_slots`, khi pack bật `warn_on_exam`). Chỉ là đề xuất, người điều phối chốt bằng nút. null khi chưa có đề xuất (người không điều phối, hoặc ca chưa duyệt) |
| `makeup_date` | Ngày dạy bù đã xếp (null nếu chưa) |
| `exemption_reason` | Lý do xin miễn. **Luôn null với người xin nghỉ** |
| `tag` | `{code, label}` hoặc null: `makeup` "Dạy bù"; `exam` "Có kiểm tra" (đề xuất có cảnh báo lịch kiểm tra); `check` "Kiểm tra" (tiết chưa có người hoặc đang xin miễn, cần người điều phối chú ý). Theo thứ tự ưu tiên đó |
| `editable` | true nếu người xem đổi được người cho dòng này. Khi người dùng đổi một dòng, client sửa mục tương ứng trong `body_template.assignments` (mục 4.2) |
| `done_disabled_reason` | Chỉ ở thẻ `assigned_to_me`: lý do tiết này **chưa** báo xong được (vd "Chưa báo hoàn thành được tiết 1 ngày 23/11/2026: ... hôm nay mới là 20/11/2026"); `null` = báo được hoặc không áp dụng. Dùng để khóa từng dòng khi người dùng chọn tiết |

## 4. Nút (`actions[]`)

```jsonc
{
  "id": "approve",
  "label": "Duyệt đơn",
  "kind": "primary",                      // primary | secondary | danger
  "method": "POST",                       // POST | PATCH | DELETE
  "path": "/api/v1/cases/3f9c.../decision",   // đường dẫn đầy đủ, đã có /api/v1
  "headers": null,                        // chỉ nút Hủy đơn: {"If-Match": "<version>"}
  "body_template": { "action": "approve", "version": 3 },
  "inputs": [],                           // dữ liệu người dùng phải nhập (mục 4.1)
  "confirm": { "title": "Duyệt đơn này?", "consequence": "…", "irreversible": true },   // hoặc null
  "disabled_reason": null                 // null = bấm được; có chữ = khóa và hiện lý do này cho người dùng
}
```

- Lý do khóa (`disabled_reason`) viết ngày dạng `dd/mm/yyyy`, không bao giờ `YYYY-MM-DD`.
- **Nút khóa vẫn được trả về kèm `disabled_reason`** (vd tổ trưởng thấy nút Duyệt đơn khóa với lý do "Tổ trưởng chuyên môn không duyệt đơn; chỉ ... được duyệt"). Riêng nút "Xin miễn kèm lý do" **ẩn hẳn** khi người thay hết lượt (`exemptions_left = 0`).
- **`version` đã nằm trong `body_template`** (hoặc header `If-Match`). Người khác xử lý trước thì server trả `409 version_conflict`: client **tải lại luồng** (`GET /threads/{id}`) rồi vẽ lại thẻ (thường là thẻ đã mất nút và có `stamp`).
- **Sau khi bấm, khóa nút** cho tới khi có phản hồi; hiện trạng thái "Đang lưu".
- **`confirm`** có giá trị thì hiện hộp xác nhận trước khi gọi API. `irreversible: true` = không hoàn tác được: hộp xác nhận phải nói rõ hậu quả (`consequence`).

### 4.1 Quy tắc điền `body_template` và `inputs[]`

`inputs[]` mô tả cái người dùng phải nhập; mỗi phần tử: `{name, kind, label, required, default?, options?, min?}`.

| `kind` | Điều khiển | Giá trị |
|---|---|---|
| `note` | Ô văn bản | chuỗi |
| `date` | Chọn ngày (`min` = ngày sớm nhất chọn được) | `YYYY-MM-DD` |
| `teacher_picker` | Chọn giáo viên theo tên (tìm qua API người dùng khi có; `default` là gợi ý nếu có). `campus_id` (khi pack bật `same_campus`; đơn không có cơ sở thì cơ sở của người xin nghỉ): chỉ hiện người thuộc cơ sở đó. `substitute_roles`: chỉ hiện người có một vai trò (chính hoặc phụ) trong danh sách. Server cũng từ chối người khác cơ sở hay không có vai trò dạy thay (`400 validation_failed`, `fields: ["teacher_id"]`) | id người dùng |
| `choice` | Chọn MỘT giá trị trong `options[{value, label}]` (vd loại nghỉ theo pack); hiển thị `label`, gửi `value`. `default` là `value` đang chọn hoặc `null` (khi đó client hiện dòng "Chọn…") | chuỗi `value` |
| `period_selection` | Chọn một số tiết (`options[{value: period_id, label}]`). `options` và `default` **chỉ gồm các tiết engine cho phép làm hành động này**; luôn `required` và client **luôn gửi `period_ids` tường minh** (không để trống: endpoint hiểu trống là "mọi tiết hợp lệ của người gọi", nên người vừa điều phối vừa dạy thay có thể bị tính nhầm sang tiết dạy bù). Nút khóa thì `options` liệt kê mọi tiết để xem và không có `default` | mảng `period_id` |

Quy tắc thay vào `body_template`: một giá trị chuỗi **đúng bằng** `"{{tên}}"` được thay bằng giá trị của input `tên`; input không bắt buộc mà để trống thì **bỏ hẳn khóa đó** khỏi body. Mọi giá trị khác (số, chuỗi thường, mảng, đối tượng) gửi nguyên văn.

### 4.2 Nút của thẻ `period_plan`

`assign_plan` mang sẵn `body_template.assignments` dựng từ đề xuất: mỗi tiết có đề xuất là `{period_id, teacher_id}` (hoặc `{period_id, makeup_date?}` nếu đề xuất dạy bù). Khi người dùng đổi người ở một dòng `editable`, client thay `teacher_id` của mục có `period_id` đó. Người dùng chọn **dạy bù** cho một dòng thì client thay mục đó bằng `{period_id, makeup_date?}` (không có `teacher_id`; endpoint nhận cả hai dạng trong cùng một yêu cầu). Tiết chưa có đề xuất thì không có trong `assignments` (bố trí một phần được). **Chọn lệch gợi ý phải có lý do.** Người điều phối chọn NGƯỜI KHÁC người đứng đầu gợi ý của một tiết (`proposal.teacher`) thì yêu cầu phải kèm lý do: `note` của mục trong `assignments`, hoặc `note` ở `assign_one` và `resolve_replace`. Thiếu hoặc chỉ có khoảng trắng thì server trả `400 validation_failed` (`fields: ["assignments"]` hoặc `["note"]`) với thông điệp tiếng Việt nêu tiết bị thiếu lý do. Chọn đúng người đứng đầu (kể cả bấm `assign_plan`) thì không bắt buộc; hệ thống đề xuất dạy bù (không ai đủ điều kiện) mà người điều phối chọn một người thay thì cũng tính là chọn lệch và cần lý do; tiết chưa gợi ý được thì không. Lý do lưu ở `substitutes[].reason` (cột `SubstituteProposal.reason`) và ở dòng nhật ký `case.assign` / `case.resolve_exemption`: mục `periods[]` có `reason` và `suggested_teacher_id` (người đứng đầu gợi ý lúc bố trí) hoặc `suggested_makeup: true` (hệ thống đề xuất dạy bù), để `explain_assignment` trích làm bằng chứng. Có đề xuất thì `assign_plan` là nút chính; chưa có đề xuất nào thì nút khóa với lý do "Chưa có đề xuất cho tiết nào; hãy chọn người thay", và `assign_one` trở thành nút chính.

### 4.3 Nút theo loại thẻ

| Thẻ | `id` | Nhãn | Gọi | Input | `confirm` |
|---|---|---|---|---|---|
| `own_request` | `submit` | Gửi duyệt | `POST /cases/{id}/submit` | không | không |
| | `edit` | Sửa đơn | `PATCH /cases/{id}` | `leave_type` (`choice`, các loại nghỉ của pack), `date_from`, `date_to`, `reason` (mặc định là giá trị hiện tại) | không |
| | `handover` | Bàn giao bài dạy (nút phụ; chỉ có khi đơn đã duyệt và có tiết thật; khóa khi hết tiết chưa diễn ra) | `POST /cases/{id}/handover/draft` `{text}`, **trả một thẻ `handover_draft`** (không ghi) | `text` (kiểu `note`, bắt buộc: dán giáo án hoặc gõ đại khái) | không |
| | `cancel` | Hủy đơn | `DELETE /cases/{id}` + `If-Match` | không | có, không hoàn tác |
| `handover_notes` | `handover_edit_<period_id>` | "Nhập ghi chú tiết …" / "Sửa ghi chú tiết …" (nút phụ, mỗi tiết chưa diễn ra một nút) | `PATCH /cases/{id}/handover/{period_id}` `{version, lesson_title, content, homework, remarks}` (`version` = của ghi chú, 0 nếu chưa có) | bốn ô `note` (`lesson_title` bắt buộc; mặc định là giá trị hiện tại) | không |
| `handover_draft` | `confirm_handover` | Lưu ghi chú bàn giao | `POST /cases/{id}/handover` (body nhúng sẵn, không có placeholder) | không | có, không phải không hoàn tác (sửa lại được trước khi tiết diễn ra); nêu số tiết đã có ghi chú sẽ bị thay |
| `pending_approval` | `approve` | Duyệt đơn | `POST /cases/{id}/decision` `{action: approve}` | không | có, không hoàn tác |
| | `request_changes` | Yêu cầu sửa | `POST /cases/{id}/decision` `{action: request_changes}` | `note` (bắt buộc) | không |
| | `reject` | Từ chối | `POST /cases/{id}/decision` `{action: reject}` | `note` | có, không hoàn tác |
| `period_plan` | `assign_plan` | Bố trí cả phương án | `POST /cases/{id}/assignment` `{assignments}` | không | có |
| | `assign_one` | Chọn một người thay cho các tiết còn trống | `POST /cases/{id}/assignment` `{teacher_id, note}` | `teacher_id`, `note` (nhãn "Lý do chọn người này (bắt buộc nếu khác gợi ý đứng đầu)"; `required: false` vì nút không biết trước ai đứng đầu, server mới kiểm) | không |
| | `makeup_all` | Chuyển các tiết còn trống sang dạy bù | `POST /cases/{id}/makeup` | `note`, `makeup_date` (tùy chọn) | có |
| `replan` | `resolve_replace` | Đổi sang người khác | `POST /cases/{id}/exemption/resolve` `{option: replace, note}` | `teacher_id`, `note` (như `assign_one`), `period_ids` | có |
| | `resolve_keep` | Giữ nguyên người thay | cùng endpoint `{option: keep}` | `period_ids` | có |
| | `resolve_makeup` | Chuyển sang dạy bù | cùng endpoint `{option: makeup}` | `makeup_date` (tùy chọn), `period_ids` | có |
| `assigned_to_me` | `cover_confirm_<period_id>` | Xác nhận dạy tiết … (nút chính; mỗi tiết còn hạn trả lời phân công một nút) | `POST /cover/periods/{period_id}/confirm` | không | có, không hoàn tác |
| | `cover_decline_<period_id>` | Từ chối tiết … kèm lý do (mỗi tiết còn hạn trả lời một nút) | `POST /cover/periods/{period_id}/decline` `{reason}` | `reason` (kiểu `note`, bắt buộc) | có, không hoàn tác |
| | `report_done` | Báo đã dạy xong | `POST /cases/{id}/report-done` | `period_ids` | có, không hoàn tác |
| | `request_exemption` | Xin miễn kèm lý do (chỉ các tiết đã hết hạn trả lời; không còn tiết nào như vậy thì không có nút) | `POST /cases/{id}/exemption` | `reason` (bắt buộc), `period_ids` | có, không hoàn tác |
| `makeup_pending` | `confirm_makeup` | Xác nhận đã dạy bù | `POST /cases/{id}/report-done` | `makeup_date` (bắt buộc nếu có tiết chưa có ngày dạy bù; `min` = ngày muộn nhất của các tiết gốc), `period_ids` | có, không hoàn tác |
| `delegation_draft` | `renew` | Xác nhận gia hạn (nhãn "Cấp lại ủy quyền" trên bản đã thu hồi) | `POST /delegations` (tạo ủy quyền mới nối tiếp; bản cũ hết hạn hoặc thu hồi riêng; ủy quyền chồng nhau là hợp lệ, chỉ cần một cái hiệu lực). Là nút **chính** khi sắp hết hạn hoặc đã hết hạn, nút **phụ** khi còn dài hoặc đã thu hồi (khi đó hộp xác nhận nói rõ là tạo ủy quyền MỚI) | `valid_to` (mặc định = đề xuất) | có |
| | `revoke` | Thu hồi ủy quyền | `DELETE /delegations/{id}` | không | có, không hoàn tác. Khóa khi đã thu hồi; **ẩn** khi đã hết hạn |

## 5. Trạng thái × vai trò → nút

Bảng này **suy ra từ engine**, không đặt luật mới. Nút "Bấm được" nghĩa là engine và route đều cho qua; ngoài ra nút khóa kèm lý do của engine. `T` = người xin nghỉ; "điều phối" = vai trò trong `approval.coordinator_roles` của pack (tổ trưởng cùng tổ với T, hiệu trưởng, BGH được ủy quyền cho cơ sở của đơn); tên vai trò là của pack Trường mẫu, đọc từ `PACK_PATH`.

### 5.1 Ca (duyệt một bước)

| Trạng thái ca | `T` (own_request) | Hiệu trưởng | BGH được ủy quyền cho cơ sở | Tổ trưởng, quản trị |
|---|---|---|---|---|
| Nháp (`draft`) | Gửi duyệt, Sửa, Hủy | không thấy | không thấy | không thấy |
| Cần sửa (`changes_requested`) | Gửi duyệt (sau sửa), Sửa, Hủy | thẻ không nút | thẻ không nút | thẻ không nút |
| Chờ duyệt (`awaiting_approval`) | Hủy; Sửa khóa ("đang chờ duyệt") | Duyệt, Yêu cầu sửa, Từ chối | như hiệu trưởng, **trừ đơn của BGH** (khóa: "chỉ hiệu trưởng duyệt"); nút khóa nếu chưa có ủy quyền hiệu lực | nút Duyệt khóa ("Tổ trưởng ... không duyệt đơn" / vai trò không được phép) |
| Sau duyệt | Hủy khóa ("hủy ca đã duyệt cần cả người tạo và người duyệt, chưa hỗ trợ") | thẻ `pending_approval` hết nút + dấu "đã duyệt lúc" | như hiệu trưởng | như hiệu trưởng (không nút) |
| Từ chối, Hoàn tất, Đã hủy | không nút | không nút | không nút | không nút |

`T` không bao giờ tự duyệt hay tự điều phối đơn của mình. Hiệu trưởng không tạo đơn trong hệ thống (xin nghỉ ngoài hệ thống).

Thẻ duyệt (`pending_approval`, `own_request`) có thêm dòng `facts` khi cần: "Ngày lễ trong khoảng" (ngày lễ nằm trong khoảng nghỉ, nên số ngày làm việc ít hơn số ngày lịch) và "Trùng ngày" (C-04: đơn đã gửi khác của cùng người trùng ngày; **chỉ cảnh báo, không chặn**, người duyệt quyết).

### 5.2 Tiết (sau duyệt)

"Điều phối" là tổ trưởng cùng tổ với người xin nghỉ. Hiệu trưởng/BGH được ủy quyền **chỉ điều phối dự phòng** (tổ không còn tổ trưởng khác: không có, hoặc tổ trưởng là người xin nghỉ; **đã xác nhận với trường 18/11**). Ngoài trường hợp đó họ vẫn thấy thẻ nhưng mọi nút điều phối khóa với lý do "Tổ trưởng cùng tổ điều phối ca này; ...", và luồng ở nhóm `waiting_others`.

| Trạng thái tiết | Điều phối | Người thay giữ tiết | Người khác |
|---|---|---|---|
| `open` Chưa có người | Bố trí cả phương án / Chọn một người thay / Chuyển sang dạy bù (thẻ `period_plan`) | n/a | quản trị: nút khóa |
| `assigned` Đã bố trí | không | Báo đã dạy xong (khóa tới ngày dạy: "Chưa báo hoàn thành được tiết ...: tiết dạy vào ngày ..., hôm nay mới là ..."), Xin miễn (ẩn khi hết lượt) | không |
| `exemption_requested` Xin miễn | Đổi sang người khác / Giữ nguyên / Chuyển sang dạy bù (thẻ `replan`) | chờ xử lý, không nút | quản trị: nút khóa |
| `makeup` Dạy bù | Xác nhận đã dạy bù (thẻ `makeup_pending`, cần `makeup_date`) | n/a | quản trị: nút khóa; T không xác nhận |
| `done` Đã xong | không | không | không |

Số lượt xin miễn còn lại của người thay hiện ở `assigned_to_me` ("Lượt xin miễn còn lại"); mặc định 1 lần mỗi ca (`substitute.max_exemption_requests` trong pack, chờ phỏng vấn).

## 6. Luồng ở sidebar

Mỗi ca liên quan tới người dùng là một luồng; thêm luồng ủy quyền cho hiệu trưởng.

### `GET /api/v1/threads?group=&limit=`

Trả mảng `ThreadSummary`: `{id, case_id | delegation_id, title, subtitle, group, unread, urgent, updated_at}`.

- `id`: `case:<case_id>` hoặc `delegation:<delegation_id>`.
- `group`: `need_action` (có ít nhất một nút **chính** bấm được dành cho bạn; hoặc ủy quyền sắp hết hạn) | `waiting_others` | `done` (ca ở trạng thái cuối, hoặc người thay đã báo xong mọi tiết của mình).
- `subtitle`: nhãn trạng thái tiếng Việt, kèm gợi ý việc cần làm khi `need_action` (vd "Chờ duyệt · Cần bạn duyệt").
- `unread`: có việc cần bạn mà **người làm gần nhất là người khác**. Chưa lưu mốc "đã đọc" (việc sau), nên đây là xấp xỉ.
- `urgent`: cờ nghỉ đột xuất của ca (luồng ủy quyền luôn `false`). Giao diện hiện chip "Đột xuất". Khi `approval.urgent.pin_to_top` bật (mặc định), luồng đột xuất trong nhóm `need_action` đứng đầu nhóm (C-15); không đổi luồng duyệt.
- Xếp theo nhóm (cần làm, chờ người khác, đã xong), rồi `updated_at` mới nhất trước. Luồng đã xong chỉ hiện 14 ngày kể từ lần thay đổi cuối. Lọc nhóm, lọc luồng đã xong cũ và xếp thứ tự đều làm **trước** khi cắt `limit` (tối đa 200 luồng trả về), nên ca cũ còn cần xử lý không bị ca mới hơn đẩy khỏi sidebar. Dữ liệu nạp theo lô (vài truy vấn cho mọi ca), tối đa 2000 ca mới nhất. `group` không hợp lệ: `400`.

**Quy tắc mở và đóng luồng theo vai trò:**

| Vai trò | Luồng mở khi | Đóng (nhóm "đã xong") khi |
|---|---|---|
| Người xin nghỉ | Tạo đơn (kể cả nháp) | Ca ở trạng thái cuối |
| Hiệu trưởng | Đơn của bất kỳ ai đã được gửi (điều phối chỉ khi dự phòng, xem 5.2) | Ca ở trạng thái cuối |
| BGH được ủy quyền | Đơn đã gửi của cơ sở đang được ủy quyền | Ca ở trạng thái cuối; hết ủy quyền thì không còn thấy ca |
| Tổ trưởng | Đơn đã gửi của người cùng tổ | Ca ở trạng thái cuối |
| Người thay | Được bố trí ít nhất một tiết còn hiệu lực | Báo xong mọi tiết của mình, hoặc bị miễn hết tiết (mất luồng) |
| Hiệu trưởng (ủy quyền) | Còn ≤ 3 ngày hết hạn (đề xuất gia hạn), hoặc vừa hết hạn/thu hồi (≤ 7 ngày) | Thu hồi hoặc hết hạn |

### `GET /api/v1/threads/{id}` và `GET /api/v1/cases/{id}/cards`

`GET /threads/{id}` trả `{thread: ThreadSummary, cards: Card[]}`. `GET /cases/{id}/cards` trả `Card[]` của ca (cùng nội dung). Ca ngoài phạm vi xem, hoặc người xem không có việc gì với ca: `404 not_found`.

## 7. Sự kiện stream (`POST /api/v1/chat/stream`)

Cùng đầu vào và quy tắc đăng nhập với `/chat` (`{message, session_id?, viewing_thread_id?}`, cần `Authorization: Bearer`). `viewing_thread_id` là luồng người dùng đang mở khi nhắn (vd `case:<id>`): server chỉ dùng khi người gọi xem được luồng đó (sai hoặc ngoài quyền thì bỏ qua, không báo lỗi), để Trợ lý hiểu "ca này", "đơn này"; thẻ của chính luồng đó không phát lại trong sự kiện `card` vì đã có trên màn hình. Phản hồi `text/event-stream`, header `Cache-Control: no-cache`, `X-Accel-Buffering: no`. `/chat` (JSON, một lần) vẫn giữ. Mỗi sự kiện: `event: <tên>` và `data: <JSON một dòng>`; cách nhau một dòng trống. Cứ 15 giây không có sự kiện thì server gửi dòng chú thích `: keep-alive` (client bỏ qua).

| Sự kiện | `data` | Khi nào |
|---|---|---|
| `meta` | `{session_id}` | Đầu tiên, một lần. `session_id` do server sinh nếu client không gửi |
| `status` | `{text, step?}` | Hai loại. **Nhãn tạm** (không có `step`): "Đang hiểu câu hỏi" (ngay sau `meta`), "Đang xem kết quả vừa tra", "Đang soạn câu trả lời"; phát trước việc tương ứng, client chỉ hiện khi đang chạy. **Bước đã làm** (`step: true`): mỗi lần tra cứu một sự kiện, nói việc và kết quả ngắn ("Xem đơn chờ bạn duyệt: Hiện không có đơn nào chờ bạn duyệt."); client giữ thành danh sách "Đã thực hiện N bước". **Không bao giờ có tên công cụ** hay chi tiết lỗi (tra lỗi thì "chưa tra được") |
| `token` | `{text}` | Chữ của câu trả lời do LLM phát dần ở bước soạn trả lời (chế độ LLM; offline không phát). Đây là **bản nháp**: `done.response` là bản đã qua bước kiểm tra C-11 và client **thay toàn bộ** chữ đã nhận bằng nó |
| `card` | `{card: Card}` | Agent trỏ tới một ca (hoặc ủy quyền) cần hiện thẻ. Thẻ **dựng lại từ DB cho đúng người xem**, không do LLM viết |
| `interrupt` | `{session_id, question, action, resume_path}` | Agent chờ người xác nhận một hành động rủi ro. `action` là nhãn tiếng Việt. Resume bằng `POST /chat/resume` `{session_id, resume: "approve" \| "reject"}`. Các `card` mà agent đã nêu được phát **trước** `interrupt`. Sau `interrupt` stream kết thúc, **không có `done`** |
| `done` | `{session_id, response, citations}` | Kết thúc bình thường; `response` là câu trả lời cuối (đã qua bước kiểm tra C-11: bỏ câu tự nhận đã ghi, bỏ mã trích dẫn không có thật, ghi chú khi nêu quy định mà chưa tra). `citations[]` = `{id, source, title, text}` các đoạn quy chế đã tra (mã `PACK-...` sinh từ pack của trường); `response` chỉ nhắc `[id]` có trong danh sách này |
| `error` | `{code, message}` | Lỗi giữa chừng (LLM hay graph lỗi). `message` là câu tiếng Việt chung ("Trợ lý tạm thời không trả lời được. Thẻ và nút vẫn dùng được."), **không lộ chi tiết lỗi**. Sau `error` stream kết thúc, không có `done` |

Thứ tự: `meta`, rồi các `status` (xen `token` khi đang soạn trả lời), rồi (tùy) `card`, rồi đúng một trong `done` | `interrupt` | `error`. Thẻ được dựng trong threadpool (truy vấn đồng bộ không chặn event loop và keep-alive). Lỗi **trước** khi stream bắt đầu (chưa đăng nhập, `session_id` không phải của mình, body sai) trả HTTP 401/404/400 như `/chat`, **không** phải sự kiện. Khi LLM lỗi, client vẫn dựng thẻ từ `GET /threads/{id}`: nút không phụ thuộc stream.

## 8. Việc chưa làm

- Gợi ý người thay (`proposal`, `impact_notes`) đã có (S-02 đến S-04, `docs/timetable-ranking.md`), kể cả cảnh báo tiết trùng lịch kiểm tra (`exam_slots`, pack `substitute.warn_on_exam`). TKB thật chưa có lịch kiểm tra; dev và eval dùng seed tổng hợp.
- Khối `checks` và `citation` của `pending_approval` đã có nguồn (số dư phép, giấy tờ, trích quy chế qua RAG; `with_evidence` trong `src/services/cards.py`), chỉ tính cho người duyệt khi đơn đang chờ duyệt.
- Mốc "đã đọc" cho `unread` (cần lưu theo người dùng).
- Trợ lý chỉ đọc và soạn nháp (`list_my_cases`, `get_case_status`, `list_my_substitute_periods`, `lookup_policy`, `draft_leave_request`, `check_leave_balance`, `count_working_days`, `suggest_substitutes`, `my_substitute_summary`, `explain_assignment`, `get_handover_note`, `cases_to_approve`, `my_work_overview`); không có tool ghi nên hiện không có `interrupt` thật (khung HITL giữ lại, test bằng tool giả). Mọi thao tác ghi qua nút trên thẻ.
- **Giải trình công bằng dạy thay** (tool chỉ đọc, `src/agents/tools/fairness.py`, mọi số do code tính): `my_substitute_summary` trả số tiết dạy thay của CHÍNH người hỏi từ đầu năm học (đã xong, đang bố trí, theo tháng) so với trung bình/trung vị của tổ và định mức; số tổng hợp ẩn danh, tổ dưới 3 người thì không công bố; hỏi số của đồng nghiệp bị từ chối. `explain_assignment` giải thích vì sao một tiết được bố trí: gọi lại đúng engine `src/core/ranking.py` (tiêu chí theo pack, vị trí trong danh sách, số người bị loại và lý do), lý do người điều phối đã ghi khi chọn lệch gợi ý, kèm trích dẫn `PACK-SUBSTITUTE-RANKING` và bản ghi nhật ký (`NHATKY-<id>`). Giáo viên chỉ giải trình được phân công của mình và không thấy tên người đứng đầu gợi ý; người điều phối của ca (đúng quyền như nút bố trí) giải trình được cho một người thay cụ thể và thấy tên người đứng đầu. Không thêm migration.
- Sự kiện `token`: chưa phát (xem mục 7).
