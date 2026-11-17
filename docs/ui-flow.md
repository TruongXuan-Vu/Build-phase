# UI Flow & Wireframe — Trợ lý điều phối vắng mặt & dạy thay

**Đội:** P-069   **Ngày:** 15/11/2026 (cập nhật 17/11/2026: thêm S0)   **Trạng thái:** DRAFT (wireframe dạng ASCII; bản Figma/Excalidraw sẽ bổ sung ở W2)

Hai vai trò chính: **Giáo viên** (người xin nghỉ / dạy thay) và **Giáo vụ**. Người duyệt (Tổ trưởng, Hiệu trưởng) dùng màn hình S3.

## Danh sách màn hình
| # | Màn hình | Vai trò | Ghi chú |
|---|---|---|---|
| S0 | Đăng nhập | Tất cả | Vào ứng dụng; sau đó điều hướng theo vai trò |
| S1 | Chat tạo đơn nghỉ | Giáo viên | Màn hình chính vai trò 1 |
| S2 | Bảng điều phối dạy thay | Giáo vụ | Màn hình chính vai trò 2 |
| S3 | Xác nhận / duyệt (HITL) | Tổ trưởng, Hiệu trưởng, Giáo viên (gửi đơn) | Hành động rủi ro |
| S4 | Đang xử lý | Tất cả | Agent chạy 5–20 giây |
| S5 | Lỗi / không trả lời được | Tất cả | Nêu rõ giới hạn |
| S6 | Trạng thái rỗng | Tất cả | Màn hình đầu tiên khi chưa có dữ liệu |
| S7 | Phản hồi đề nghị dạy thay | Giáo viên được đề xuất | S-06 chấp nhận/từ chối |

## UI Flow
```mermaid
flowchart LR
    A[S0 Đăng nhập] --> B{Vai trò?}
    B -->|Giáo viên| C[S1 Chat tạo đơn]
    B -->|Giáo vụ| D[S2 Bảng điều phối]
    B -->|Tổ trưởng / Hiệu trưởng| H0[Danh sách chờ duyệt]
    B -.->|chưa có dữ liệu| E0[S6 Trạng thái rỗng]
    E0 --> C
    C --> P1[S4 Đang xử lý]
    P1 -->|OK| H1[S3 Xác nhận gửi đơn]
    P1 -->|Lỗi / không tìm thấy| ERR[S5 Lỗi + gợi ý]
    ERR -->|Thử lại| C
    H1 -->|Xác nhận| Q[Chờ duyệt cấp 1]
    H1 -->|Sửa| C
    Q --> H0
    H0 --> H2[S3 Màn hình duyệt]
    H2 -->|Duyệt, dưới ngưỡng| D
    H2 -->|Duyệt, vượt ngưỡng| L2[Duyệt cấp 2 - Hiệu trưởng]
    H2 -->|Từ chối / Yêu cầu sửa| C
    L2 -->|Duyệt| D
    L2 -->|Từ chối| C
    D --> P2[S4 Đang xử lý đề xuất]
    P2 -->|OK| D2[Danh sách 2-3 người thay]
    P2 -->|Không có người hợp lệ| ERR
    D2 -->|Giáo vụ chốt| S7[S7 Giáo viên được đề xuất phản hồi]
    S7 -->|Chấp nhận| Z[Hoàn tất + audit log]
    S7 -->|Từ chối| D2
```

## Wireframe

### S0 — Đăng nhập
```
+------------------------------------------------------+
| Trường Mậu Lâm — Trợ lý điều phối vắng mặt           |
|------------------------------------------------------|
| Email    [ ________________________ ]                |
| Mật khẩu [ ________________________ ]                |
| [Đăng nhập]                                          |
| Sai thông tin: "Email hoặc mật khẩu không đúng"      |
| (không nói rõ sai email hay mật khẩu)                |
+------------------------------------------------------+
```
Sau khi đăng nhập, điều hướng theo vai trò (giáo viên vào S1, giáo vụ vào S2, tổ trưởng và hiệu trưởng vào danh sách chờ duyệt). Khi phiên hết hạn hoặc tải lại trang (F5, MVP chưa lưu phiên bền vững), người dùng quay về S0.

### S1 — Chat tạo đơn nghỉ (Giáo viên)
```
+------------------------------------------------------+
| Trường Mậu Lâm        [Thông báo 2]   GV: <tên>      |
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

### S2 — Bảng điều phối dạy thay (Giáo vụ)
```
+------------------------------------------------------------+
| Đơn chờ phân công (3)         Lọc: [Tuần này v] [Tổ v]     |
|------------------------------------------------------------|
| GV nghỉ   | Ngày  | Tiết ảnh hưởng | Tuần KT? | Trạng thái  |
| Toán-A    | 23/11 | 4 (lớp 8A,8B)  | CÓ       | Chờ chọn    |
|------------------------------------------------------------|
| Đề xuất người thay (lý do xếp hạng hiển thị)               |
| 1. GV B  - cùng tổ, rảnh cả 4 tiết, 12/18 tiết tuần        |
| 2. GV C  - cùng tổ, rảnh 3/4 tiết (trùng tiết 5)  [!]      |
| [Chốt người 1]  [Xem lịch]  [Chuyển xử lý tay]             |
+------------------------------------------------------------+
```

### S3 — Xác nhận / duyệt (HITL)
```
+------------------------------------------------------------+
| DUYỆT ĐƠN #123  (cấp 1 - Tổ trưởng)        Trạng thái: chờ |
|------------------------------------------------------------|
| Đơn: Nghỉ việc riêng 1 ngày, 23/11   Số dư sau: 7 ngày     |
| Cảnh báo: 4 tiết bị ảnh hưởng; CÓ tiết kiểm tra tuần này   |
| Phương án thay: GV B (chi tiết)                            |
| Trích dẫn chính sách: "…" [đã xác minh khớp văn bản]       |
| Kết quả tính toán: [xem log công cụ]                       |
|------------------------------------------------------------|
| [Duyệt]  [Từ chối]  [Yêu cầu sửa]   Ghi chú: [        ]    |
| Hệ thống chỉ ghi sau khi bạn bấm.                          |
+------------------------------------------------------------+
```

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
|  [Thử lại]  [Nhập tay]  [Chuyển giáo vụ]             |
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

### S7 — Phản hồi đề nghị dạy thay
```
+------------------------------------------------------+
| Bạn được đề nghị dạy thay                            |
| Lớp 8A, 8B | Tiết 1–4 | 23/11 | Môn Toán             |
| Tuần này bạn đang dạy 12/18 tiết                     |
| [Chấp nhận]   [Từ chối]  (nhắc lại sau 24h nếu chưa) |
+------------------------------------------------------+
```

## Ghi chú thiết kế
- S0 dùng chung cho mọi vai trò; trang nào người dùng được vào do bảng trang theo vai trò quyết định (`frontend/src/auth/access.ts`), không viết cứng trong từng màn.
- S3 phục vụ cả hai điểm xác nhận: gửi đơn (giáo viên) và duyệt (tổ trưởng, hiệu trưởng).
- Mọi màn hình kết quả hiển thị câu "đề xuất, cần người duyệt" và nêu giới hạn.
- S-08 (P1, điều chỉnh TKB khi phát sinh và lập TKB cả kỳ nếu còn thời gian) cần thêm màn hình cho giáo vụ; sẽ vẽ sau cổng G2 nếu S-08 được bắt đầu.
- Pack doanh nghiệp (BO-07 gốc) dùng lại S1, S3, S4, S5; không có S2 và S7.
