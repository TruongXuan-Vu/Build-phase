# UI Flow & Wireframe — Trợ lý điều phối vắng mặt & dạy thay

**Đội:** P-069   **Ngày:** 15/11/2026 (cập nhật 18/11/2026: viết lại theo khung "Trợ lý", bỏ kiểu nhiều màn dashboard; cập nhật 19/11/2026: khớp với bản đã triển khai trên `develop` sau PR #27 và quy tắc đã xác nhận với trường ngày 18/11)   **Trạng thái:** Mô tả giao diện v1 ngày 19/11, đã xóa khỏi repo ngày 04/12/2026 (file `frontend/...` nêu dưới đây là của bản đó); từ 02/12/2026 backend đã bỏ ủy quyền duyệt và chỉ còn một cơ sở, luồng hiện tại ở `docs/ui-v2.md` (wireframe dạng ASCII; mockup có màu sắc ở liên kết dưới). Khi tài liệu này và code khác nhau thì theo code; hợp đồng chi tiết của thẻ ở `docs/card-schema.md`.

Mockup (Artifact kiểu Design, các artboard `Tro-ly`, `Tro-ly-mobile`, `S1-tao-don`, `Auth`, `Nhat-ky`): https://claude.ai/artifact/85rtmSCuNDEvZAyavRZHr3 . Mockup là dữ liệu mẫu để thống nhất bố cục; khi mockup và tài liệu này khác nhau thì theo tài liệu này (xem "Khác biệt giữa mockup và bản làm thật" ở cuối).

Vai trò: **Giáo viên**, **Tổ trưởng**, **Thành viên BGH**, **Hiệu trưởng**, cộng **Quản trị** (xem toàn trường, không bấm duyệt hay bố trí). Một tài khoản có thể có **nhiều vai trò** (ví dụ BGH kiêm giáo viên): chọn vai trò khi đăng nhập, đổi ở góc dưới sidebar; quyền được xét theo **mọi** vai trò của người đó. Giáo viên, tổ trưởng và BGH tạo đơn như nhau; hiệu trưởng xin nghỉ ngoài hệ thống nên không tạo đơn.

**Quy tắc đã xác nhận với trường (phỏng vấn 18/11/2026):**
- **BGH duyệt đơn**, MỘT bước theo cơ sở: hiệu trưởng, hoặc thành viên BGH được hiệu trưởng ủy quyền cho cơ sở đó. Đơn của người có vai trò BGH (kể cả vai trò phụ) chỉ hiệu trưởng duyệt.
- **Tổ trưởng sắp xếp người dạy thay và không duyệt đơn.** Tổ trưởng cùng tổ là **người điều phối**: bố trí người dạy thay hoặc dạy bù cho **từng tiết**, xử lý xin miễn, xác nhận dạy bù. Hiệu trưởng và BGH được ủy quyền chỉ điều phối **dự phòng**, khi tổ không có tổ trưởng hoặc tổ trưởng chính là người xin nghỉ.
- **Không giới hạn** số tiết dạy thay mỗi ngày hay mỗi tuần. Định mức 19 tiết/tuần (THCS) chỉ dùng để thống kê.
- Gợi ý người thay **tất định**: cùng chuyên môn, trống tiết, **cùng cơ sở với đơn**, ưu tiên người đã dạy thay ít hơn; người điều phối vẫn chỉnh tay được.
- Người thay không được từ chối tùy ý: chỉ báo hoàn thành, hoặc xin miễn kèm lý do chính đáng.

Còn chờ trường trả lời: có dạy thứ 7 không, giờ của từng tiết, nghỉ bao nhiêu ngày thì cần giấy khám.

## 1. Khung "Trợ lý"

Toàn bộ nghiệp vụ nằm trong MỘT khung, không có dashboard nhiều màn. Chỉ giữ hai màn cố định ngoài khung: **Đăng nhập / chọn vai trò / 403** và **Nhật ký**.

```
+----------------+--------------------------------------------+------------------+
| Điều phối      |  Tiêu đề luồng · cơ sở · lúc trợ lý mở     | PANEL ĐỐI TƯỢNG  |
| dạy thay       |--------------------------------------------| (đang chọn)      |
| [+ Cuộc trò    |  [banner trạng thái: LLM lỗi / mất mạng]   |                  |
|   chuyện mới]  |                                            | Tiến trình ca    |
|                |  Bạn:   tin nhắn                           |  o Đã gửi đơn    |
| Trợ lý mở      |  Trợ lý: tin nhắn (bước xử lý, nhãn        |  o Đã duyệt      |
| cho thầy       |          "đã đối chiếu, trích dẫn khớp     |  o Đã bố trí     |
|  * Luồng 1     |          văn bản gốc", [Mở văn bản])       |  . Hoàn tất      |
|    dòng phụ    |  +--------------------------------------+ |                  |
|  * Luồng 2     |  | THẺ có kiểu (Đơn chờ duyệt, Phương án,| | Thông tin ca     |
|  * Luồng 3     |  | Lập lại phương án, Bản nháp ủy quyền) | | (người, ngày,    |
|                |  | ...nội dung từ dữ liệu hệ thống...    | |  tiết, cơ sở)    |
| Nhật ký thay   |  | [Nút HITL sinh từ dữ liệu thẻ]        | |                  |
| đổi            |  +--------------------------------------+ | Ở luồng tổng     |
|                |  Chip: [gợi ý 1] [gợi ý 2] [gợi ý 3]       | quan: Tổng quan  |
| [Tên · vai trò |  [ Nhắn trợ lý…                  ] [Gửi]   | hôm nay, Ca đang |
|  · cơ sở] v    |  Trợ lý chỉ đề xuất. Duyệt, bố trí và ủy   | mở, Ủy quyền     |
|                |  quyền chỉ được ghi khi thầy bấm.          | đang hiệu lực    |
+----------------+--------------------------------------------+------------------+
```

### 1.1 Các vùng

| Vùng | Nội dung | Ghi chú |
|---|---|---|
| Sidebar trái | Tên sản phẩm; nút "Cuộc trò chuyện mới"; mục "Trợ lý mở cho thầy" = danh sách **luồng** do agent mở; mục "Nhật ký thay đổi"; chip người dùng (tên, vai trò, cơ sở) ở góc dưới, bấm để đổi vai trò | Mỗi luồng có tiêu đề, dòng phụ trạng thái và thời gian (ví dụ "Đơn chờ thầy duyệt", "Thầy Bảo xin miễn", "Còn 12 ngày"). Luồng chưa đọc có dấu. **Sidebar thay cho trung tâm thông báo riêng**: không làm màn thông báo nữa |
| Giữa | Hội thoại: tin nhắn người dùng, tin nhắn trợ lý, **thẻ có kiểu** nằm giữa các tin; ô "Nhắn trợ lý" kèm chip gợi ý; chân trang "Trợ lý chỉ đề xuất. Duyệt, bố trí và ủy quyền chỉ được ghi khi thầy bấm." | Tin trợ lý có dòng bước xử lý bằng tiếng Việt khi đang chạy ("Đang tra quy chế…") và, khi có trích dẫn, nhãn "Đã đối chiếu, trích dẫn khớp văn bản gốc" cùng nút "Mở văn bản" |
| Phải | Panel xem đối tượng đang chọn: tiến trình ca, thông tin ca (người xin nghỉ, ngày, tiết, cơ sở) | Ở luồng tổng quan: "Tổng quan hôm nay", "Ca đang mở", "Ủy quyền đang hiệu lực". Các trang điều phối, việc dạy thay, ủy quyền đã làm sẵn được tái dùng làm nội dung panel |
| Mobile | Cùng khung; sidebar thành ngăn kéo; panel phải thành trang con mở từ thẻ | Luồng của người thay ưu tiên điện thoại: thẻ một cột, nút lớn, không cần mở panel để báo xong hay xin miễn |

### 1.2 Thẻ có kiểu

Mười loại thẻ, tên kỹ thuật trong ngoặc (`type` ở `docs/card-schema.md`):

| Thẻ | Người thấy | Nội dung | Nút (sinh từ dữ liệu, xem 1.3) |
|---|---|---|---|
| Bản nháp đơn (`leave_draft`) | Người hỏi Trợ lý | Trợ lý soạn từ lời người dùng: loại nghỉ, thời gian, số ngày làm việc (code tính), lý do; khối "Kiểm tra bản nháp" (chỗ cần sửa, cần giấy tờ, ngày đã qua). Chưa lưu; giao diện v2 mở ở thẻ giữa băng chuyền Đơn của tôi, trong hội thoại chỉ có một dòng dẫn tới đó | Tạo đơn nháp (biểu mẫu điền sẵn loại nghỉ, ngày, lý do) |
| Đơn của bạn (`own_request`; nháp / cần sửa / chờ duyệt) | Người tạo đơn | Bản xem trước đơn: loại nghỉ, ngày, số ngày làm việc (code tính), tiết bị ảnh hưởng, người duyệt, mục trợ lý đã kiểm tra | Gửi duyệt, Sửa, Hủy đơn |
| Đơn chờ duyệt (`pending_approval`) | Hiệu trưởng; BGH được ủy quyền cho cơ sở của đơn (đủ nút). Tổ trưởng cùng tổ và quản trị thấy thẻ nhưng không có nút | Tóm tắt đơn; **bằng chứng** (đúng quy chế, người thay khả thi, kiểm tra sắp tới); trích dẫn điều khoản đã kiểm khớp văn bản gốc; dòng dấu sau khi quyết định ("Thầy ... đã duyệt lúc 08:05"; có thêm "theo ủy quyền của ..." khi BGH duyệt) | Duyệt đơn, Yêu cầu sửa (bắt buộc ghi chú), Từ chối |
| Phương án trọn ca theo tiết (`period_plan`) | Người điều phối | Mỗi tiết một dòng: ngày, tiết, lớp, **một người thay hoặc "Dạy bù"**, lý do chọn người (do code xếp hạng, không do LLM); cảnh báo khi tiết trùng lịch kiểm tra; khi không ai cùng môn trống tiết thì đề xuất dạy bù kèm người trống tiết trông lớp; mục "Hệ quả nếu áp dụng": số tiết dạy thay của từng người, số lần đổi giáo viên của từng lớp. Ô chọn người chỉ liệt kê người **cùng cơ sở** với đơn | Bố trí cả phương án, Sửa từng tiết |
| Lập lại phương án (`replan`) | Người điều phối | Mở khi có xin miễn: chỉ các tiết bị xin miễn; ba dòng Hiện tại / Đề xuất / Dự phòng; số lượt xin miễn người đó đã dùng | Giữ người hiện tại, Đổi sang (người đề xuất), Chuyển dạy bù |
| Bạn được bố trí (`assigned_to_me`) | Người thay | Các tiết được giao (ngày, tiết, lớp, môn); số tiết dạy thay đang có; số lượt xin miễn còn lại | Báo xong (theo tiết, chỉ khi tới ngày dạy), Xin miễn (kèm lý do; ẩn khi hết lượt) |
| Chờ dạy bù (`makeup_pending`) | Người điều phối | Các tiết dạy bù; ô ngày dạy bù | Chọn ngày dạy bù, Xác nhận đã dạy bù (cần ngày dạy bù) |
| Ghi chú bàn giao bài dạy (`handover_notes`) | Người xin nghỉ (có nút); người điều phối/duyệt chỉ xem | Mỗi tiết của đơn một khối: tên bài (để người thay ghi sổ đầu bài), nội dung, bài tập, lưu ý, lấy từ giáo án người nghỉ xác nhận. Người thay thấy ghi chú tiết của mình ngay trong thẻ "Bạn được bố trí" | Nhập / Sửa ghi chú từng tiết (nhập tay, không cần LLM). Nút "Bàn giao bài dạy" (dán giáo án) nằm ở thẻ "Đơn của bạn" |
| Bản nháp bàn giao (`handover_draft`) | Người xin nghỉ | Kết quả của nút "Bàn giao bài dạy": Trợ lý tách giáo án theo từng tiết (lớp, môn, tiết, ngày lấy từ hệ thống), mục "Chưa gán tiết" cho câu không khớp tiết nào. Chỉ hiện trong hội thoại, chưa lưu | Lưu ghi chú bàn giao |
| Bản nháp ủy quyền (`delegation_draft`) | Hiệu trưởng; BGH chỉ xem | Người nhận, cơ sở, hiệu lực, **cũ → mới** khi gia hạn; trạng thái "Bản nháp" cho tới khi bấm | Xác nhận gia hạn / Xác nhận ủy quyền, Sửa ngày, Thu hồi |

Thẻ lấy nội dung từ **dữ liệu hệ thống** (ca, tiết, ủy quyền), không do LLM viết. LLM chỉ viết lời dẫn và đề xuất (ví dụ ai nên thay, vì sao).

### 1.3 Quy tắc "nút HITL sinh từ dữ liệu thẻ"

1. **Nguồn của nút.** Máy chủ (`src/services/cards.py`, trả trong `actions[]` của thẻ qua `GET /threads/{id}`, `GET /cases/{id}/cards` và sự kiện `card` của `POST /chat/stream`) tính danh sách hành động của từng thẻ từ ba thứ: (a) trạng thái ca và trạng thái từng tiết; (b) vai trò của người xem và việc họ có đúng phạm vi hay không (cùng tổ, đúng cơ sở, không phải người xin nghỉ); (c) ủy quyền đang hiệu lực lấy từ API. Frontend chỉ vẽ nút có trong danh sách và **không tự suy ra quyền** từ lời của trợ lý. Backend vẫn là nơi quyết định quyền thật (trả 403 hoặc 404).
2. **LLM lỗi vẫn bấm được.** Nút không phụ thuộc LLM. Khi trợ lý không trả lời được, hiện banner "Trợ lý tạm thời không trả lời được. Thẻ đơn, phương án và nút duyệt vẫn dùng được vì chúng lấy từ dữ liệu hệ thống, không do trợ lý viết ra." Chỉ phần lời dẫn, đề xuất mới và ô nhắn bị tắt; thẻ đã có vẫn bấm được.
3. **Xác nhận trước thao tác không hoàn tác.** Duyệt, từ chối, thu hồi ủy quyền, xác nhận đã dạy bù, hủy đơn: hộp xác nhận nêu rõ việc sẽ ghi và hậu quả ("Không hoàn tác được"). Thao tác còn sửa được (ví dụ bố trí rồi đổi người) thì xác nhận gọn hơn.
4. **Đang lưu và khóa nút.** Sau khi bấm, nút hiện "Đang lưu…" và **mọi nút của thẻ bị khóa** tới khi có kết quả, để không gửi hai lần. Thành công thì thẻ chuyển sang dòng dấu (ai, lúc nào) và nút biến mất.
5. **Xử lý 409 bằng tải lại.** Mọi thao tác ghi gửi kèm `version` của ca. Gặp `409` (`version_conflict`: có người khác vừa xử lý; `invalid_transition`: sai trạng thái), hiện thông báo tiếng Việt ("Ca vừa được người khác xử lý. Đã tải lại."), **tải lại ca**, dựng lại thẻ từ dữ liệu mới rồi để người dùng quyết định lại. Không tự gửi lại thao tác cũ.
6. **Lỗi khác.** `403`: hiện lý do bằng lời, không hiện mã. `404`: coi như ca không còn trong phạm vi của bạn. `400` ở bố trí (trùng lịch, người thay đang nghỉ): hiện thông điệp của máy chủ gần tiết bị lỗi, giữ nguyên lựa chọn các tiết còn lại.
7. **Không hiện thuật ngữ kỹ thuật.** Không hiện tên công cụ, mã trạng thái, mã yêu cầu hay mã ca cho người dùng; nhãn trạng thái bằng tiếng Việt (mục 3). Bước xử lý của trợ lý viết thành câu tiếng Việt.

### 1.4 Trạng thái của khung

| Trạng thái | Hiển thị | Thay cho |
|---|---|---|
| Đang chạy | Tin trợ lý có dòng "Đang …" và các bước đã xong (đọc đơn, kiểm tra số dư, tra quy chế, tìm người dạy thay), thường 5–20 giây; có nút Hủy | S4 |
| LLM lỗi | Banner như ở 1.3 mục 2; ô nhắn tắt kèm lý do; thẻ vẫn bấm được. Lỗi `503` từ máy chủ dùng cùng banner | S5 |
| Không trả lời được cho một yêu cầu (không tìm thấy quy định, hết lượt) | Tin trợ lý nêu lý do và giới hạn ("không tự duyệt, không gửi email hay Zalo, không kiểm tra tiến độ dạy thực tế"); bản nháp không mất; nút Thử lại, Nhập tay | S5 |
| Luồng rỗng | "Chưa có việc nào cần thầy." kèm các chip gợi ý và ô nhắn; ghi rõ dữ liệu trên màn hình là dữ liệu mẫu khi chạy chế độ mock | S6 |
| Mất mạng, phiên hết hạn | Banner; phiên hết hạn thì về màn Đăng nhập | – |

## 2. Bảng ánh xạ màn cũ → khung mới

| Màn cũ | Nay là | Ghi chú |
|---|---|---|
| S0 Đăng nhập | **Giữ** màn cố định: Đăng nhập, chọn vai trò (khi tài khoản có nhiều vai trò), 403 | Mục 4 |
| S1 Chat tạo đơn | Luồng tạo đơn trong khung Trợ lý: hội thoại + thẻ "Đơn của bạn" + panel xem trước đơn | Mục 5.1 |
| S2 Bảng điều phối | Thẻ "Phương án trọn ca theo tiết" (mỗi tiết một người hoặc dạy bù; tác động công bằng số tiết; số lần đổi giáo viên của từng lớp) + thẻ "Lập lại phương án" khi có xin miễn (giữ / đổi người / dạy bù) | Danh sách ca đang mở nằm ở panel "Ca đang mở" |
| S3 Xác nhận / duyệt | Thẻ "Đơn chờ duyệt": bằng chứng, trích dẫn đã kiểm, nút Duyệt / Yêu cầu sửa / Từ chối. Bước người xin nghỉ xác nhận gửi đơn nằm ở thẻ "Đơn của bạn" | |
| S4 Đang xử lý | Trạng thái "Đang chạy" của khung | Mục 1.4 |
| S5 Lỗi | Banner "LLM lỗi" (thẻ vẫn bấm được) và tin lỗi theo yêu cầu | Mục 1.4 |
| S6 Trạng thái rỗng | Luồng rỗng kèm chip gợi ý | Mục 1.4 |
| S7 Người thay | Thẻ "Bạn được bố trí" trong luồng của người thay: báo xong theo tiết khi tới ngày, xin miễn kèm lý do, hiển thị số lượt xin miễn còn lại; **ưu tiên điện thoại** | Mục 5.4 |
| S8 Ủy quyền | Thẻ "Bản nháp ủy quyền" + panel "Ủy quyền đang hiệu lực" (tạo, xem, thu hồi). **Gia hạn = thu hồi bản cũ + tạo bản mới** cho tới khi có API sửa ủy quyền | Mục 5.3 |
| Trung tâm thông báo in-app | Bỏ. Việc cần người xem được trợ lý mở thành luồng ở sidebar | `GET /notifications` chưa có và không còn cần cho giao diện |
| (mới) Nhật ký | Màn cố định: danh sách thay đổi toàn trường có lọc | Mục 4 |

## 3. Nhãn trạng thái tiếng Việt

Giá trị API ở cột giữa **không hiện cho người dùng**; chỉ hiện nhãn. Nhãn nằm một chỗ ở backend (`src/core/labels.py`, máy chủ gửi kèm trong thẻ) và phần định dạng ở frontend (`frontend/src/cards/format.ts`).

**Ca** (`state`):

| Giá trị API | Nhãn | Ghi chú |
|---|---|---|
| `draft` | Nháp | Người tạo còn sửa được |
| `changes_requested` | Cần sửa | Người duyệt yêu cầu sửa; người tạo sửa rồi gửi lại |
| `awaiting_approval` | Chờ duyệt | Một bước |
| `awaiting_substitute` | Chờ bố trí | Đã duyệt, còn tiết chưa có người |
| `substitute_assigned` | Đã bố trí | Chờ tới ngày dạy và báo xong |
| `exemption_requested` | Có xin miễn chờ xử lý | |
| `makeup_pending` | Chờ dạy bù | |
| `completed` | Hoàn tất | |
| `rejected` | Bị từ chối | |
| `cancelled` | Đã hủy | |
| `submitted` | Đã gửi | Chưa có đường vào trong code; chỉ phòng khi hiện |

**Tiết** (`periods[].status`):

| Giá trị API | Nhãn |
|---|---|
| `open` | Chưa có người |
| `assigned` | Đã bố trí |
| `exemption_requested` | Xin miễn |
| `makeup` | Dạy bù |
| `done` | Đã xong |

Trạng thái ca **tổng hợp từ các tiết** (còn tiết chưa có người thì "Chờ bố trí", rồi "Có xin miễn chờ xử lý", rồi "Đã bố trí", rồi "Chờ dạy bù", mọi tiết xong thì "Hoàn tất"). Khung hiển thị nhãn của ca ở sidebar và panel, nhãn của tiết trong thẻ phương án.

Nhãn khác: quyết định "Duyệt", "Yêu cầu sửa", "Từ chối"; vai trò "Giáo viên", "Tổ trưởng", "Thành viên BGH", "Hiệu trưởng", "Quản trị"; ủy quyền "Đang hiệu lực", "Đã hết hạn", "Đã thu hồi". Tên vai trò hiển thị đọc từ pack (không viết cứng).

## 4. Màn cố định ngoài khung

### 4.1 Đăng nhập, chọn vai trò, 403 (S0)
```
+------------------------------------------------------+
| Điều phối dạy thay                                   |
|------------------------------------------------------|
| Đăng nhập                                            |
| Email    [ ________________________ ]                |
| Mật khẩu [ ________________________ ]  Quên mật khẩu?|
| [Đăng nhập]                                          |
| Sai: "Email hoặc mật khẩu chưa đúng. Còn 4 lần thử   |
| trước khi tài khoản bị khóa 15 phút."                |
+------------------------------------------------------+
| Chào thầy <tên>. Tài khoản có 2 vai trò, chọn cho    |
| phiên này (đổi sau ở góc dưới sidebar):              |
|  [HT] Hiệu trưởng  · Cơ sở A, B                      |
|  [GV] Giáo viên    · Tổ Toán                         |
+------------------------------------------------------+
| 403 · Không có quyền                                 |
| Vai trò Giáo viên không mở được trang Duyệt đơn      |
| Tài khoản: ...   Vai trò hiện tại: Giáo viên · Tổ Toán|
| [Về trang của tôi] [Đổi tài khoản]                   |
| Lần truy cập này đã được ghi vào nhật ký.            |
+------------------------------------------------------+
```
- Không nói rõ sai email hay sai mật khẩu. Thông báo kèm **số lần thử còn lại** là mong muốn của mockup; **backend chưa đếm lần thử và chưa khóa tài khoản** (xem "Việc chưa chốt"). Bản làm thật chỉ hiện "Email hoặc mật khẩu không đúng."
- Chọn vai trò (`/choose-role`) chỉ hiện khi tài khoản có nhiều vai trò: `GET /me` trả danh sách `roles`, bấm một vai trò gọi `POST /auth/switch-role` để lấy token mới. Đổi vai trò sau đó ở chip người dùng góc dưới sidebar.
- 403 nêu vai trò hiện tại, có đường về trang của tôi, và ghi lần truy cập vào nhật ký. Trang nào mở được theo vai trò do bảng trang theo vai trò quyết định (`frontend/src/auth/access.ts`), không viết cứng trong từng màn.
- Sau khi đăng nhập, vào khung Trợ lý ở luồng tổng quan (hoặc luồng tạo đơn với giáo viên chưa có việc). F5 không mất phiên: trang tải lại hiện "Đang khôi phục phiên đăng nhập…" rồi vào lại đúng chỗ (cookie httpOnly, `POST /auth/refresh`); hội thoại với Trợ lý chưa lưu thì vẫn mất khi tải lại. Đóng trình duyệt, bấm Đăng xuất, hoặc phiên quá hạn thì về màn Đăng nhập.

### 4.2 Nhật ký thay đổi
```
+--------------------------------------------------------------------+
| Nhật ký thay đổi   Chỉ ghi thêm, không sửa hay xóa được. [Xuất CSV]|
| Lọc: [Tất cả][Duyệt][Từ chối][Bố trí][Xin miễn][Ủy quyền]         |
|--------------------------------------------------------------------|
| Thời điểm | Người thực hiện | Hành động           | Ca            |
| 18/11 08:13 | Trợ lý        | Lập lại phương án   | Lê Minh Châu  |
| 18/11 08:12 | Phạm Quốc Bảo | Gửi lý do xin miễn  | Lê Minh Châu  |
|--------------------------------------------------------------------|
| Chi tiết dòng đang chọn: ca, người thực hiện, "Theo ủy quyền của", |
| trạng thái ca (nhãn Việt), ghi chú, [Xem cả dòng thời gian của ca] |
+--------------------------------------------------------------------+
```
Nhật ký ghi cả thao tác của người và của trợ lý, kèm "theo ủy quyền của" khi BGH duyệt theo ủy quyền. Ai xem được gì: hiệu trưởng và quản trị xem cả trường; BGH xem các cơ sở đang được ủy quyền. Màn này đọc `GET /audit` (nhật ký toàn trường theo phạm vi người xem, lọc theo loại hành động) và `GET /cases/{id}/audit` (dòng thời gian một ca); nút "Xuất CSV" xuất các dòng đang hiện ngay ở trình duyệt. Mã sự kiện và tên công cụ trong mockup là chi tiết kỹ thuật: bản làm thật không hiện.

## 5. Góc nhìn theo vai trò

Thẻ và nút ở mỗi vai trò chỉ là **mặc định theo quy trình**; nút thật vẫn sinh từ dữ liệu theo mục 1.3. Dòng "API" là endpoint trong `docs/api-contract.md`.

### 5.1 Giáo viên (tạo đơn)
- **Luồng điển hình:** mở "Cuộc trò chuyện mới" → nhắn "Em xin nghỉ ốm từ thứ Sáu đến hết thứ Hai" → trợ lý hỏi nốt thông tin còn thiếu, tra quy chế có trích dẫn, tính ngày làm việc → thẻ "Đơn của bạn" (nháp) kèm các tiết bị ảnh hưởng → bấm "Gửi duyệt" → theo dõi ở panel (Đã gửi → Đã duyệt → Đã bố trí → Hoàn tất). Khi được bố trí dạy thay người khác thì có luồng riêng (mục 5.4).
- **Thẻ gặp:** Đơn của bạn, Bạn được bố trí.
- **Nút theo quyền:** Gửi duyệt (nháp hoặc cần sửa), Sửa, Hủy đơn (chỉ trước khi duyệt xong). Không có nút duyệt, bố trí hay ủy quyền.
- **API:** `POST /chat/stream` (cần token; sự kiện `meta`, `status`, `card`, `done` | `interrupt` | `error`), `POST /cases`, `PATCH /cases/{id}`, `POST /cases/{id}/submit`, `DELETE /cases/{id}`, `GET /threads`.
- Số dư phép và số ngày làm việc do code tính, không do LLM; trợ lý chỉ soạn nháp và người dùng bấm tạo đơn, rồi bấm gửi. Khi chưa có key, Trợ lý tắt (trả một câu báo chưa cấu hình); tạo đơn, gửi, duyệt vẫn làm được qua nút.

### 5.2 Tổ trưởng điều phối
- **Luồng điển hình:** đơn cùng tổ được duyệt → trợ lý mở luồng "Cô … nghỉ …" → thẻ "Phương án trọn ca theo tiết" → xem lý do chọn người và "Hệ quả nếu áp dụng" → "Bố trí cả phương án" (hoặc sửa từng tiết trước) → khi người thay xin miễn, trợ lý mở luồng mới với thẻ "Lập lại phương án" → chọn giữ / đổi người / dạy bù → với tiết dạy bù, nhập ngày dạy bù và sau đó xác nhận đã dạy bù.
- **Thẻ gặp:** Phương án trọn ca theo tiết, Lập lại phương án, Chờ dạy bù, và các thẻ của giáo viên (đơn của chính mình, được bố trí).
- **Nút theo quyền:** Bố trí cả phương án, Sửa từng tiết, Giữ / Đổi sang / Chuyển dạy bù, Xác nhận đã dạy bù. **Không có nút Duyệt, Từ chối, Yêu cầu sửa.** Chỉ thấy đơn cùng tổ; không thấy nút nào trên đơn của chính mình (khi tổ trưởng xin nghỉ, hiệu trưởng hoặc BGH được ủy quyền điều phối thay).
- Chọn người tay: chỉ người cùng cơ sở với đơn và đúng vai trò dạy thay; chọn sai thì máy chủ trả `400` kèm lý do ("Người dạy thay phải cùng cơ sở với đơn nghỉ").
- **API:** `GET /cases`, `GET /cases/{id}/periods`, `GET /cases/{id}/substitutes`, `POST /cases/{id}/assignment`, `POST /cases/{id}/exemption/resolve`, `POST /cases/{id}/makeup`, `GET /users?campus_id=` (danh bạ cho ô chọn người), `GET /stats/substitutes` (số tiết dạy thay của từng người).

### 5.3 BGH được ủy quyền
- **Luồng điển hình:** hai nửa việc. (a) Duyệt: đơn của cơ sở được ủy quyền hiện thẻ "Đơn chờ duyệt" với dòng "Duyệt thay hiệu trưởng … (ủy quyền đến dd/mm)"; (b) điều phối dự phòng: như tổ trưởng nhưng theo cơ sở, chỉ khi tổ không có tổ trưởng hoặc tổ trưởng là người xin nghỉ. Khi ủy quyền hết hạn hoặc bị thu hồi, các nút của cơ sở đó biến mất (thẻ chỉ xem) và trợ lý nói rõ lý do; ca của cơ sở đó có thể không còn thấy (`404`) hoặc báo `403` nêu lý do.
- **Thẻ gặp:** Đơn chờ duyệt (cơ sở được ủy quyền), Phương án trọn ca theo tiết, Lập lại phương án, Chờ dạy bù, Bản nháp ủy quyền (chỉ xem ủy quyền của mình), Đơn của bạn.
- **Nút theo quyền:** Duyệt đơn, Yêu cầu sửa, Từ chối (đơn cơ sở được ủy quyền, **trừ đơn của BGH khác hoặc của chính mình**: chỉ hiệu trưởng duyệt); các nút điều phối như tổ trưởng. Không có Thu hồi hay tạo ủy quyền.
- **API:** `POST /cases/{id}/decision`, cùng nhóm điều phối ở 5.2 (`GET /delegations` đã bỏ 02/12/2026).

### 5.4 Người thay (điện thoại)
- **Luồng điển hình:** có tiết được bố trí → trợ lý mở luồng "Bạn được bố trí dạy thay" → thẻ một cột liệt kê tiết (ngày, tiết, lớp, môn) và số lượt xin miễn còn lại → tới ngày dạy: "Báo xong" cho tiết đã dạy; có lý do chính đáng: "Xin miễn" kèm lý do (có thể chọn từng tiết) → thẻ đổi sang "Xin miễn, chờ xử lý".
- **Thẻ gặp:** Bạn được bố trí, Đơn của bạn (nếu cũng tạo đơn).
- **Nút theo quyền:** Báo xong (từng tiết, **chỉ khi tới ngày dạy**; trước ngày dạy nút bị khóa kèm lời giải thích), Xin miễn (kèm lý do bắt buộc; **ẩn khi hết lượt**, cấu hình hiện cho mỗi người thay xin miễn tối đa 1 lần mỗi ca; người điều phối xử lý "giữ" vẫn không hoàn lại lượt). **Không có nút từ chối.** Người xin nghỉ không thấy lý do xin miễn của người thay.
- Người đã được miễn hoặc bị đổi người không còn thấy ca. Dùng cột đơn, nút tối thiểu 44 px, không cần mở panel.
- **API:** `GET /cases/{id}/periods` (có `exemptions_left`), `POST /cases/{id}/report-done`, `POST /cases/{id}/exemption`.

### 5.5 Hiệu trưởng
- **Luồng điển hình:** sáng mở luồng "Tóm tắt sáng nay" (tổng quan ba việc, gấp nhất lên đầu) → mở luồng đơn chờ duyệt → thẻ "Đơn chờ duyệt" → "Duyệt đơn" → trợ lý lập luôn phương án trọn ca → tổ trưởng cùng tổ bố trí (hiệu trưởng chỉ bố trí khi tổ không có tổ trưởng hoặc tổ trưởng là người xin nghỉ). Khi ủy quyền sắp hết hạn, trợ lý mở luồng đề xuất gia hạn với thẻ "Bản nháp ủy quyền" → "Xác nhận gia hạn".
- **Thẻ gặp:** Đơn chờ duyệt (mọi cơ sở, kể cả đơn của BGH), Phương án trọn ca theo tiết, Lập lại phương án, Chờ dạy bù, Bản nháp ủy quyền. Không có thẻ "Đơn của bạn" (xin nghỉ ngoài hệ thống).
- **Nút theo quyền:** tất cả nút duyệt; nút điều phối khi ở vai dự phòng; Xác nhận ủy quyền, Thu hồi (cần xác nhận không hoàn tác).
- **API:** `POST /cases/{id}/decision`, nhóm điều phối ở 5.2, `POST /delegations`, `GET /delegations`, `DELETE /delegations/{id}`. Gia hạn ủy quyền chưa có API sửa: làm bằng thu hồi bản cũ rồi tạo bản mới, hiện trên thẻ như một thao tác ("cũ → mới").

### 5.6 Điều phối viên và quản trị
- "Điều phối viên" không phải một vai trò riêng: là **người điều phối** (tổ trưởng cùng tổ; hiệu trưởng và BGH được ủy quyền ở vai dự phòng) ở mục 5.2, 5.3, 5.5. Người xin nghỉ không tự điều phối đơn của mình.
- **Quản trị** xem toàn trường (đơn, nhật ký, thống kê dạy thay) nhưng **không bấm** duyệt, bố trí hay ủy quyền. Thẻ chỉ xem, không có nút. Không có màn sửa pack trong giao diện: pack là file YAML (`packs/truong-thcs.yaml`), kiểm tra bằng `python scripts/check_pack.py`.
- S-08 (P1, điều chỉnh thời khóa biểu khi phát sinh, lập TKB cả kỳ nếu còn thời gian) cần thêm thẻ riêng cho người điều phối; sẽ vẽ sau cổng G2 nếu S-08 được bắt đầu.

## 6. Sơ đồ luồng

Luồng nghiệp vụ (cú pháp đơn giản; **chưa render thử**):

```mermaid
flowchart LR
    A[Đăng nhập] --> B[Khung Trợ lý]
    B --> C[Giáo viên tạo đơn]
    C --> D[Thẻ Đơn của bạn: Gửi duyệt]
    D --> E[Thẻ Đơn chờ duyệt]
    E -->|Duyệt đơn| F[Thẻ Phương án trọn ca theo tiết]
    E -->|Yêu cầu sửa| C
    E -->|Từ chối| Z1[Bị từ chối]
    F -->|Bố trí| G[Thẻ Bạn được bố trí]
    F -->|Không có người| M[Chờ dạy bù]
    G -->|Báo xong khi tới ngày| Z2[Hoàn tất]
    G -->|Xin miễn kèm lý do| H[Thẻ Lập lại phương án]
    H -->|Giữ hoặc đổi người| G
    H -->|Dạy bù| M
    M -->|Người điều phối xác nhận đã dạy bù| Z2
```

Mỗi hộp là một thẻ trong luồng của người liên quan; sau mỗi bước trợ lý mở luồng mới hoặc cập nhật luồng cũ ở sidebar. Ủy quyền là luồng riêng: Hiệu trưởng → thẻ Bản nháp ủy quyền → Xác nhận → BGH được duyệt đơn của cơ sở đó đến hết hạn hoặc khi bị thu hồi.

## Ghi chú thiết kế
- Trợ lý chỉ **đề xuất**. Ghi vào hệ thống (duyệt, bố trí, ủy quyền, gửi đơn) chỉ xảy ra khi người có quyền bấm nút trên thẻ; câu này hiện ở chân trang khung và ở mọi thẻ có nút.
- Thẻ luôn dựng từ dữ liệu hệ thống nên hoạt động khi LLM lỗi; ca không mất khi trợ lý không trả lời được.
- Hiệu trưởng không tạo đơn trong hệ thống nên không có thẻ "Đơn của bạn" ở vai trò này.
- Người thay không được từ chối tùy ý: thẻ chỉ có "Báo xong" và "Xin miễn kèm lý do".
- Hiệu trưởng cấp trường hay theo cơ sở chưa chốt (đang giả định cấp trường); thẻ "Đơn chờ duyệt" và ủy quyền sẽ chỉnh nếu mỗi cơ sở có hiệu trưởng riêng.
- Pack doanh nghiệp (BO-07 gốc) dùng lại khung Trợ lý, thẻ "Đơn của bạn" và "Đơn chờ duyệt" (và thẻ ủy quyền nếu dùng ủy quyền); không có thẻ điều phối theo tiết và thẻ người thay.

### Khác biệt giữa mockup và bản làm thật
- Mockup hiện tên công cụ (ví dụ `cases.list`, `policy.search`), mã trạng thái (ví dụ `substitute_assigned`) và mã ca, mã yêu cầu. Bản làm thật **không hiện** các thứ này cho người dùng thường: bước xử lý viết thành câu tiếng Việt, trạng thái dùng nhãn ở mục 3.
- Mockup có "Còn 4 lần thử trước khi bị khóa 15 phút", "Quên mật khẩu?", "Đính kèm giấy khám", "Xuất CSV": chưa có API tương ứng; làm khi có API, nếu không thì ẩn.
- Mockup dùng tên và dữ liệu mẫu (thầy Minh, cô Lan, ...) chỉ để minh họa.

## Đã làm (đối chiếu với các việc chưa chốt của bản 18/11)
- Schema thẻ (T-043): `docs/card-schema.md`, dựng ở máy chủ (`src/services/cards.py`), có fixture kiểm thử.
- API danh sách luồng: `GET /threads` (nhóm cần bạn xử lý / đang chờ người khác / đã xong) và `GET /threads/{id}`.
- Nhật ký toàn trường (T-044): `GET /audit`, màn `/audit` có lọc và xuất CSV.
- API người dùng và cơ sở (T-045): `GET /users`, `GET /campuses`; ô chọn người theo tên, lọc theo cơ sở.
- Tài khoản nhiều vai trò: `GET /me` trả `roles`, `POST /auth/switch-role`, màn chọn vai trò.
- `/chat` và `/chat/stream` cần token.
- Thẻ và nút chạy khi không có LLM: có kiểm thử Trợ lý tắt (`tests/test_assistant/test_confirm.py`).
- API theo tiết và xếp hạng người thay (S-02 đến S-04): đã merge; lý do chọn người và "Hệ quả nếu áp dụng" do code tính.

## Việc chưa chốt
- Đăng nhập: đếm số lần thử còn lại và khóa tạm chưa có ở backend; "Quên mật khẩu" và "Đính kèm giấy khám" chưa có.
- Gia hạn ủy quyền chưa có API sửa (hiện thu hồi + tạo mới).
- Mốc "đã đọc" của luồng chưa lưu theo người dùng: luồng "cần bạn xử lý" luôn hiện là chưa đọc.
- Câu hỏi còn chờ trường: có dạy thứ 7 không, giờ của từng tiết, nghỉ bao nhiêu ngày thì cần giấy khám. Số lần xin miễn tối đa mỗi ca (hiện 1) cũng chờ xác nhận.
- Giao diện điện thoại: khung Trợ lý đã co theo màn nhỏ; mockup Trợ lý riêng cho điện thoại (soạn đơn, xác nhận, góc nhìn tổ trưởng) chưa vẽ.
- Chưa có giao diện tối (dark mode).
- Khung Trợ lý chưa kiểm chứng với người dùng thật ở trường; cần user testing ở G3.
- Mermaid ở mục 6 chưa render thử.
