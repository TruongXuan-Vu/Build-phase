# UI Flow & Wireframe — Trợ lý điều phối vắng mặt & dạy thay

**Đội:** P-069   **Ngày:** 15/11/2026 (cập nhật 17/11/2026: thêm S0; theo Quy trình v2: sửa S2, S3, S7, thêm S8)   **Trạng thái:** DRAFT (wireframe dạng ASCII; bản Figma/Excalidraw sẽ bổ sung ở W2)

Vai trò theo **Quy trình v2** (ý kiến thành viên nhóm, đã xác nhận, **chưa kiểm chứng với trường**): **Giáo viên**, **Tổ trưởng**, **Thành viên BGH**, **Hiệu trưởng** (và Điều phối viên). Giáo viên, tổ trưởng và BGH gửi đơn như nhau (S1); hiệu trưởng xin nghỉ ngoài hệ thống nên không có S1. Duyệt MỘT bước ở S3: hiệu trưởng, hoặc BGH được hiệu trưởng ủy quyền theo cơ sở (S8). Bố trí người thay và xử lý xin miễn ở S2: tổ trưởng (đơn cùng tổ), hiệu trưởng, BGH được ủy quyền. Người được bố trí dùng S7 để báo hoàn thành hoặc xin miễn kèm lý do (không có nút từ chối).

## Danh sách màn hình
| # | Màn hình | Vai trò | Ghi chú |
|---|---|---|---|
| S0 | Đăng nhập | Tất cả | Vào ứng dụng; sau đó điều hướng theo vai trò |
| S1 | Chat tạo đơn nghỉ | Giáo viên, Tổ trưởng, BGH (người xin nghỉ) | Màn hình chính của người xin nghỉ |
| S2 | Bảng điều phối dạy thay | Tổ trưởng (cùng tổ), Hiệu trưởng, BGH được ủy quyền | Bố trí người thay, xử lý xin miễn, chuyển chờ dạy bù |
| S3 | Xác nhận / duyệt (HITL) | Hiệu trưởng, BGH được ủy quyền (duyệt); người xin nghỉ (xác nhận gửi đơn) | Hành động rủi ro; duyệt một bước |
| S4 | Đang xử lý | Tất cả | Agent chạy 5–20 giây |
| S5 | Lỗi / không trả lời được | Tất cả | Nêu rõ giới hạn |
| S6 | Trạng thái rỗng | Tất cả | Màn hình đầu tiên khi chưa có dữ liệu |
| S7 | Người được bố trí dạy thay | Giáo viên (hoặc tổ trưởng) được bố trí | Báo hoàn thành hoặc xin miễn kèm lý do; không tự từ chối |
| S8 | Ủy quyền duyệt | Hiệu trưởng (BGH chỉ xem ủy quyền của mình) | Tạo, xem, thu hồi ủy quyền theo cơ sở |

## UI Flow
```mermaid
flowchart LR
    A[S0 Đăng nhập] --> B{Vai trò?}
    B -->|Giáo viên / Tổ trưởng / BGH| C[S1 Chat tạo đơn]
    B -->|Hiệu trưởng / BGH ủy quyền| H0[Danh sách chờ duyệt]
    B -->|Tổ trưởng / Hiệu trưởng / BGH ủy quyền| D[S2 Bảng điều phối]
    B -->|Hiệu trưởng| M[S8 Ủy quyền duyệt]
    B -.->|chưa có dữ liệu| E0[S6 Trạng thái rỗng]
    E0 --> C
    C --> P1[S4 Đang xử lý]
    P1 -->|OK| H1[S3 Xác nhận gửi đơn]
    P1 -->|Lỗi / không tìm thấy| ERR[S5 Lỗi + gợi ý]
    ERR -->|Thử lại| C
    H1 -->|Xác nhận| Q[Chờ duyệt: hiệu trưởng hoặc BGH ủy quyền cho cơ sở]
    H1 -->|Sửa| C
    Q --> H0
    H0 --> H2[S3 Màn hình duyệt]
    H2 -->|Duyệt| D
    H2 -->|Từ chối / Yêu cầu sửa| C
    M -.->|cấp quyền duyệt cho BGH| H0
    D --> P2[S4 Đang xử lý đề xuất]
    P2 -->|OK| D2[Bố trí người thay]
    P2 -->|Không có người hợp lệ| MK[Chờ dạy bù]
    D2 -->|Bố trí| S7[S7 Người thay]
    S7 -->|Báo hoàn thành| Z[Hoàn tất + audit log]
    S7 -->|Xin miễn kèm lý do| X[S2 Xử lý xin miễn]
    X -->|Giữ phân công| S7
    X -->|Chọn giáo viên khác| D2
    X -->|Xếp dạy bù| MK
    MK -->|Xác nhận đã dạy bù| Z
```

## Wireframe

### S0 — Đăng nhập
```
+------------------------------------------------------+
| Trường THCS A — Trợ lý điều phối vắng mặt            |
|------------------------------------------------------|
| Email    [ ________________________ ]                |
| Mật khẩu [ ________________________ ]                |
| [Đăng nhập]                                          |
| Sai thông tin: "Email hoặc mật khẩu không đúng"      |
| (không nói rõ sai email hay mật khẩu)                |
+------------------------------------------------------+
```
Sau khi đăng nhập, điều hướng theo vai trò (giáo viên, tổ trưởng và BGH vào S1; tổ trưởng, hiệu trưởng và BGH được ủy quyền thêm S2; hiệu trưởng và BGH được ủy quyền vào danh sách chờ duyệt; hiệu trưởng thêm S8). Khi phiên hết hạn hoặc tải lại trang (F5, MVP chưa lưu phiên bền vững), người dùng quay về S0.

### S1 — Chat tạo đơn nghỉ (Giáo viên, Tổ trưởng, BGH)
```
+------------------------------------------------------+
| Trường THCS A         [Thông báo 2]   GV: <tên>      |
+------------------------------------------------------+
| Số dư phép: 8 ngày (tính bằng code)                  |
|------------------------------------------------------|
| Bạn:  Em xin nghỉ thứ Hai tuần sau, việc gia đình    |
| Trợ lý: Đã hiểu: nghỉ việc riêng 1 ngày, 23/11.      |
|   Chính sách: "…" (Nguồn: <văn bản>, Điều X)         |
|   [Xem đơn chuẩn]                                    |
|------------------------------------------------------|
| [ Nhập tin nhắn…                          ] [Gửi]    |
| Lưu ý: kết quả chỉ mang tính đề xuất, cần người duyệt|
+------------------------------------------------------+
```

### S2 — Bảng điều phối dạy thay (Tổ trưởng, Hiệu trưởng, BGH được ủy quyền)
```
+------------------------------------------------------------+
| Đơn chờ bố trí (3)        Lọc: [Tuần này v] [Tổ v] [Cơ sở v]|
|------------------------------------------------------------|
| GV nghỉ   | Ngày  | Tiết ảnh hưởng | Tuần KT? | Trạng thái  |
| Toán-A    | 23/11 | 4 (lớp 8A,8B)  | CÓ       | Chờ bố trí  |
| Toán-C    | 24/11 | 2              | KHÔNG    | Xin miễn    |
|------------------------------------------------------------|
| Bố trí người thay (lý do xếp hạng hiển thị; xếp hạng chưa có)|
| 1. GV B  - cùng tổ, rảnh cả 4 tiết, 12/18 tiết tuần        |
| 2. GV C  - cùng tổ, rảnh 3/4 tiết (trùng tiết 5)  [!]      |
| [Bố trí người 1]  [Xem lịch]  [Không tìm được: chờ dạy bù] |
|------------------------------------------------------------|
| Xin miễn từ GV B: "Trùng lịch họp phụ huynh"               |
| [Giữ phân công] [Chọn giáo viên khác] [Xếp lịch dạy bù]    |
+------------------------------------------------------------+
```
Tổ trưởng chỉ thấy đơn cùng tổ; BGH chỉ thấy cơ sở đang được ủy quyền; hiệu trưởng thấy cả trường. Người xin nghỉ không tự bố trí hay xử lý xin miễn cho đơn của mình.

### S3 — Xác nhận / duyệt (HITL, một bước)
```
+------------------------------------------------------------+
| DUYỆT ĐƠN #123  (Hiệu trưởng / BGH ủy quyền cơ sở A)       |
|                                            Trạng thái: chờ |
|------------------------------------------------------------|
| Đơn: Nghỉ việc riêng 1 ngày, 23/11   Số dư sau: 7 ngày     |
| Cơ sở: A    Người xin nghỉ: GV Toán-A (tổ Toán)            |
| Cảnh báo: 4 tiết bị ảnh hưởng; CÓ tiết kiểm tra tuần này   |
| Phương án thay: GV B (chi tiết)                            |
| Trích dẫn chính sách: "…" [đã xác minh khớp văn bản]       |
| Kết quả tính toán: [xem log công cụ]                       |
| Duyệt thay hiệu trưởng <tên> (ủy quyền đến dd/mm)          |
|------------------------------------------------------------|
| [Duyệt]  [Từ chối]  [Yêu cầu sửa]   Ghi chú: [        ]    |
| Hệ thống chỉ ghi sau khi bạn bấm. Một người duyệt là đủ.   |
+------------------------------------------------------------+
```
Dòng "Duyệt thay hiệu trưởng" chỉ hiện với BGH duyệt theo ủy quyền. Đơn của BGH chỉ hiệu trưởng duyệt. Tổ trưởng không có nút duyệt.

### S4 — Đang xử lý
```
+------------------------------------------+
|  (o) Đang xử lý đơn của bạn…             |
|  [x] Đã đọc đơn                          |
|  [x] Đã kiểm tra số dư                   |
|  [ ] Đang tra chính sách…                |
|  [ ] Đang tìm người dạy thay             |
|  Thường mất 5–20 giây.      [Hủy]        |
+------------------------------------------+
```

### S5 — Lỗi / không trả lời được
```
+------------------------------------------------------+
|  ! Chưa xử lý được yêu cầu này                       |
|  Lý do: không tìm thấy quy định phù hợp / hết lượt   |
|  Đơn của bạn KHÔNG bị mất (đã lưu bản nháp).         |
|  Hệ thống không thể: tự duyệt, gửi email/Zalo,       |
|  kiểm tra tiến độ dạy thực tế.                       |
|  [Thử lại]  [Nhập tay]  [Chuyển người điều phối]     |
+------------------------------------------------------+
```

### S6 — Trạng thái rỗng
```
+------------------------------------------------------+
|  Chưa có đơn nào.                                    |
|  Gõ yêu cầu ở ô bên dưới, ví dụ:                     |
|  "Em xin nghỉ thứ Hai tuần sau vì …"                 |
|  Dữ liệu trên màn hình này là dữ liệu mẫu.           |
|  [ Nhập tin nhắn…                        ] [Gửi]     |
+------------------------------------------------------+
```

### S7 — Người được bố trí dạy thay
```
+------------------------------------------------------+
| Bạn được bố trí dạy thay                             |
| Lớp 8A, 8B | Tiết 1–4 | 23/11 | Môn Toán             |
| Tuần này bạn đang dạy 12/18 tiết                     |
| [Báo hoàn thành]   [Xin miễn / đổi người]            |
| Không có nút "Từ chối". Nếu có lý do chính đáng,     |
| gửi lý do để tổ trưởng / hiệu trưởng xử lý:          |
|   Lý do: [ ______________________________ ] [Gửi]    |
| Sau khi gửi: "Đang chờ xử lý xin miễn".              |
+------------------------------------------------------+
```

### S8 — Ủy quyền duyệt (Hiệu trưởng)
```
+------------------------------------------------------------+
| Ủy quyền duyệt đơn                                         |
|------------------------------------------------------------|
| BGH [Chọn v]  Cơ sở [Chọn v]  Từ [dd/mm]  Đến [dd/mm] [Ủy quyền]|
|------------------------------------------------------------|
| BGH        | Cơ sở | Hiệu lực          | Trạng thái | Hành động |
| BGH Cơ sở A| A     | 17/11 – 17/12     | Đang hiệu lực | [Thu hồi]|
| BGH Cơ sở B| B     | 01/10 – 31/10     | Hết hạn       |          |
|------------------------------------------------------------|
| Thu hồi có hiệu lực ngay; mọi thay đổi ghi audit log.      |
+------------------------------------------------------------+
```
BGH mở màn này chỉ thấy ủy quyền của mình (chỉ đọc).

## Ghi chú thiết kế
- S0 dùng chung cho mọi vai trò; trang nào người dùng được vào do bảng trang theo vai trò quyết định (`frontend/src/auth/access.ts`), không viết cứng trong từng màn.
- S3 phục vụ cả hai điểm xác nhận: gửi đơn (người xin nghỉ) và duyệt (hiệu trưởng, BGH được ủy quyền). Tổ trưởng không duyệt.
- Mọi màn hình kết quả hiển thị câu "đề xuất, cần người duyệt" và nêu giới hạn.
- Hiệu trưởng không tạo đơn trong hệ thống (xin nghỉ ngoài hệ thống), nên không có S1 cho vai trò này.
- Người thay không được từ chối tùy ý: S7 chỉ có "báo hoàn thành" và "xin miễn kèm lý do"; S2 xử lý xin miễn bằng giữ phân công, chọn người khác hoặc xếp dạy bù.
- Hiệu trưởng cấp trường hay theo cơ sở chưa chốt (đang giả định cấp trường); S8 và S3 sẽ chỉnh nếu mỗi cơ sở có hiệu trưởng riêng.
- S-08 (P1, điều chỉnh TKB khi phát sinh và lập TKB cả kỳ nếu còn thời gian) cần thêm màn hình cho người điều phối; sẽ vẽ sau cổng G2 nếu S-08 được bắt đầu.
- Pack doanh nghiệp (BO-07 gốc) dùng lại S1, S3, S4, S5 (và S8 nếu dùng ủy quyền); không có S2 và S7.
