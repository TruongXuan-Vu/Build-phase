# Worklog — Team P-069 (G18 / T069)

> Ghi lại tất cả công việc đã làm theo ngày. Ai làm gì, kết quả gì.

**Nguồn dữ liệu (điền ngày 17/11/2026, cập nhật trạng thái PR ngày 18/11/2026):** chỉ lấy từ bằng chứng có trong repo và trên GitHub: `git log --all` (tác giả, ngày, mã commit), `gh pr list --state all` và các review/comment trên PR, nội dung `docs/`. Ngày tính theo giờ UTC của GitHub.
- **Cột Output:** link PR hoặc mã commit. Mã commit của nhánh chưa push chỉ có trong máy của người làm; nhánh đó được ghi rõ "chưa push".
- **Cột Time:** chỉ điền khi `docs/phan-cong.md` có số giờ ước lượng cho đúng task đó và ghi "ước lượng" (không phải giờ làm thực tế); còn lại để "–". Mỗi task chỉ ghi giờ ở một dòng.
- **Tên thành viên:** README chưa có cột GitHub của M2, M3, M4, nên các tài khoản GitHub khác ngoài `Sz3RO` được ghi bằng tên tài khoản. Riêng `dungtran16042003-afk` tự nhận là M4 trong review PR #16 nên được ghi là M4; `TruongXuan-Vu` và `hann1holic` chưa được gán vào M2 hay M3, nhóm xác nhận rồi sửa.
- **Việc ngoài repo** (phỏng vấn, survey, gặp trường, đăng ký tài khoản, họp nhóm) không có bằng chứng trong repo nên không tự điền. Mục "(cần thành viên bổ sung)" ở ngày 17/11 dành cho M2, M3, M4.

---

## 2026-11-05

| Member | Task | Status | Output | Time |
|--------|------|--------|--------|------|
| Mentor (template) | Khởi tạo repo từ template của khóa học | ✅ Done | commit `6657b2c` | – |

**Tổng kết ngày:** Repo được tạo từ template; chưa có hoạt động nào của nhóm trong repo.

---

## 2026-11-15

| Member | Task | Status | Output | Time |
|--------|------|--------|--------|------|
| Vũ Văn Trường (Sz3RO) | T-011: Gate 1, đưa brief, PRD, ui-flow, phân công, README vào repo qua PR; thu hẹp rồi đưa lập TKB cả kỳ trở lại làm S-08 (P1, 2 giai đoạn) | ✅ Done | PR #2 (đã merge; PR #1 cùng nội dung đã đóng và thay bằng #2); commit `158d2c4`, `5fcded5`, `d542f4d` | 6h (ước lượng, T-011) |
| TruongXuan-Vu (GitHub) | Hoàn thiện `docs/phan-cong.md` | ✅ Done | PR #3 (đã merge), commit `69181c0` | – |
| TruongXuan-Vu (GitHub) | Review PR #2 | ✅ Done | Approved PR #2 | – |
| Vũ Văn Trường (Sz3RO) | Review PR #3 | ✅ Done | Approved PR #3 | – |

**Tổng kết ngày:** Gate 1 docs vào `develop`: brief, PRD, ui-flow, phân công, README (PR #2, #3 merged).

---

## 2026-11-16

| Member | Task | Status | Output | Time |
|--------|------|--------|--------|------|
| Vũ Văn Trường (Sz3RO) | T-003: sơ đồ kiến trúc, điền tên thành viên trong README, ontology + API contract + schema pack YAML (bản nháp) | ✅ Done (PR #4 đã merge ngày 16/11; PR #5 mở ngày 16/11, merge ngày 17/11) | PR #4, PR #5; commit `8205a0d`, `caaec3c`, `7032a15`, `d527122` | 6h (ước lượng, T-003 phần Lead; cả nhóm 18h) |
| TruongXuan-Vu (GitHub) | Review PR #4 | ✅ Done | Approved PR #4 | – |
| hann1holic (GitHub) | Mở PR `develop` vào `main` | 🔄 WIP | PR #6 (đang mở) | – |

**Tổng kết ngày:** Kiến trúc và hợp đồng API vào `develop` (PR #4 merged); PR T-003 (#5) chờ review.

---

## 2026-11-17

| Member | Task | Status | Output | Time |
|--------|------|--------|--------|------|
| Vũ Văn Trường (Sz3RO) | T-003: đồng bộ ontology, API contract, pack-schema với code; theo Quy trình v2 (duyệt một bước theo cơ sở, ủy quyền BGH); sửa theo review | ✅ Done | PR #5 (đã merge); commit `bb5e1c3`, `198882e`, `05135ef`, `7dd4c74`, `a3ebf91`, `c2f7036` | – |
| Vũ Văn Trường (Sz3RO) | Hạ tầng và lõi lỗi: Postgres + Redis trong compose, Python 3.12, định dạng lỗi chung, khóa version; sửa theo review (cổng chỉ mở cho 127.0.0.1, che lỗi 5xx) | ✅ Done | PR #7, PR #8 (đã merge); commit `61e50d1`, `8a35135`, `6ec7324`, `9d497a8` | – |
| Vũ Văn Trường (Sz3RO) | T-036: nền frontend React + Vite + TypeScript + Tailwind (đổi từ Next.js), API client, đăng nhập (S0), phiên, chặn trang theo vai trò, chế độ mock | ✅ Done (PR #9 và PR #10 đã merge) | PR #9, PR #10; commit `4922c77`, `c7d19c4`, `be65f32`, `df4938a`, `e18d4e8`, `f59bab0` | 12h (ước lượng, T-036) |
| Vũ Văn Trường (Sz3RO) | T-014, T-020: lõi backend, tách PR lớn thành PR nhỏ: audit log chỉ thêm, engine chuyển trạng thái Quy trình v2, đăng nhập JWT + RBAC | 🔄 WIP (PR #12, #13, #14 đã merge; còn phần ca nghỉ và bố trí dạy thay ở PR #17, #18, #19) | PR #12, #13, #14; commit `2541c82`, `696dd52`, `f444146`; bản sao lưu toàn bộ backend: nhánh `feature/case-fsm` (commit `ad7e82c`) | 24h + 24h (ước lượng, T-014 và T-020) |
| Vũ Văn Trường (Sz3RO) | T-041: backend Quy trình v2: cơ sở, ủy quyền duyệt, duyệt một bước, bố trí / xin miễn / dạy bù | 🔄 WIP (3 PR xếp chồng đang chờ review) | PR #17 (cơ sở, ủy quyền), PR #18 (ca nghỉ, duyệt một bước), PR #19 (bố trí dạy thay, xin miễn, dạy bù) | 8h (ước lượng, T-041) |
| Vũ Văn Trường (Sz3RO) | T-026 (phần lõi): Pack Loader YAML, pack Trường và pack doanh nghiệp tối thiểu | 🔄 WIP (PR #15 đang chờ review; chưa đo K9) | PR #15; commit `3ce38f5`, `b690883` | 6h (ước lượng, T-026) |
| Vũ Văn Trường (Sz3RO) | T-008 (phần Lead): bộ câu hỏi phỏng vấn theo giả định Quy trình v2 | 🔄 WIP (chưa push) | nhánh `docs/interview-guide` (commit `33cb9c8`) | – |
| Vũ Văn Trường (Sz3RO) | Cập nhật tài liệu theo Quy trình v2: phân công (T-040, T-041), ui-flow (S8), PRD, brief, README | ✅ Done (PR #11 đã merge) | PR #11; commit `9a44f51`, `01c838b`, `9b430f7`, `9ba38e2`, `ed045ca`, `9af7a8f` | – |
| Vũ Văn Trường (Sz3RO) | Trả lời review trên PR #5, #7, #8, #10, #11 và sửa theo góp ý | ✅ Done | comment trên các PR; commit `6ec7324`, `9d497a8`, `f59bab0`, `c2f7036`, `9ba38e2` | – |
| TruongXuan-Vu (GitHub) | Review PR #5, #6, #7, #8 | ✅ Done | Approved cả 4 PR | – |
| hann1holic (GitHub) | Review PR #5, #7, #8, #10 | ✅ Done | Comment trên 4 PR (vai trò và cơ cấu tổ chức, cổng Postgres/Redis, lộ lỗi 5xx, phân quyền trang) | – |
| Sz3RO (ghi nhận) | CI GitHub Actions không chạy trên PR vào `develop` | ❌ Blocked | ghi trong mục "Chưa kiểm tra" của mô tả PR #11: lỗi billing GitHub Actions | – |
| M2 — Vũ Xuân Trường | (cần thành viên bổ sung) | – | (cần thành viên bổ sung) | – |
| M3 — Lê Huy Anh | (cần thành viên bổ sung) | – | (cần thành viên bổ sung) | – |
| M4 — Nguyễn Tấn Dũng (dungtran16042003-afk) | Review chéo T-034 các PR #5, #7–#12, #15 | ✅ Done | Comment trên PR #5, #7, #8, #9, #10, #11; Approved PR #9, #12, #15 (và PR #16) | – |

**Tổng kết ngày:** `develop` nhận thêm PR #5, #7, #8, #9, #10, #11, #12, #13, #14 (tổng 12 PR đã merge từ đầu đến nay: #2, #3, #4, #5, #7 đến #14; đã đủ ngưỡng ≥ 10 của G2). Mở thêm PR #15 đến #19 (Pack Loader, WORKLOG/JOURNAL, backend tách nhỏ xếp chồng). Quy trình duyệt đổi sang v2 sau góp ý trên PR T-003.

---

<!-- Format: copy block trên cho mỗi ngày làm việc -->
