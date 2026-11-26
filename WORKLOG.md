# Worklog — Team P-069 (G18 / T069)

> Ghi lại tất cả công việc đã làm theo ngày. Ai làm gì, kết quả gì.

**Nguồn dữ liệu (điền ngày 17/11/2026, cập nhật trạng thái PR ngày 18/11/2026, bổ sung các ngày 18–20/11 vào ngày 21/11/2026):** chỉ lấy từ bằng chứng có trong repo và trên GitHub: `git log --all` (tác giả, ngày, mã commit), `gh pr list --state all` và các review/comment trên PR, nội dung `docs/`. Ngày tính theo giờ UTC của GitHub.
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

## 2026-11-18

| Member | Task | Status | Output | Time |
|--------|------|--------|--------|------|
| Vũ Văn Trường (Sz3RO) | Merge Pack Loader và WORKLOG/JOURNAL; merge backend Quy trình v2 sau khi sửa theo review (ràng buộc rank, duyệt đồng thời, migration 0003, ủy quyền chồng nhau) | ✅ Done | PR #15, #16 (02:27), PR #17, #18, #19 (04:21–04:22); commit `7861828`, `1006830`, `fd11657`, `489bb84`, `1126b18` | – |
| Vũ Văn Trường (Sz3RO) | T-042: bố trí người dạy thay theo từng tiết (`period_fsm`, `case_periods`, migration 0006); giới hạn xin miễn, `makeup_date`, báo xong theo ngày, ẩn lý do xin miễn (migration 0007) | ✅ Done (PR #20 đóng, gộp vào PR #27) | commit `2986145`, `38e15e2`, `2190c1e`, `3ed9233`, `a2b3adf`, `57e58f1`, `4c58a0a` | 8h (ước lượng, T-042) |
| Vũ Văn Trường (Sz3RO) | `/chat` bắt buộc đăng nhập, nối pack YAML vào engine duyệt, CI cho PR vào `develop` (Python 3.12, job frontend), thu hồi ủy quyền an toàn khi đồng thời | ✅ Done (PR #22 đóng, gộp vào PR #27) | commit `77ef372`, `3f3ed1b`, `2d9af98`, `6f6ff68`, `4ac06f3` | – |
| Vũ Văn Trường (Sz3RO) | T-043: hợp đồng thẻ, card builder, `GET /threads`, `/cases/{id}/cards`, `POST /chat/stream` (SSE); sửa theo review | ✅ Done (PR #24 đóng, gộp vào PR #27) | commit `00495fc`, `2d9c16f`, `b8d6a98`, `b7a24d8`, `7b27afe`, `6ab1245`, `d11bfdf` | 10h (ước lượng, T-043) |
| Vũ Văn Trường (Sz3RO) | Nạp TKB thật đã ẩn danh (.xls), TKB có khoảng hiệu lực và một tiết nhiều giáo viên (migration 0008); gợi ý người dạy thay tất định S-02 đến S-04 nối vào thẻ phương án | ✅ Done (PR #25 đóng, gộp vào PR #27) | commit `f1aa5d6`, `316e55c`, `cb40a3b`, `a299e1f` | – |
| Vũ Văn Trường (Sz3RO) | Gộp toàn bộ ứng dụng: RAG quy chế (e5-small + Chroma, rơi về từ khóa), Trợ lý chỉ đọc (luật offline, verifier trích dẫn, guardrail từ chối ghi), quy tắc trường 18/11, eval 124 ca, màn Trợ lý theo luồng, chọn vai trò, nhật ký, ủy quyền, danh bạ | ✅ Done (PR #27 merge 17:54) | PR #27; commit `7bc296f`, `8d25281`, `23680e0`, `3b90ba1`, `0129924`, `40bfe6f`, `42bc758` | – |
| Vũ Văn Trường (Sz3RO) | Viết lại ui-flow theo khung Trợ lý, chia lại phân công (thêm T-042..T-046) | ✅ Done (PR #21 mở 18/11, merge 19/11) | PR #21; commit `bc44b9a`, `76e39d0` | – |
| hann1holic (GitHub) | Trang điều phối, ủy quyền, phân công (frontend); dữ liệu TKB mẫu và ca đánh giá dạy thay; đặc tả S-01–S-04 cho Pack Trường | ❌ Chưa vào `develop` (PR #23 đóng ngày 20/11 vì xung đột, nhánh vẫn giữ) | PR #23; commit `66e5af2`, `7a0556b`, `39e753f` | – |
| Nguyễn Tấn Dũng (dungtran16042003-afk) | T-016: C-03 đếm ngày làm việc theo lịch lễ 2026, kiểm tra số dư phép, tool cho agent, pack doanh nghiệp | ❌ Chưa vào `develop` (PR #26 đóng ngày 20/11 vì xung đột, nhánh vẫn giữ). Phần số dư phép và đếm ngày đang chạy trên `develop` đến từ PR #27 | PR #26; commit `6764ad3`, `6973a28`, `6acc023` | – |
| Nguyễn Tấn Dũng (dungtran16042003-afk) | Review chéo T-034 | ✅ Done | Approved PR #17, #18, #19; comment trên PR #23 | – |
| hann1holic (GitHub) | Review chéo T-034 | ✅ Done | Comment trên PR #17, #18, #19 | – |
| Nguyễn Tấn Dũng (M4) | Rà soát phụ đề và bản tổng kết 4 buổi phỏng vấn ghi ngày 17/11 (T-007, T-008, T-012) | ✅ Done (tài liệu nhóm, **chưa có trong repo**) | Báo cáo rà soát ngày 18/11: chỉ ra 1 câu ngược nghĩa, 2 câu suy diễn, lộ danh tính ở phụ đề gốc, định mức 19 tiết/tuần | – |
| M2 — Vũ Xuân Trường (TruongXuan-Vu) | (cần thành viên bổ sung) | – | Không có commit hay review trên PR #17 đến #28 | – |

**Tổng kết ngày:** `develop` nhận PR #15 đến #19 và PR #27; ứng dụng chạy đủ luồng xin nghỉ, duyệt, bố trí theo tiết, Trợ lý chỉ đọc có RAG. PR #27 merge sau khoảng 1,5 giờ, chỉ có comment của `phoenix-mentor`, chưa có thành viên review. Việc của M3 (PR #23) và M4 (PR #26) chưa vào `develop`.

---

## 2026-11-19

| Member | Task | Status | Output | Time |
|--------|------|--------|--------|------|
| Vũ Văn Trường (Sz3RO) | Đồng bộ brief, PRD, README, kiến trúc, ontology với bản đã triển khai; merge PR docs khung Trợ lý | ✅ Done | PR #21 (merge 08:06); commit `efda741`, `a157580` | – |
| Vũ Văn Trường (Sz3RO) | LLM qua endpoint tương thích OpenAI (proxy, model local); chặn yêu cầu ghi bằng code ở chế độ LLM; eval Trợ lý Trường với LLM thật 23/23 | ✅ Done (PR #28 mở 18:41, merge 20/11) | PR #28; commit `68b0329`, `30d7396`, `26cde3d` | – |

**Tổng kết ngày:** Tài liệu khớp với code đã triển khai (PR #21). Lần đầu chạy eval Trợ lý với LLM thật (model miễn phí qua proxy, chưa phải model đã ghim; chưa chạy judge).

---

## 2026-11-20

| Member | Task | Status | Output | Time |
|--------|------|--------|--------|------|
| Vũ Văn Trường (Sz3RO) | Merge LLM tương thích OpenAI; đóng PR #23 và #26 vì xung đột sau #27, #28 (nhánh vẫn giữ để rebase) | ✅ Done | PR #28 (merge 15:26); comment đóng trên PR #23, #26 | – |
| Vũ Văn Trường (Sz3RO) | Eval không lỗi khi đường dẫn TKB thật nằm ngoài repo | ✅ Done | commit `701b0c6` | – |
| Vũ Văn Trường (Sz3RO), làm cùng Claude Code | Hướng A: Trợ lý giải trình công bằng dạy thay (tool `my_substitute_summary`, `explain_assignment`; bắt buộc lý do khi bố trí lệch gợi ý; eval `fairness` 12 ca, `fairness_assign` 9 ca). Lý do: phỏng vấn ghi nhận người dễ tính bị gọi nhiều, khiếu nại "sao tôi bị phân công nhiều thế" | ✅ Done, **chưa push** | commit `4c5ca0a`, merge `9368bda` | – |
| Vũ Văn Trường (Sz3RO), làm cùng Claude Code | Hướng B: bàn giao bài dạy từ giáo án theo từng tiết (migration 0011, 3 endpoint `/handover`, nháp rồi xác nhận, hiện trên thẻ người dạy thay; eval `handover` 12 ca với giáo án tổng hợp). Lý do: phỏng vấn ghi nhận nhầm tiết, ghi nhầm sổ đầu bài, người nghỉ gửi giáo án cho người thay | ✅ Done, **chưa push** | commit `73b04c8`, merge `31be315` | – |
| Vũ Văn Trường (Sz3RO), làm cùng Claude Code | Hướng C: giao diện mới theo mockup (phông, màu, khung 3 cột, tóm tắt sáng nay, đăng nhập, nhật ký), chỉ lấy phần trình bày, không lấy logic nghiệp vụ giả | ✅ Done, **chưa push** | commit `f9e2661`, `ca89737`, `bf4df70`, `a18fb44`, merge `9a4bbb9` | – |
| Vũ Văn Trường (Sz3RO) | Hook AI log dùng Python của `.venv`, giữ LF cho file `.sh`; `.env.example` khớp `src/config.py` | ✅ Done, **chưa push** | commit `0a21945`, `17483a4` | – |

**Tổng kết ngày:** Thêm 2 tính năng AI bám theo kết quả phỏng vấn và giao diện mới. Kiểm tra trên bản gộp: pytest 1059/1059, eval offline mọi bộ 100%, frontend 120/120 test, build OK. 11 commit còn ở máy, chưa push; chưa xem bản gộp trên trình duyệt và chưa chạy migration 0011 trên Postgres.

---

<!-- Format: copy block trên cho mỗi ngày làm việc -->
