# Weekly Journal — Team P-069 (G18 / T069)

> Ghi lại mỗi tuần: học được gì, khó khăn gì, quyết định gì, kế hoạch tiếp.

**Cách đánh số tuần và nguồn dữ liệu (điền ngày 17/11/2026, cập nhật trạng thái PR ngày 18/11/2026 theo review của PR #16):**
- Tuần tính theo lịch, mỗi tuần 7 ngày kể từ commit đầu tiên của repo (05/11/2026). Ngày chính thức bắt đầu và kết thúc của 6 tuần còn chờ ban tổ chức và mentor (PRD, Known Ambiguities #5), nên "Tuần N" ở đây có thể lệch với cột W trong `docs/phan-cong.md`. Hạn G2 ghi trong `docs/phan-cong.md` là 22/11/2026.
- **Mục tiêu** lấy theo cột tuần (W1, W2, W3...) của `docs/phan-cong.md`. **Đã hoàn thành** chỉ liệt kê PR đã merge (kèm link); PR đang mở và nhánh chưa push ghi riêng.
- **Khó khăn & Giải pháp** và **Quyết định** chỉ gồm điều có bằng chứng trong repo hoặc trên PR. Việc ngoài repo (phỏng vấn, survey, gặp trường, họp nhóm) không có bằng chứng nên để "(cần nhóm bổ sung)".
- Link PR: `https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/<số>`.

---

## Week 1: 05/11/2026 - 11/11/2026

### Mục tiêu tuần này
Theo `docs/phan-cong.md` (cột W1):
- [ ] T-001 Project Charter và quy chế nội bộ
- [ ] T-002 Repo: nhánh `develop`, bảo vệ `main`, CI, hook AI log, README
- [ ] T-003 Kiến trúc, ontology YAML, API contract
- [ ] T-004 Chốt tên LLM model (pin) và embedding local 384 chiều
- [ ] T-005 Gặp trường đối tác và xin giấy giới thiệu từ mentor
- [ ] T-006, T-007, T-008 Mẫu đồng ý, lịch phỏng vấn, phỏng vấn dự phòng, bộ câu hỏi phỏng vấn
- [ ] T-010 Đăng ký tài khoản free và `.env` (không commit `.env`)

### Đã hoàn thành
- Repo được khởi tạo từ template của khóa học (commit `6657b2c`, 05/11).
- Các việc còn lại của tuần này: chưa có bằng chứng trong repo (cần nhóm bổ sung những việc đã làm ngoài repo, ví dụ T-001, T-005 đến T-007, T-010).

### Khó khăn & Giải pháp
| Khó khăn | Giải pháp | Kết quả |
|----------|-----------|---------|
| (cần nhóm bổ sung) | | |

### Bài học
- (cần nhóm bổ sung)

### Kế hoạch tuần sau
- [x] Đưa brief, PRD, ui-flow, phân công vào repo qua PR (T-011, Gate 1): xong ngày 15/11 (PR #2)
- [x] Kiến trúc, ontology, API contract (T-003): PR #4 xong ngày 16/11, PR #5 xong ngày 17/11
- [ ] Phỏng vấn, survey (T-005 đến T-009): chưa có bằng chứng trong repo

---

## Week 2: 12/11/2026 - 18/11/2026

### Mục tiêu tuần này
Theo `docs/phan-cong.md` (cột W2, cộng việc W1 chưa xong):
- [x] T-011 Gate 1: brief, PRD, ui-flow vào repo qua PR đã merge
- [ ] T-009 Đặt ngưỡng X và gửi survey (≥ 50 phản hồi): chưa có bằng chứng trong repo
- [ ] T-012 Cổng G0 chốt phạm vi: chưa có bằng chứng trong repo
- [ ] T-013 Langfuse và khung eval harness (P1): chưa có bằng chứng trong repo
- [x] T-003 Kiến trúc, ontology, API contract (việc W1 hoàn thành trong tuần này)
- Việc W3 đã bắt đầu sớm: T-014 lõi backend, T-036 nền frontend, T-041 backend Quy trình v2 (xem bên dưới)

### Đã hoàn thành
PR đã merge vào `develop` (12 PR từ đầu đến nay, đã đủ ngưỡng ≥ 10 PR đã merge của G2):
- PR [#2](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/2) (15/11): brief, PRD, ui-flow, phân công, README cho Gate 1.
- PR [#3](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/3) (15/11): hoàn thiện `docs/phan-cong.md`.
- PR [#4](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/4) (16/11): sơ đồ kiến trúc, điền tên thành viên trong README.
- PR [#5](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/5) (17/11): ontology, API contract, schema pack YAML (T-003), đồng bộ với code và theo Quy trình v2.
- PR [#7](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/7) (17/11): Postgres pgvector và Redis trong compose, Python 3.12, cấu hình DB/Redis.
- PR [#8](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/8) (17/11): định dạng lỗi chung và helper khóa version theo API contract (kèm che lỗi 5xx).
- PR [#9](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/9) (17/11): khởi tạo frontend React + Vite, Tailwind, router, khung test.
- PR [#10](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/10) (17/11): frontend API client, đăng nhập, chặn trang theo vai trò, chế độ mock.
- PR [#11](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/11) (17/11): phân công, ui-flow, PRD, brief, README theo Quy trình v2.
- PR [#12](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/12) (17/11): bảng `audit_log` chỉ thêm, trigger chặn UPDATE/DELETE/TRUNCATE, nền DB và Alembic.
- PR [#13](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/13) (17/11): engine chuyển trạng thái ca xin nghỉ theo Quy trình v2.
- PR [#14](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/14) (17/11): đăng nhập JWT, bảng users, `get_current_user`, `require_roles`.

Đang chờ review (chưa merge): PR [#15](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/15) (Pack Loader YAML, T-026 phần lõi), PR [#16](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/16) (WORKLOG và JOURNAL), PR [#17](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/17) (cơ sở và ủy quyền duyệt), PR [#18](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/18) (ca nghỉ và duyệt một bước, xếp chồng lên #17), PR [#19](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/19) (bố trí dạy thay, xin miễn, dạy bù, xếp chồng lên #18), PR [#6](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/6) (`develop` vào `main`).

Đã làm nhưng chưa push (nhánh local): bộ câu hỏi phỏng vấn (`docs/interview-guide`). Backend Quy trình v2 và Pack Loader đã có PR (#15, #17, #18, #19).

Phần của M2, M3, M4 trong tuần này: (cần thành viên bổ sung việc đã làm ngoài các PR trên).

### Khó khăn & Giải pháp
| Khó khăn | Giải pháp | Kết quả |
|----------|-----------|---------|
| CI GitHub Actions không chạy trên PR vào `develop` do lỗi billing | Chạy ruff, pytest, lint, test, build ở máy trước khi commit; ghi rõ "Chưa kiểm tra: CI" trong mô tả PR | Chưa xử lý được nguyên nhân billing; mô tả PR #11 ghi nhận. (cần nhóm bổ sung hướng xử lý) |
| Quy trình duyệt trong tài liệu gốc (tổ trưởng duyệt cấp 1, giáo vụ chốt người thay, duyệt hai cấp theo số ngày) bị góp ý trên PR T-003 | Đổi sang Quy trình v2: duyệt một bước theo cơ sở, hiệu trưởng hoặc BGH được ủy quyền; tổ trưởng bố trí dạy thay hoặc dạy bù; người thay không từ chối tùy ý. Cập nhật ontology, API contract, pack-schema, PRD, ui-flow, phân công; thêm bảng cơ sở và ủy quyền ở backend | PR #5 merged 17/11; PR #11 và các PR backend đang chờ review. Quy trình v2 là ý kiến thành viên nhóm, chưa kiểm chứng với trường (PRD, Known Ambiguities #9) |
| Frontend ban đầu ghi Next.js, trong khi backend là FastAPI riêng, không cần SSR | Đổi sang React + Vite + TypeScript + Tailwind (SPA sau đăng nhập), cập nhật README, PRD, sơ đồ kiến trúc | PR #9 merged 17/11 (commit `c7d19c4`, `4922c77`) |
| Một nhánh backend lớn (khoảng 60 file thay đổi) khó review | Tách thành PR nhỏ theo chức năng (audit log, engine, đăng nhập, rồi cơ sở và ủy quyền, ca nghỉ, dạy thay); migration viết lại thành chuỗi tuyến tính; nhánh gốc `feature/case-fsm` giữ làm bản sao lưu | PR #12, #13, #14 đã merge 17/11; ba PR còn lại (#17, #18, #19) đang chờ review, xếp chồng nhau. Trước đó đã tách #7 và #8 |
| Góp ý review ngày 17/11 (cổng db/redis mở ra mạng ngoài, lỗi 5xx lộ chi tiết, phân quyền trang chưa khớp quy trình, thiếu cờ chống gọi `onUnauthorized` nhiều lần, giới hạn số lần xin miễn) | Sửa từng góp ý bằng commit nhỏ có test | `6ec7324`, `9d497a8`, `f59bab0`, `c2f7036`, `9ba38e2`; PR #7, #8 merged |

### Quyết định quan trọng
- **Quy trình v2** (duyệt một bước theo cơ sở, ủy quyền BGH, bỏ vai trò giáo vụ): `docs/ontology.md`, `docs/api-contract.md`, `docs/pack-schema.md`, PR [#5](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/5), PR [#11](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/11).
- **Frontend React + Vite, không dùng Next.js**: `docs/prd.md` mục 8, PR [#9](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/9).
- **S-08 (điều chỉnh TKB) ở mức P1, làm 2 giai đoạn**, là việc đầu tiên bị cắt nếu trễ: PR [#2](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/2), `docs/prd.md`, `docs/phan-cong.md`.
- **Khóa lạc quan bằng `version` và định dạng lỗi chung** cho mọi thao tác ghi: `docs/api-contract.md`, PR [#8](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/8).
- **Cấu hình quy chế bằng pack YAML, không sửa code lõi** (XD-01): `docs/pack-schema.md`, PR [#15](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/15) (đang chờ review).
- **Chia màn hình frontend theo người** (M1: S0; M2: S1, S4, S5; M3: S2, S6, S7, S8; M4: S3, khung chung, thông báo): `docs/phan-cong.md`, PR [#11](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/11).
- **Tách PR lớn thành PR nhỏ, mỗi PR một việc**: PR #12, #13, #14 (đã merge) và PR #17, #18, #19 xếp chồng.

### Bài học
- (cần nhóm bổ sung)

### Kế hoạch tuần sau
- [ ] Merge PR #15, #16, #17, #18, #19 theo thứ tự (#18 và #19 xếp chồng lên #17); PR #6 (`develop` vào `main`) khi nhóm quyết định
- [ ] Mở PR bộ câu hỏi phỏng vấn (T-008); Pack Loader (T-026) đã có PR #15
- [ ] Nối pack vào engine và router duyệt
- [ ] Xử lý lỗi billing GitHub Actions để CI chạy lại
- [ ] Phần của M2, M3, M4 theo `docs/phan-cong.md`: (cần nhóm bổ sung)

---

## Week 3: 19/11/2026 - 25/11/2026

> Tuần này chưa bắt đầu tại thời điểm điền (17/11/2026): chỉ có mục tiêu theo kế hoạch, chưa có kết quả.

### Mục tiêu tuần này
Theo `docs/phan-cong.md` (cột W3), và cổng G2 (hạn 22/11/2026 theo phân công):
- [ ] T-014 Slice BO-07: lõi backend (state machine, RBAC, audit cơ bản)
- [ ] T-015 Slice BO-07: intake, RAG trích dẫn, chat UI
- [ ] T-016 Slice BO-07: tính số dư (C-03) và pack doanh nghiệp (cấu hình)
- [ ] T-017 Slice BO-07: màn hình HITL v1
- [ ] T-018 Deploy staging (Render, Vercel)
- [ ] T-019 Cổng G1: demo BO-07 và đo tốc độ

### Đã hoàn thành
-

### Khó khăn & Giải pháp
| Khó khăn | Giải pháp | Kết quả |
|----------|-----------|---------|
| | | |

### Bài học
- (cần nhóm bổ sung)

### Kế hoạch tuần sau
-

---

<!-- Tiếp tục copy block trên cho Week 4, 5, 6 -->
