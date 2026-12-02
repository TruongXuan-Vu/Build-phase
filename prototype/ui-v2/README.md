# Bản thử giao diện v2: Trợ lý dạy thay (AI-first)

Bản thử bấm được, có kịch bản sẵn: không gọi LLM, không có backend. Mọi "suy nghĩ" của trợ lý là kịch bản cố định chạy trên dữ liệu đã ẩn danh trong `src/data/school.json`.

## Chạy

```bash
npm install && npm run dev
```

Mở http://127.0.0.1:5273/ (cổng cố định). Ở góc phải thanh trên cùng có nút **DEV** để đổi vai trò (giáo viên, tổ trưởng, phó hiệu trưởng, hiệu trưởng, quản trị), trạng thái màn hình (đang tải, trống, trợ lý lỗi, người khác đã xử lý) và kiểu xem phương án (cover flow 3D hoặc phẳng). Nút này chỉ dành cho người làm thử, không thuộc sản phẩm.

Mỗi trạng thái đều mở thẳng được bằng địa chỉ, ví dụ:

- `?role=vice&flow=leave&step=submitted`: phó hiệu trưởng duyệt gói nghỉ
- `?role=teacher&cover=pending|accepted|declined|asking`: giáo viên được tổ trưởng phân công dạy thay (xác nhận, hoặc từ chối kèm lý do; không trả lời thì coi như nhận). Đây là việc của mọi giáo viên, không phải vai riêng
- `?role=teacher&flow=leave&step=draft&detail=current`: bản nháp sửa được (loại nghỉ, ngày, buổi / từng tiết, lý do); thêm `&day=1` đổi ngày, `&half=am` nghỉ buổi sáng, `&cert=1` đã nộp giấy khám
- `&step=submitted&detail=current`: giáo viên rút đơn; `&step=committed&cancel=1`: xin hủy nghỉ chờ phó hiệu trưởng; `&withdrawn=1`: đơn đã rút
- `?role=vice&flow=leave&step=submitted`: còn tiết ngoại lệ thì nút là "Duyệt 3 tiết, chờ tổ trưởng 1 tiết"; "Trả lại cho tổ trưởng" bắt buộc ghi lý do
- `?role=head&flow=leave&step=submitted&ret=1`: gói bị trả lại; `&step=committed&held=1`: tiết phó hiệu trưởng giữ lại chờ tổ trưởng chốt
- `?role=head&view=leave&cover=declined&ask=1`: tiết ngày mai đã phân công, chờ xác nhận (tiết hôm nay thì "Phân công (gấp)", không chờ xác nhận)
- `?role=teacher&view=timetable&peek=6D`: giáo viên xem lịch một lớp
- `?login=1`: màn đăng nhập (email tổ trưởng có 2 vai trò nên được hỏi chọn vai; đổi vai và đăng xuất ở menu tài khoản)
- `?role=teacher&flow=leave&step=committed&detail=current&mk=open&handover=draft`: dạy bù chưa có giờ, ghi chú bàn giao do trợ lý tách từ giáo án
- `?role=teacher&view=approve&cover=exempt`: đã nhận dạy thay rồi xin miễn; `?role=head&view=leave&noshow=1`: người thay vắng, tiết quay lại cần người
- `?role=principal&flow=leave&step=submitted`: Hiệu trưởng duyệt đơn như Phó hiệu trưởng (không có ủy quyền duyệt)
- `?role=vice&view=audit`: Nhật ký (lọc, xuất CSV); `?role=teacher&view=audit`: trang không có quyền
- `?role=admin&flow=import&step=applied&change=proposed`: sửa dữ liệu qua trợ lý sau khi đã nạp
- `&confirm=submit`: trợ lý hỏi xác nhận trước khi gửi đơn; `&mem=0`: trợ lý chưa nhớ gì
- `?role=admin&flow=import&step=review`: quản trị nhập file
- `?state=conflict`, `?plans=flat`, `?instant=1` (tắt chuyển động), `?dev=0` (ẩn nút DEV)

## Kiểm tra

| Lệnh | Việc làm | Kết quả |
|---|---|---|
| `npm run build` | kiểm kiểu TypeScript và đóng gói | `dist/` |
| `npm run shots` | chụp mọi luồng ở 1440px và 390px, dò tràn chữ và vùng chạm nhỏ | `screenshots/*.png`, `screenshots/manifest.json` |
| `npm run a11y` | tính tương phản (theo lớp chồng thật), bàn phím, focus, dialog, giảm chuyển động/trong suốt, vùng chạm | `screenshots/a11y-report.md` |
| `npm run test:resize` | kéo, phím mũi tên, Home/End, bấm đúp trên thanh chia khung chat | in ra độ rộng sau mỗi bước |

`shots`, `a11y` và `test:resize` cần `npm run dev` đang chạy và Chrome ở `/usr/bin/google-chrome-stable`.

## Giao diện

Mọi màu, bán kính, độ mờ nằm trong **`src/tokens.css`**. Đổi theme chỉ cần sửa file đó. Mô tả đầy đủ ở `../../docs/ui-v2.md`.

## Dữ liệu

`src/data/school.json` sinh từ file thật của trường bằng script cục bộ `data/ui_v2_gen/gen.py` (thư mục `data/` không nằm trong git). Mọi tên người là tên **bịa**, tên trường là tên giả, ghi chú cá nhân đã bỏ. Muốn sinh lại (cần file gốc trên máy):

```bash
cd ../.. && .venv/bin/python -I data/ui_v2_gen/gen.py && .venv/bin/python -I data/ui_v2_gen/leak.py
```

`leak.py` phải báo 0 trước khi dùng dữ liệu mới.

Ảnh giới thiệu ở màn đăng nhập (`public/login/*.jpg`) chụp từ chính bản thử: `node scripts/login-assets.mjs` (cần `npm run dev`). Chụp lại khi giao diện đổi.
