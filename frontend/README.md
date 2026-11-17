# Frontend — P-069 Absence Agent

React + Vite + TypeScript + Tailwind, gói quản lý bằng npm. Ứng dụng một trang (SPA) nằm sau đăng nhập, gọi backend FastAPI qua `/api/v1`.

**Vì sao không Next.js:** backend là FastAPI riêng, ứng dụng nằm sau đăng nhập nên không cần SSR/SEO; Vite đơn giản hơn cho nhóm 4 người trong 6 tuần.

## Chạy

Cần Node >= 20.19 và npm.

```bash
cd frontend
npm install
cp .env.example .env     # chỉnh VITE_API_URL nếu backend không ở http://localhost:8000
npm run dev              # http://localhost:3000
```

Cổng 3000 được cố định (`strictPort`) để khớp `CORS_ORIGINS` mặc định của backend. Nếu cổng bận, Vite báo lỗi thay vì nhảy sang cổng khác (cổng khác sẽ bị CORS chặn).

| Lệnh | Việc |
|---|---|
| `npm run dev` | Dev server, cổng 3000 |
| `npm run build` | Kiểm tra kiểu (`tsc -b`) rồi build ra `dist/` |
| `npm run lint` | ESLint |
| `npm test` | Vitest (một lần); `npm run test:watch` để chạy liên tục |

## Cấu trúc `src/`

```
pages/        mỗi route một file (HomePage, NotFoundPage)
components/   thành phần dùng chung (Layout)
lib/          config, sau này là lớp gọi API
types/        kiểu dùng chung, khai báo biến môi trường (env.d.ts)
test/         setup cho Vitest
App.tsx       khai báo route tập trung
```

Test đặt cạnh file được test (`*.test.ts(x)`).

## Quy ước
- Biến môi trường phải bắt đầu bằng `VITE_` và **bị đóng gói vào mã gửi cho trình duyệt**: không đặt khóa bí mật trong `.env` của frontend. `.env*` bị git bỏ qua, chỉ `.env.example` được commit.
- Phiên bản gói được ghim chính xác trong `package.json` (`.npmrc` có `save-exact=true`); commit cả `package-lock.json`. Nâng phiên bản trong PR riêng.
- Backend trả lỗi dạng `{"error": {"code", "message", "fields?"}}`; lớp gọi API (PR sau) sẽ chuyển thành một kiểu lỗi duy nhất.
- Triển khai Vercel: `vercel.json` đưa mọi đường dẫn về `index.html` để React Router hoạt động khi tải lại trang. Chưa deploy.
