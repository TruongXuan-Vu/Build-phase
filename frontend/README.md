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
| `npm run dev` | Dev server, cổng 3000, gọi backend thật ở `VITE_API_URL` |
| `npm run dev:mock` | Dev server với dữ liệu mẫu trong trình duyệt, **không cần backend** |
| `npm run build` | Kiểm tra kiểu (`tsc -b`) rồi build ra `dist/` |
| `npm run lint` | ESLint |
| `npm test` | Vitest (một lần); `npm run test:watch` để chạy liên tục |

## Cấu trúc `src/`

```
pages/        mỗi route một file (LoginPage, HomePage, trang theo vai trò, 403, 404)
components/   thành phần dùng chung (Layout, CaseList)
auth/         AuthProvider, RequireRole (guard), access.ts (BẢNG TRANG THEO VAI TRÒ)
lib/          api.ts (lớp gọi API), session.ts (token), mock.ts (backend giả), config.ts
types/        kiểu theo schema backend (api.ts), khai báo biến môi trường (env.d.ts)
test/         setup và helper cho Vitest
App.tsx       nối route với màn hình
```

Test đặt cạnh file được test (`*.test.ts(x)`).

## Đăng nhập, phiên và phân quyền
- Màn Đăng nhập (S0) gọi `POST /auth/login`, rồi lấy người dùng hiện tại từ `GET /me`.
- **Access token chỉ giữ trong bộ nhớ** của trang, không ghi vào localStorage hay sessionStorage, để một lỗi XSS không mang được token đi. Tải lại trang (F5) không mất phiên: lúc đăng nhập backend đặt cookie httpOnly `p069_refresh` (JavaScript không đọc được, chỉ gửi tới `/api/v1/auth`); trang tải lại gọi `POST /auth/refresh` để lấy access token mới (`src/auth/AuthProvider.tsx`), và lớp API tự làm mới rồi gọi lại một lần khi access token hết hạn giữa chừng (`src/lib/api.ts`). Mặc định là cookie phiên (đóng trình duyệt là hết); Đăng xuất gọi `POST /auth/logout` để xóa cookie. Giao diện và API phải cùng site (vd `localhost:3000` với `localhost:8000`, hoặc cùng tên miền); khác site thì đặt `AUTH_COOKIE_SAMESITE=none` ở backend và chạy HTTPS. Chế độ mock không có cookie: tải lại là đăng nhập lại.
- Server trả 401 giữa chừng thì xóa phiên và đưa về `/login` kèm thông báo hết hạn.
- Trang nào vai trò nào được vào khai báo ở **một chỗ**: `src/auth/access.ts` (`PAGES`). Tên vai trò là chuỗi khớp `role` của backend (chưa chốt), không dùng enum; đổi vai trò chỉ sửa bảng này. Chặn trang bằng `RequireRole`: chưa đăng nhập thì về `/login`, sai vai trò thì hiện 403. Backend vẫn là nơi quyết định quyền thật; guard ở frontend chỉ để ẩn trang.
- **Quy trình v2** (ý kiến thành viên nhóm, chưa kiểm chứng với trường): vai trò `teacher`, `dept_head` (tổ trưởng), `bgh` (Ban Giám hiệu), `principal` (hiệu trưởng), `admin`; không còn `registrar`. Bảng trang hiện tại: tạo đơn (`/my-cases`) cho teacher, dept_head, bgh (hiệu trưởng xin nghỉ ngoài hệ thống); việc dạy thay (`/duties`, S7) cho teacher, dept_head; duyệt một bước (`/approvals`, S3) cho principal, bgh (tổ trưởng không duyệt); điều phối dạy thay (`/coordination`, S2) cho dept_head, principal, bgh; ủy quyền duyệt (`/delegations`, S8) cho principal (quản lý) và bgh (xem của mình). Các trang này mới là trang giữ chỗ.

## Chế độ mock
`npm run dev:mock` (hoặc `VITE_USE_MOCK=true`) chạy không cần backend: `src/lib/mock.ts` trả response hình dạng thật theo Quy trình v2 cho `/auth/login`, `/me`, `/cases` (tạo, gửi, hủy, xem), `/decision` (một bước), `/periods`, `/assignment`, `/report-done`, `/exemption`, `/exemption/resolve`, `/makeup`, `/substitutes` và `/delegations`, kể cả lỗi chuẩn (401/403/404/409/400) và lọc theo vai trò, tổ, cơ sở được ủy quyền. Bố trí dạy thay **theo từng tiết**: khi duyệt, ca sinh các tiết từ thời khóa biểu mẫu của người nghỉ (`TIMETABLE` trong `mock.ts`, giống seed của backend); không có thời khóa biểu thì một tiết đại diện. `assignments` bố trí một phần được, `period_ids` chọn tiết khi báo xong, xin miễn và xử lý xin miễn; trạng thái ca tổng hợp từ các tiết; trùng lịch hoặc người thay đang nghỉ báo 400; mỗi người thay xin miễn tối đa 1 lần mỗi ca (`exemptions_left`); báo hoàn thành chỉ tiết có ngày ≤ hôm nay (`setMockToday` để đổi ngày khi thử); xác nhận dạy bù cần `makeup_date`; người xin nghỉ không thấy lý do xin miễn. Màn S2/S3/S7 hiển thị theo tiết do M3/M4 làm. Dữ liệu nằm trong bộ nhớ. Mật khẩu chung của mọi tài khoản mẫu là `dev-only-password` (dữ liệu dev công khai); email: `teacher@demo.vn`, `teacher2@demo.vn`, `teacher_van@demo.vn`, `teacher_b@demo.vn`, `dept_head@demo.vn`, `dept_head_van@demo.vn`, `bgh@demo.vn` (có ủy quyền cho cơ sở A), `bgh_b@demo.vn` (chưa có ủy quyền), `principal@demo.vn`, `admin@demo.vn`. Bản build thường không chứa mã mock.

## Quy ước
- Biến môi trường phải bắt đầu bằng `VITE_` và **bị đóng gói vào mã gửi cho trình duyệt**: không đặt khóa bí mật trong `.env` của frontend. `.env*` bị git bỏ qua, chỉ `.env.example` được commit.
- Phiên bản gói được ghim chính xác trong `package.json` (`.npmrc` có `save-exact=true`); commit cả `package-lock.json`. Nâng phiên bản trong PR riêng.
- Backend trả lỗi dạng `{"error": {"code", "message", "fields?"}}`; `src/lib/api.ts` chuyển thành `ApiError` (`status`, `code`, `message`, `fields`). Mọi thao tác ghi gửi kèm `version` (xóa thì header `If-Match`); lệch thì `code === 'version_conflict'`.
- Triển khai Vercel: `vercel.json` đưa mọi đường dẫn về `index.html` để React Router hoạt động khi tải lại trang. Chưa deploy.
