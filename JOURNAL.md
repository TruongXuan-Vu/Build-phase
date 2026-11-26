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
- [ ] T-013 Langfuse và khung eval harness (P1): khung eval harness đã có (124 ca, PR #27 ngày 18/11); Langfuse chỉ là callback tùy chọn trong eval, chưa chọn Langfuse hay LangSmith (PRD, Known Ambiguities #12)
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

Merge ngày 18/11 (cập nhật 21/11): PR [#15](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/15) (Pack Loader YAML), PR [#16](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/16) (WORKLOG và JOURNAL), PR [#17](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/17) (cơ sở và ủy quyền duyệt), PR [#18](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/18) (ca nghỉ và duyệt một bước), PR [#19](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/19) (bố trí dạy thay, xin miễn, dạy bù), PR [#27](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/27) (ứng dụng đầy đủ: bố trí theo tiết, thẻ và luồng, RAG quy chế, Trợ lý chỉ đọc, gợi ý người thay tất định, eval 124 ca; gộp thay cho chuỗi PR #20, #22, #24, #25). PR [#6](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/6) (`develop` vào `main`) đã đóng, chưa merge; `main` vẫn ở commit template.

Đã làm nhưng chưa push (nhánh local): bộ câu hỏi phỏng vấn (`docs/interview-guide`).

Phần của M2, M3, M4 trong tuần này (cập nhật 21/11 từ GitHub và tài liệu nhóm):
- M3 (hann1holic): trang điều phối, ủy quyền, phân công; dữ liệu TKB mẫu và ca eval; đặc tả S-01–S-04 (PR [#23](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/23)). PR đóng ngày 20/11 vì xung đột, chưa vào `develop`. Review: comment trên PR #17, #18, #19.
- M4 (dungtran16042003-afk): C-03 đếm ngày làm việc, số dư phép, pack doanh nghiệp (PR [#26](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/26)). PR đóng ngày 20/11 vì xung đột, chưa vào `develop`. Review: approve PR #17, #18, #19. Rà soát phụ đề và bản tổng kết 4 buổi phỏng vấn (ngày 18/11, chưa có trong repo).
- M2 (TruongXuan-Vu): không có commit hay review trên PR #17 đến #28 (cần thành viên bổ sung).
- Phỏng vấn: 4 buổi ghi ngày 17/11 (2 giáo viên, 1 tổ trưởng, 1 thành viên BGH); bản tổng kết đã ẩn danh, chưa có trong repo (cần ghi người phỏng vấn).

### Khó khăn & Giải pháp
| Khó khăn | Giải pháp | Kết quả |
|----------|-----------|---------|
| CI GitHub Actions không chạy trên PR vào `develop` do lỗi billing | Chạy ruff, pytest, lint, test, build ở máy trước khi commit; ghi rõ "Chưa kiểm tra: CI" trong mô tả PR | Chưa xử lý được nguyên nhân billing; mô tả PR #11 ghi nhận. (cần nhóm bổ sung hướng xử lý) |
| Quy trình duyệt trong tài liệu gốc (tổ trưởng duyệt cấp 1, giáo vụ chốt người thay, duyệt hai cấp theo số ngày) bị góp ý trên PR T-003 | Đổi sang Quy trình v2: duyệt một bước theo cơ sở, hiệu trưởng hoặc BGH được ủy quyền; tổ trưởng bố trí dạy thay hoặc dạy bù; người thay không từ chối tùy ý. Cập nhật ontology, API contract, pack-schema, PRD, ui-flow, phân công; thêm bảng cơ sở và ủy quyền ở backend | PR #5 merged 17/11; PR #11 và các PR backend đang chờ review. Quy trình v2 là ý kiến thành viên nhóm, chưa kiểm chứng với trường (PRD, Known Ambiguities #9). **Cập nhật 18/11:** đã xác nhận với trường (BGH duyệt, tổ trưởng cùng tổ điều phối, không duyệt); còn mở BGH duyệt trực tiếp hay theo ủy quyền |
| Frontend ban đầu ghi Next.js, trong khi backend là FastAPI riêng, không cần SSR | Đổi sang React + Vite + TypeScript + Tailwind (SPA sau đăng nhập), cập nhật README, PRD, sơ đồ kiến trúc | PR #9 merged 17/11 (commit `c7d19c4`, `4922c77`) |
| Một nhánh backend lớn (khoảng 60 file thay đổi) khó review | Tách thành PR nhỏ theo chức năng (audit log, engine, đăng nhập, rồi cơ sở và ủy quyền, ca nghỉ, dạy thay); migration viết lại thành chuỗi tuyến tính; nhánh gốc `feature/case-fsm` giữ làm bản sao lưu | PR #12, #13, #14 đã merge 17/11; ba PR còn lại (#17, #18, #19) đang chờ review, xếp chồng nhau. Trước đó đã tách #7 và #8. **Cập nhật 18/11:** #17, #18, #19 merge sau khi sửa theo review |
| Chuỗi PR xếp chồng mới (#20 → #22 → #24 → #25) khó merge lần lượt | Gộp thành một PR #27 chứa toàn bộ commit của chuỗi, đóng các PR kia | PR #27 merge 18/11 sau khoảng 1,5 giờ; chỉ có comment của `phoenix-mentor`, chưa có thành viên review (trái quy ước ≥ 1 reviewer ở `docs/phan-cong.md`) |
| Góp ý review ngày 17/11 (cổng db/redis mở ra mạng ngoài, lỗi 5xx lộ chi tiết, phân quyền trang chưa khớp quy trình, thiếu cờ chống gọi `onUnauthorized` nhiều lần, giới hạn số lần xin miễn) | Sửa từng góp ý bằng commit nhỏ có test | `6ec7324`, `9d497a8`, `f59bab0`, `c2f7036`, `9ba38e2`; PR #7, #8 merged |

### Quyết định quan trọng
- **Quy trình v2** (duyệt một bước theo cơ sở, ủy quyền BGH, bỏ vai trò giáo vụ): `docs/ontology.md`, `docs/api-contract.md`, `docs/pack-schema.md`, PR [#5](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/5), PR [#11](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/11).
- **Frontend React + Vite, không dùng Next.js**: `docs/prd.md` mục 8, PR [#9](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/9).
- **S-08 (điều chỉnh TKB) ở mức P1, làm 2 giai đoạn**, là việc đầu tiên bị cắt nếu trễ: PR [#2](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/2), `docs/prd.md`, `docs/phan-cong.md`.
- **Khóa lạc quan bằng `version` và định dạng lỗi chung** cho mọi thao tác ghi: `docs/api-contract.md`, PR [#8](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/8).
- **Cấu hình quy chế bằng pack YAML, không sửa code lõi** (XD-01): `docs/pack-schema.md`, PR [#15](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/15) (merge 18/11).
- **Khung "Trợ lý" thay dashboard nhiều màn**; thẻ và nút HITL do server sinh, vẫn bấm được khi LLM lỗi: `docs/ui-flow.md`, `docs/card-schema.md`, PR [#21](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/21), PR [#27](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/27).
- **Quy tắc trường 18/11**: không giới hạn số tiết dạy thay; định mức 19 tiết/tuần (THCS) chỉ để thống kê; gợi ý tất định ưu tiên người dạy thay ít hơn; người thay cùng cơ sở: `docs/prd.md`, PR [#27](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/27).
- **RAG quy chế chạy cục bộ** (e5-small + Chroma, rơi về tìm từ khóa khi index cũ), thay cho kế hoạch pgvector ở T-004: `docs/policy-rag.md`, PR [#27](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/27).
- **Chia màn hình frontend theo người** (M1: S0; M2: S1, S4, S5; M3: S2, S6, S7, S8; M4: S3, khung chung, thông báo): `docs/phan-cong.md`, PR [#11](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/11).
- **Tách PR lớn thành PR nhỏ, mỗi PR một việc**: PR #12, #13, #14 (đã merge) và PR #17, #18, #19 xếp chồng.

### Bài học
- (cần nhóm bổ sung)

### Kế hoạch tuần sau
- [x] Merge PR #15, #16, #17, #18, #19 theo thứ tự: xong 18/11. PR #6 (`develop` vào `main`) đã đóng, chưa merge
- [ ] Mở PR bộ câu hỏi phỏng vấn (T-008); Pack Loader (T-026) đã merge ở PR #15
- [x] Nối pack vào engine và router duyệt: commit `3f3ed1b`, vào `develop` qua PR #27
- [ ] Xử lý lỗi billing GitHub Actions để CI chạy lại: đã sửa workflow (`2d9af98`), chưa kiểm tra CI chạy lại được chưa
- [ ] Phần của M2, M3, M4 theo `docs/phan-cong.md`: PR #23 (M3) và #26 (M4) chưa vào `develop`, xem mục "Đã hoàn thành"

---

## Week 3: 19/11/2026 - 25/11/2026

> Điền ngày 21/11/2026, giữa tuần: tính đến hết ngày 20/11 (giờ UTC). Phần còn lại của tuần cập nhật sau cổng G2.

### Mục tiêu tuần này
Theo `docs/phan-cong.md` (cột W3), và cổng G2 (hạn 22/11/2026 theo phân công):
- [x] T-014 Slice BO-07: lõi backend (state machine, RBAC, audit cơ bản): PR #12–#14, #17–#19
- [x] T-015 Slice BO-07: intake, RAG trích dẫn, chat UI: PR #27 (RAG, Trợ lý chỉ đọc, `/chat/stream`, màn Trợ lý)
- [ ] T-016 Slice BO-07: tính số dư (C-03) và pack doanh nghiệp: chức năng đang chạy trên `develop` (PR #27, eval bo07 20/20); PR của M4 (#26) chưa vào `develop`
- [x] T-017 Slice BO-07: thẻ HITL dùng chung và thẻ "Đơn chờ duyệt": PR #27 (do Lead làm, không phải M4 như phân công)
- [ ] T-018 Deploy staging (Render, Vercel): chưa làm; README ghi "chưa deploy"
- [ ] T-019 Cổng G1: demo BO-07 và đo tốc độ: chưa có bằng chứng trong repo

### Đã hoàn thành
PR đã merge vào `develop` trong tuần:
- PR [#21](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/21) (19/11): ui-flow theo khung Trợ lý, phân công lại (T-042..T-046), tài liệu đồng bộ với bản đã triển khai.
- PR [#28](https://github.com/AI20K-Build-Phase-Cohort-5/P-069/pull/28) (20/11): LLM qua endpoint tương thích OpenAI; chặn yêu cầu ghi bằng code ở chế độ LLM; eval Trợ lý Trường với LLM thật 23/23.

Tổng PR đã merge từ đầu dự án: 20 (#2–#5, #7–#19, #21, #27, #28).

Đã làm, **chưa push** (11 commit trên `develop` ở máy, ngày 20/11, làm cùng Claude Code):
- **Hướng A, giải trình công bằng dạy thay** (`4c5ca0a`): tool `my_substitute_summary` và `explain_assignment`; bắt buộc lý do khi bố trí lệch gợi ý (lưu vào cột `reason` sẵn có và nhật ký); eval `fairness` 12/12, `fairness_assign` 9/9.
- **Hướng B, bàn giao bài dạy từ giáo án** (`73b04c8`): người nghỉ dán giáo án, AI tách ghi chú theo từng tiết (lớp, tiết lấy từ DB), người nghỉ xác nhận rồi mới lưu, hiện trên thẻ người dạy thay; migration 0011; eval `handover` 12/12 với giáo án tổng hợp.
- **Hướng C, giao diện mới** (`f9e2661`, `ca89737`, `bf4df70`, `a18fb44`): theo mockup người dùng làm trên AI Studio; chỉ lấy trình bày, không lấy logic nghiệp vụ giả.
- Kiểm tra trên bản gộp: pytest 1059/1059; eval offline mọi bộ 100%; frontend 120/120 test, build OK.

### Khó khăn & Giải pháp
| Khó khăn | Giải pháp | Kết quả |
|----------|-----------|---------|
| PR của M3 (#23) và M4 (#26) xung đột với `develop` sau khi merge #27 và #28 | Đóng PR, giữ nhánh để rebase rồi mở lại | Chưa rebase; phần việc của M3, M4 chưa vào `develop` |
| Nghỉ đột xuất ít (BGH: "trong một năm nghỉ cũng không nhiều"), nên tính năng AI xử lý sự cố khó có giá trị thực tế | Chọn tính năng AI theo lời kể tự phát trong phỏng vấn: khiếu nại phân công không công bằng, nhầm tiết và ghi nhầm sổ đầu bài, người nghỉ gửi giáo án | Hướng A và B đã làm, chưa push |
| Bàn giao bài dạy dễ bị hiểu là cần RAG toàn bộ chương trình, SGK | Lấy nội dung từ giáo án của chính người nghỉ; không dùng SGK (bản quyền, nhiều bộ sách, rủi ro bịa) | Hướng B không có RAG chương trình |
| Gộp A và B có xung đột ngầm: fixture thẻ của B chưa có ô lý do mà A thêm vào nút bố trí | Tạo lại fixture sau khi gộp, chạy lại toàn bộ test | pytest 1059/1059 |

### Quyết định quan trọng
- **Không làm agent lập lại phương án khi có sự cố**: tần suất nghỉ đột xuất thấp theo phỏng vấn (PRD, Known Ambiguities #2).
- **Mở rộng AI theo bằng chứng phỏng vấn**: hướng A (giải trình công bằng, "trọng tài khách quan") và hướng B (bàn giao từ giáo án). Vẫn giữ nguyên tắc: Trợ lý chỉ đọc và đề xuất, số do code tính, ghi qua nút trên thẻ.
- **Bố trí lệch gợi ý phải có lý do**, lưu vào nhật ký: đáp ứng yêu cầu "linh hoạt nhưng công bằng" của tổ trưởng.

### Bài học
- (cần nhóm bổ sung)

### Kế hoạch tuần sau
- [ ] Push 11 commit trên `develop` (hoặc mở PR có thành viên review) sau khi nhóm xem
- [ ] Rebase và mở lại PR #23 (M3), #26 (M4)
- [ ] T-018 deploy staging; xem giao diện bản gộp trên trình duyệt; chạy migration 0011 trên Postgres
- [ ] Ghim snapshot model và chạy eval có judge trước G3 (PRD, Known Ambiguities #3)
- [ ] Đưa bản tổng kết phỏng vấn đã ẩn danh vào repo (không đưa phụ đề gốc)
- [ ] Phần của M2: (cần thành viên bổ sung)

---

<!-- Tiếp tục copy block trên cho Week 4, 5, 6 -->
