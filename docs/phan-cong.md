# Phân công M1–M4 (sau khi bỏ pack UBND xã)

**Đội:** P-069 (G18 / T069)   **Cập nhật:** 18/11/2026   **Trạng thái:** DRAFT chờ nhóm xác nhận   **Hạn G2:** 22/11/2026

## Thay đổi ngày 18/11 (khung Trợ lý)
- Lead đã chốt **bỏ kiểu dashboard nhiều màn**. Trung tâm giao diện là khung "Trợ lý" dạng hội thoại: sidebar = các luồng do agent mở, giữa = hội thoại với thẻ có kiểu, phải = panel xem đối tượng; nút duyệt/bố trí/ủy quyền (HITL) sinh từ dữ liệu thẻ nên vẫn bấm được khi LLM lỗi. Mockup: https://claude.ai/artifact/85rtmSCuNDEvZAyavRZHr3 ; mô tả đầy đủ ở `docs/ui-flow.md`.
- Màn cũ S2, S3, S7, S8, S4, S5, S6 không còn là trang riêng, mà thành thẻ hoặc trạng thái trong khung (bảng ánh xạ ở `docs/ui-flow.md`). Còn hai màn cố định: Đăng nhập / chọn vai trò / 403 (S0) và Nhật ký. Bỏ trung tâm thông báo in-app riêng (T-039 cũ).
- Chia lại theo người: **M1** API theo tiết (PR #20), API danh sách luồng + schema thẻ, nhật ký toàn trường, API người dùng/cơ sở, S0 và khung Nhật ký; **M2** khung Trợ lý dùng chung + luồng tạo đơn (S1); **M3** thẻ điều phối theo tiết, thẻ lập lại phương án, thẻ người thay (điện thoại), thẻ ủy quyền (tái dùng `CoordinationPage`, `DutiesPage`, `DelegationsPage` làm panel); **M4** bộ hiển thị thẻ + thanh hành động HITL dùng chung, thẻ "Đơn chờ duyệt", panel xem đối tượng, màn Nhật ký.
- Việc đổi: T-017, T-024, T-037, T-038, T-039, T-040 đổi nội dung (T-037 đổi giờ 6 → 16, T-038 6 → 8, T-017 12 → 16, T-039 10 → 14; T-024 và T-040 giữ giờ). Thêm T-042..T-046 cho M1 (xem bảng). T-041 vẫn là backend Quy trình v2.
- **Tổng giờ đổi**: Lead 148 → 180, M2 130 → 140, M3 148 → 150, M4 146 → 154 (cộng lại bằng script từ bảng việc). Lead cao nhất; nếu Lead quá tải, chuyển T-045 và T-046 sang M2 (thấp nhất).
- Ghi chú cho M2: `/chat` sẽ cần token (backend đang làm, không còn gọi ẩn danh); vai trò đọc từ pack, không viết cứng tên vai trò. Các trang `CoordinationPage`, `DutiesPage`, `DelegationsPage` hiện nằm ở nhánh `feature/m3-ui-work` (chưa vào `develop`) và API theo tiết ở PR #20 (chưa merge).

## Thay đổi ngày 17/11 (Quy trình v2)
- Theo **Quy trình v2** (đã xác nhận với trường, phỏng vấn 18/11/2026): vai trò gồm giáo viên, tổ trưởng, thành viên BGH, hiệu trưởng, điều phối viên; **bỏ vai trò giáo vụ**. Duyệt MỘT bước theo cơ sở (hiệu trưởng, hoặc BGH được ủy quyền), tổ trưởng không duyệt; tổ trưởng bố trí người thay (hiệu trưởng và BGH được ủy quyền chỉ dự phòng) và xử lý xin miễn/dạy bù; người thay không từ chối tùy ý. Chi tiết ở `docs/ontology.md`, `docs/api-contract.md`.
- Backend của quy trình này (cơ sở, ủy quyền, bố trí/xin miễn/dạy bù) do Lead làm xong về code, chờ review: thêm việc **T-041**. Màn ủy quyền cho hiệu trưởng (**S8**) thêm việc **T-040**, giao M3 (cùng nhóm màn điều phối S2/S7, M4 đã gần đầy việc).
- Sửa wording ở các việc và màn bị ảnh hưởng (T-020, T-024, T-038, S2, S3, S7); tổng giờ cập nhật: Lead 148, M3 148 (M2 130, M4 146 không đổi).

## Thay đổi ngày 17/11 (frontend)
- Frontend dùng **React + Vite + TypeScript + Tailwind** (không dùng Next.js, xem `docs/prd.md` §8). Nền đã làm xong (đang chờ review ở PR #9, #10): khung dự án, API client, đăng nhập, phiên, chặn trang theo vai trò, chế độ mock (xem `frontend/README.md`).
- Thêm việc T-036 (nền frontend, M1, đã làm xong, chờ review) và T-037..T-039 (các màn còn thiếu); chia các màn S0–S7 theo người ở mục "Phân công màn hình frontend".
- Màn Đăng nhập (S0) thêm vào `docs/ui-flow.md`.

## Thay đổi so với v0.3
- Bỏ toàn bộ việc của pack UBND xã (X-01..X-07). Việc cũ của M4 (pack Xã) chuyển thành: compute tools, dữ liệu eval, config pack doanh nghiệp, màn hình HITL, deploy/CI.
- Lead (M1) không còn kiêm HITL UI và deploy/CI nữa, để dành thời gian cho lõi backend, điều phối và báo cáo mentor. Riêng nền frontend (T-036) do Lead làm trước để mọi người dùng chung API client và đăng nhập.
- Thêm các việc Gate 1 mà backlog cũ thiếu: đưa brief/PRD/ui-flow vào repo qua PR, nhánh `develop`, hook AI log, review chéo PR (G2 cần ≥ 10 PR đã merge).

## Vai trò
| Vai | Người | Vertical chính (BE → UI) | Trách nhiệm chung |
|---|---|---|---|
| M1 — Lead | Vũ Văn Trường | Lõi: state machine duyệt một bước theo cơ sở + ủy quyền BGH, bố trí/xin miễn/dạy bù theo tiết, audit, RBAC, `tenant_id`; API danh sách luồng + schema thẻ, nhật ký toàn trường, API người dùng/cơ sở; nền frontend (API client, đăng nhập, phân quyền trang, mock), màn S0 và khung Nhật ký | Điều phối, báo cáo mentor, gặp đối tác, review PR của M4 |
| M2 | Vũ Xuân Trường | AI layer: intake, Policy RAG + citation verifier, guardrail; khung Trợ lý dùng chung (sidebar luồng, danh sách tin, ô nhắn, chip, trạng thái chạy/LLM lỗi/rỗng) + luồng tạo đơn (S1) | Eval harness, KPI, chi phí LLM; review PR của M1 |
| M3 | Lê Huy Anh | Pack Trường: S-01..S-04, S-06 (+ S-08 mức P1), thẻ điều phối theo tiết (phương án trọn ca, lập lại phương án) cho tổ trưởng/hiệu trưởng/BGH + impact view + thẻ người thay (điện thoại) + thẻ ủy quyền, wireframe | Dẫn research ở trường; review PR của M4 |
| M4 | Nguyễn Tấn Dũng | Compute tools (C-03, C-04, lịch nghỉ lễ), C-15 cấu hình, dữ liệu T2, bộ hiển thị thẻ + thanh hành động HITL dùng chung, thẻ "Đơn chờ duyệt", panel xem đối tượng, màn Nhật ký (không làm trung tâm thông báo riêng), deploy/CI, config pack DN | Desk research, user testing; review PR của M2 |

Review chéo: M1↔M2 (lõi + AI), M3↔M4 (pack + compute/UI). Mọi PR cần ≥ 1 người khác review.

## Bảng việc (giờ ước lượng của từng người)
| Mã | Công việc | Tuần | Ưu tiên | Lead | M2 | M3 | M4 | Ghi chú |
|---|---|---|---|---|---|---|---|---|
| T-001 | Project Charter + quy chế nội bộ | S1 · W1 | P0 | 6 | – | – | – |  |
| T-002 | Repo: nhánh `develop`, bảo vệ `main`, CI, hook AI log, README | S1 · W1 | P0 | 2 | – | – | 8 | M4 làm, Lead review |
| T-003 | Kiến trúc + ontology YAML + API contract | S1 · W1 | P0 | 6 | 4 | 4 | 4 | Cả nhóm |
| T-004 | Chốt tên LLM model (pin) + embedding local 384 dim | S1 · W1 | P0 | – | 4 | – | – | Trước khi tạo bảng pgvector |
| T-005 | Gặp trường thử nghiệm + xin giấy giới thiệu từ mentor | S1 · W1 | P0 | 6 | – | 2 | – | Lead dẫn |
| T-006 | Mẫu đồng ý + lịch phỏng vấn | S1 · W1 | P0 | – | – | 3 | 3 |  |
| T-007 | Phỏng vấn dự phòng 3–4 GV qua người quen | S1 · W1 | P0 | – | – | 6 | 6 | Đường găng G0 |
| T-008 | Bộ câu hỏi phỏng vấn (3 Forms) + desk research | S1 · W1 | P0 | – | – | 4 | 4 |  |
| T-009 | Đặt ngưỡng X + gửi survey (≥ 50 phản hồi) | S1 · W2 | P0 | – | – | 3 | 5 | Đặt ngưỡng TRƯỚC khi gửi |
| T-010 | Đăng ký tài khoản free + `.env` | S1 · W1 | P0 | 3 | 3 | 3 | 3 | Không commit `.env` |
| T-011 | Gate 1: brief, PRD, ui-flow vào repo qua PR đã merge | S1 · W2 | P0 | 6 | 2 | 6 | 2 | M3 viết wireframe |
| T-012 | Cổng G0: chốt phạm vi | S1 · W2 | P0 | 2 | 2 | 2 | 2 |  |
| T-013 | Langfuse + khung eval harness | S1 · W2 | P1 | – | 8 | – | – |  |
| T-014 | Slice BO-07: lõi BE (state machine, RBAC, audit cơ bản) | S2 · W3 | P0 | 24 | – | – | – |  |
| T-015 | Slice BO-07: intake + RAG trích dẫn + luồng tạo đơn (S1) trong khung Trợ lý | S2 · W3 | P0 | – | 32 | – | – | Giờ giữ nguyên; `/chat` sẽ cần token (backend đang làm), vai trò đọc từ pack; không hiện tên công cụ kỹ thuật cho người dùng |
| T-016 | Slice BO-07: compute số dư (C-03) + pack DN config | S2 · W3 | P0 | – | – | – | 12 |  |
| T-017 | Bộ hiển thị thẻ + thanh hành động HITL dùng chung (xác nhận trước thao tác không hoàn tác, đang lưu, xử lý 409 bằng tải lại, khóa nút sau khi bấm) + thẻ "Đơn chờ duyệt" (bằng chứng, trích dẫn đã kiểm, Duyệt / Yêu cầu sửa / Từ chối) | S2 · W3 | P0 | – | – | – | 16 | Chuyển từ Lead sang M4; thay "màn hình HITL v1" (S3); +4 giờ so với bản 17/11; nút sinh từ dữ liệu thẻ nên bấm được khi LLM lỗi |
| T-018 | Deploy staging (Render + Vercel) | S2 · W3 | P0 | 2 | 4 | – | 2 | M2 làm, M4 hỗ trợ |
| T-019 | Cổng G1: demo BO-07 + đo tốc độ | S2 · W3 | P0 | 4 | 4 | 4 | 4 | Slice > 2 tuần → cắt tiếp |
| T-020 | Lõi: C-06 duyệt một bước theo cơ sở + ủy quyền, C-08, C-09 in-app, `tenant_id` | S3 · W4 | P0 | 24 | – | – | – |  |
| T-021 | C-11 verifier đầy đủ + guardrail trong code | S3 · W4 | P0 | – | 12 | – | – | Chặn ở code, không chỉ prompt |
| T-022 | Compute: C-04 trùng lịch, lịch nghỉ lễ, C-15 cấu hình | S3 · W4 | P0 | – | – | – | 14 |  |
| T-023 | Pack Trường: S-01..S-04 (đề xuất thay, cảnh báo gián đoạn) | S3 · W4 | P0 | – | – | 28 | – |  |
| T-024 | S-06 bố trí người thay, xin miễn, dạy bù theo tiết + thẻ "Phương án trọn ca theo tiết" và thẻ "Lập lại phương án" (tổ trưởng/hiệu trưởng/BGH) + impact view | S3 · W4–W5 | P0 | – | – | 20 | – | Giờ giữ nguyên; tái dùng `CoordinationPage` (nhánh `feature/m3-ui-work`) làm panel; dùng API theo tiết (PR #20) |
| T-025 | Dữ liệu T2: TKB 20 lớp, 30 GV, lịch kiểm tra | S3 · W4 | P0 | – | – | 6 | 8 | File mẫu nội bộ |
| T-026 | XD-01 pack YAML + đo K9 | S3 · W5 | P0 | 6 | – | 4 | 6 | Không sửa code lõi |
| T-027 | Bộ test ~60 ca có nhãn (40 Trường + 20 BO-07) | S3 · W4 | P0 | – | 10 | 6 | 4 |  |
| T-028 | Cổng G2: rà tiến độ | S3 · W4 | P0 | 3 | 1 | 1 | 1 |  |
| T-029 | Cổng G3: feature freeze + Demo 2 + eval vòng 1 + user testing | S3 · W5 | P0 | 4 | 6 | 6 | 6 | K2 dùng nhãn nhóm nếu không có người thật |
| T-030 | Tối ưu chi phí/độ trễ + eval vòng 2 + KPI report | S4 · W6 | P0 | – | 14 | – | 4 | Ghi tên model đã pin |
| T-031 | Production deploy | S4 · W6 | P0 | 4 | – | – | 6 |  |
| T-032 | Đóng gói 10 deliverables + báo cáo + slide Demo Day | S4 · W6 | P0 | 8 | 6 | 6 | 6 |  |
| T-033 | Điều phối: standup tổng hợp, báo cáo tuần cho mentor | W1–W6 | P0 | 12 | – | – | – | 2 giờ/tuần |
| T-034 | Review chéo PR (mục tiêu ≥ 10 PR merged trước G2) | W1–W6 | P0 | 6 | 6 | 6 | 6 | Bắt buộc ≥ 1 reviewer |
| T-035 | S-08 (P1): điều chỉnh TKB khi phát sinh (GĐ1); lập TKB cả kỳ (GĐ2, nếu GĐ1 xong sớm) | S3–S4 · W5–W6 | P1 | – | 6 | 14 | 8 | Chỉ bắt đầu nếu G2 đúng tiến độ; GĐ2 cắt đầu tiên nếu trễ |
| T-036 | Nền frontend: khung React + Vite, API client, đăng nhập (S0), phiên, chặn trang theo vai trò, chế độ mock | S2 · W3 | P0 | 12 | – | – | – | Xong về code, đang chờ review (PR #9, #10); các màn nghiệp vụ dùng lại |
| T-037 | Khung Trợ lý dùng chung: sidebar luồng, danh sách tin, ô nhắn + chip, trạng thái đang chạy / LLM lỗi (banner) / luồng rỗng | S2 · W3 | P0 | – | 16 | – | – | Thay S4, S5, S6; +10 giờ so với bản 17/11 (6); không hiện tên công cụ kỹ thuật cho người dùng; S1 đã tính trong T-015 |
| T-038 | Thẻ "Bạn được bố trí" cho người thay (ưu tiên điện thoại): báo xong theo tiết khi tới ngày, xin miễn kèm lý do, số lượt xin miễn còn lại | S3 · W4 | P0 | – | – | 8 | – | Thay S7; +2 giờ so với bản 17/11 (6); trạng thái rỗng (S6) chuyển sang T-037; dùng API theo tiết (PR #20); tái dùng `DutiesPage` làm panel |
| T-039 | Panel xem đối tượng (tiến trình ca, thông tin ca, tổng quan hôm nay, ca đang mở, ủy quyền đang hiệu lực) + màn Nhật ký (toàn trường, có lọc) | S2–S3 · W3–W4 | P0 | – | – | – | 14 | Thay "trung tâm thông báo in-app" (bỏ; việc cần xem là luồng ở sidebar); +4 giờ so với bản 17/11 (10); màn Nhật ký phụ thuộc API của T-044; khung Nhật ký do Lead dựng (T-046) |
| T-040 | Thẻ "Bản nháp ủy quyền" + panel ủy quyền: hiệu trưởng tạo, xem, thu hồi ủy quyền theo cơ sở (gia hạn = thu hồi + tạo mới); BGH xem của mình | S3 · W4 | P0 | – | – | 8 | – | Thay S8; giờ giữ nguyên; giao M3 (M4 gần đầy việc); API `/delegations` đã có; tái dùng `DelegationsPage` làm panel |
| T-041 | Backend Quy trình v2: cơ sở (campus), ủy quyền duyệt, duyệt một bước, bố trí / xin miễn / dạy bù | S3 · W4 | P0 | 8 | – | – | – | Xong về code, chờ review; ngoài T-014 và T-020 (tính phần cơ sở, ủy quyền, xin miễn, dạy bù) |
| T-042 | API bố trí theo từng tiết (PR #20): sinh tiết khi duyệt, `GET /cases/{id}/periods`, `assignment` theo tiết, báo xong theo ngày, giới hạn xin miễn | S3 · W4–W5 | P0 | 8 | – | – | – | Xong về code, chờ review (PR #20); ngoài T-041; M3 và M4 dùng cho thẻ phương án và thẻ người thay |
| T-043 | API danh sách luồng (sidebar) + schema thẻ có kiểu: danh sách hành động sinh từ trạng thái ca/tiết + vai trò + ủy quyền hiệu lực | S3 · W4–W5 | P0 | 10 | – | – | – | Chặn M2, M3, M4 dựng thẻ thật: chốt schema sớm; trong khi chờ, frontend dựng thẻ từ `GET /cases/{id}` qua một lớp dựng thẻ duy nhất |
| T-044 | API nhật ký toàn trường (danh sách, lọc, tìm, ai được xem) | S3 · W5 | P0 | 6 | – | – | – | Hiện chỉ có `GET /cases/{id}/audit`; M4 dùng cho màn Nhật ký (T-039) |
| T-045 | API người dùng và cơ sở để chọn theo tên (người nhận ủy quyền, người thay) | S3 · W4 | P0 | 4 | – | – | – | Hiện phải gửi `delegate_id`, `campus_id`, `teacher_id`; nếu Lead quá tải, chuyển sang M2 |
| T-046 | S0 chọn vai trò + 403 nêu vai trò hiện tại + khung màn Nhật ký (bố cục, lọc) | S3 · W4 | P0 | 4 | – | – | – | Nối T-036; chọn vai trò cần API trả nhiều vai trò, đếm lần thử đăng nhập cần backend (chưa có); nếu Lead quá tải, chuyển sang M2 |
| | **Tổng giờ việc** | | | **180** | **140** | **150** | **154** | Cộng bằng script từ các cột Lead/M2/M3/M4 ở trên (bản 17/11: 148, 130, 148, 146) |

## Phân công màn hình frontend
Hạng mục lấy từ `docs/ui-flow.md` (khung Trợ lý: thẻ, panel, màn cố định). API là các endpoint trong `docs/api-contract.md`; làm khi backend chưa sẵn sàng thì dùng `npm run dev:mock`. Endpoint ghi "(PR #20)" nằm ở `docs/api-contract.md` của nhánh `feature/per-period-assignment`, chưa vào `develop`. Hạng mục ghi "chưa có" thì M1 chốt tên và schema trong task tương ứng. Nút trên mọi thẻ sinh từ dữ liệu thẻ (trạng thái + vai trò + ủy quyền), không do LLM viết.

| Hạng mục | Người dùng | Người làm | Task | API chính |
|---|---|---|---|---|
| S0 Đăng nhập (giữ) | Tất cả | M1 | T-036 | `POST /auth/login`, `GET /me` |
| S0 chọn vai trò + 403 | Tất cả | M1 | T-046 | `GET /me` (chọn vai trò cần API trả nhiều vai trò: chưa có) |
| Khung Trợ lý dùng chung: sidebar luồng, danh sách tin, ô nhắn + chip, đang chạy / LLM lỗi / rỗng | Tất cả | M2 | T-037 | danh sách luồng (chưa có, T-043), `POST /chat` (sẽ cần token), lỗi chuẩn `{"error": {...}}` |
| Luồng tạo đơn (S1): thẻ "Đơn của bạn" | Giáo viên, tổ trưởng, BGH | M2 | T-015 | `POST /chat`, `POST /cases`, `PATCH /cases/{id}`, `POST /cases/{id}/submit`, `DELETE /cases/{id}` |
| Bộ hiển thị thẻ + thanh hành động HITL dùng chung | Tất cả | M4 | T-017 | schema thẻ và hành động (chưa có, T-043); ghi qua các endpoint của từng thẻ, kèm `version` (xử lý `409` bằng tải lại) |
| Thẻ "Đơn chờ duyệt" | Hiệu trưởng, BGH được ủy quyền | M4 | T-017 | `GET /cases/{id}`, `POST /cases/{id}/decision` |
| Thẻ "Phương án trọn ca theo tiết" + thẻ "Lập lại phương án" | Tổ trưởng (cùng tổ), hiệu trưởng, BGH được ủy quyền | M3 | T-024 | `GET /cases`, `GET /cases/{id}/periods` (PR #20), `GET /cases/{id}/substitutes`, `POST /cases/{id}/assignment`, `POST /cases/{id}/exemption/resolve`, `POST /cases/{id}/makeup`, `POST /cases/{id}/report-done` (xác nhận dạy bù) |
| Thẻ "Bạn được bố trí" (điện thoại) | Người thay (giáo viên, tổ trưởng được bố trí) | M3 | T-038 | `GET /cases/{id}/periods` (PR #20, có `exemptions_left`), `POST /cases/{id}/report-done`, `POST /cases/{id}/exemption` |
| Thẻ "Bản nháp ủy quyền" + panel ủy quyền | Hiệu trưởng (BGH xem của mình) | M3 | T-040 | `POST/GET /delegations`, `DELETE /delegations/{id}` (đã bỏ 02/12/2026) |
| Panel xem đối tượng (tiến trình ca, thông tin ca, tổng quan) | Tất cả | M4 | T-039 | `GET /cases`, `GET /cases/{id}`, `GET /cases/{id}/periods` (PR #20), `GET /delegations` (đã bỏ 02/12/2026) |
| Màn Nhật ký (khung do M1, nội dung do M4) | Hiệu trưởng, quản trị; BGH theo cơ sở (đề xuất) | M1 (khung, T-046), M4 | T-039, T-046 | `GET /cases/{id}/audit`; nhật ký toàn trường (chưa có, T-044) |
| API danh sách luồng + schema thẻ; API người dùng/cơ sở; API theo tiết | M2, M3, M4 (người dùng API) | M1 | T-043, T-045, T-042 | chưa có (T-043, T-045); PR #20 (T-042) |
| Trung tâm thông báo in-app | – | bỏ | – | `GET /notifications` không còn cần cho giao diện (việc cần xem là luồng ở sidebar) |

Quy ước: mỗi thẻ hoặc hạng mục một PR nhỏ, review chéo M1↔M2 và M3↔M4 như trên; không commit `.env`; thêm trang mới thì khai báo ở `frontend/src/auth/access.ts`.

## Ghi chú
- Mỗi người cam kết 40 giờ/tuần × 6 tuần = 240 giờ. Bảng chỉ tính các việc đã liệt kê (~140–180 giờ/người); phần còn lại là dự phòng cho debug, làm lại, họp, học công cụ và tích hợp. Nếu một người sớm hết việc, kéo từ backlog (S-05, C-10, C-12, C-14, C-16).
- Cân bằng đã kiểm tra lại ngày 18/11 (tổng cộng bằng script, đều dưới 240 giờ): Lead 180, M4 154, M3 150, M2 140; chênh lệch giữa người nhiều nhất và ít nhất 40 giờ (bản 17/11: khoảng 18 giờ). Lead cao nhất vì thêm các API cho khung Trợ lý; nếu Lead quá tải, chuyển T-045 và T-046 sang M2 (thấp nhất). Trung tâm thông báo đã bỏ nên M4 không còn việc đó.
- Phụ thuộc cần chốt sớm: schema thẻ (T-043) chặn M2, M3, M4. Trong khi chờ, frontend dựng thẻ từ `GET /cases/{id}` qua một lớp dựng thẻ duy nhất. API theo tiết (PR #20, T-042) cần merge trước khi M3 làm thẻ phương án và thẻ người thay.
- Khung Trợ lý chỉ **đề xuất**; mọi thẻ và nút phải hoạt động khi LLM lỗi (cần có test cho trường hợp này, thuộc T-017 và T-037).
- Thứ tự cắt nếu G1 trễ (> 2 tuần): **bỏ S-08 (P1) trước**, rồi S-06 (xin miễn, dạy bù; giữ bố trí và báo hoàn thành) → thu hẹp S-04. Duyệt đã chỉ còn một bước nên không còn việc "gộp HITL còn 1 cấp".
- S-08 (T-035) chỉ bắt đầu sau cổng G2 nếu đúng tiến độ; làm 2 giai đoạn: GĐ1 điều chỉnh khi phát sinh, GĐ2 lập TKB cả kỳ chỉ khi GĐ1 xong sớm.
- Tên M2–M4 sẽ điền khi nhóm xác nhận.
