# Giao diện v2: Trợ lý dạy thay

Màn hình cho API v2 ở `src/`. Server giữ toàn bộ trạng thái: giao diện chỉ hiện thẻ, thời khóa biểu và những nút mà server cho phép. Trợ lý trả lời bằng LLM thật, cấu hình trong `.env` ở gốc repo.

Bản thử cũ chạy bằng kịch bản dựng sẵn, không cần backend, còn ở nhánh `feat/ui-v2-prototype`.

## Chạy

```bash
make dev    # ở gốc repo: Postgres, dữ liệu mẫu, API :8000, giao diện :5273
```

Mở http://localhost:5273. Tài khoản mẫu in ra ở cuối lệnh, mật khẩu chung `dev-only-password`. Vite chuyển `/api` và `/health` về `127.0.0.1:$API_PORT` (mặc định 8000), nên trình duyệt chỉ thấy một địa chỉ.

## Cấu trúc

| Thư mục | Việc |
|---|---|
| `src/api` | gọi API, tự làm mới phiên khi gặp 401, đọc luồng SSE; `schema.ts` sinh từ OpenAPI của server |
| `src/cards` | vẽ thẻ và nút từ dữ liệu server trả về, gửi đúng `path`, `method`, `body_template` của nút |
| `src/chat` | khung Trợ lý: `/chat/stream`, câu hỏi chờ xác nhận, trí nhớ |
| `src/web`, `src/mobile` | các trang và khung của máy tính, điện thoại |
| `src/tokens.css` | màu, bán kính, độ mờ; mô tả ở `../../docs/ui-v2.md` |

API đổi thì chạy `npm run gen:api`; `npm run build` báo chỗ giao diện lệch với API.

## Kiểm tra

| Lệnh | Việc làm |
|---|---|
| `npm run build` | kiểm kiểu và đóng gói |
| `npm test` | test các hàm gọi API, đọc SSE, điền nút |
| `npm run e2e` | trình duyệt thật và LLM thật: xin nghỉ bằng một câu, tổ trưởng chọn người, Ban Giám hiệu duyệt, người dạy thay xác nhận trên điện thoại, nhật ký, đăng xuất |
| `npm run screens` | mở mọi trang của năm vai ở 1440px và 390px, dò tràn ngang, nút không tên, vùng chạm dưới 44px, lỗi console; lưu ảnh |
| `npm run a11y` | tính tương phản, kiểm bàn phím, tiêu điểm, hộp thoại, giảm trong suốt |
| `npm run test:resize` | thanh đổi độ rộng khung chat |

Trừ `build` và `test`, các lệnh cần `make dev` đang chạy và Chrome. Đổi cổng bằng `UI_PORT`, đổi trình duyệt bằng `CHROME`, đổi chỗ lưu ảnh bằng `SHOTS`. `npm run e2e` **tạo đơn thật** trong database đang chạy.

Ảnh ở màn đăng nhập (`public/login/*.jpg`) chụp từ trường mẫu bằng `node scripts/login-assets.mjs`.
