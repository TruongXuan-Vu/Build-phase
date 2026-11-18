# Phân công M1–M4 (sau khi bỏ pack UBND xã)

**Đội:** P-069 (G18 / T069)   **Cập nhật:** 17/11/2026   **Trạng thái:** DRAFT chờ nhóm xác nhận   **Hạn G2:** 22/11/2026

## Thay đổi ngày 17/11 (Quy trình v2)
- Theo **Quy trình v2** (ý kiến thành viên nhóm, đã xác nhận, **chưa kiểm chứng với trường**): vai trò gồm giáo viên, tổ trưởng, thành viên BGH, hiệu trưởng, điều phối viên; **bỏ vai trò giáo vụ**. Duyệt MỘT bước theo cơ sở (hiệu trưởng, hoặc BGH được ủy quyền), tổ trưởng không duyệt; tổ trưởng, hiệu trưởng và BGH được ủy quyền bố trí người thay và xử lý xin miễn/dạy bù; người thay không từ chối tùy ý. Chi tiết ở `docs/ontology.md`, `docs/api-contract.md`.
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
| M1 — Lead | Vũ Văn Trường | Lõi: state machine duyệt một bước theo cơ sở + ủy quyền BGH, bố trí/xin miễn/dạy bù, audit, RBAC, `tenant_id`, thông báo in-app; nền frontend (API client, đăng nhập, phân quyền trang, mock) | Điều phối, báo cáo mentor, gặp đối tác, review PR của M4 |
| M2 | Vũ Xuân Trường | AI layer: intake, Policy RAG + citation verifier, guardrail, chat UI (S1) + trạng thái xử lý/lỗi (S4, S5) | Eval harness, KPI, chi phí LLM; review PR của M1 |
| M3 | Lê Huy Anh | Pack Trường: S-01..S-04, S-06 (+ S-08 mức P1), UI điều phối dạy thay cho tổ trưởng/hiệu trưởng/BGH (S2) + impact view + màn người thay báo hoàn thành/xin miễn (S7) + màn ủy quyền duyệt cho hiệu trưởng (S8) + trạng thái rỗng (S6), wireframe | Dẫn research ở trường; review PR của M4 |
| M4 | Nguyễn Tấn Dũng | Compute tools (C-03, C-04, lịch nghỉ lễ), C-15 cấu hình, dữ liệu T2, màn hình HITL (S3), khung giao diện chung + thông báo in-app, deploy/CI, config pack DN | Desk research, user testing; review PR của M2 |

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
| T-015 | Slice BO-07: intake + RAG trích dẫn + chat UI | S2 · W3 | P0 | – | 32 | – | – |  |
| T-016 | Slice BO-07: compute số dư (C-03) + pack DN config | S2 · W3 | P0 | – | – | – | 12 |  |
| T-017 | Slice BO-07: màn hình HITL v1 | S2 · W3 | P0 | – | – | – | 12 | Chuyển từ Lead sang M4 |
| T-018 | Deploy staging (Render + Vercel) | S2 · W3 | P0 | 2 | 4 | – | 2 | M2 làm, M4 hỗ trợ |
| T-019 | Cổng G1: demo BO-07 + đo tốc độ | S2 · W3 | P0 | 4 | 4 | 4 | 4 | Slice > 2 tuần → cắt tiếp |
| T-020 | Lõi: C-06 duyệt một bước theo cơ sở + ủy quyền, C-08, C-09 in-app, `tenant_id` | S3 · W4 | P0 | 24 | – | – | – |  |
| T-021 | C-11 verifier đầy đủ + guardrail trong code | S3 · W4 | P0 | – | 12 | – | – | Chặn ở code, không chỉ prompt |
| T-022 | Compute: C-04 trùng lịch, lịch nghỉ lễ, C-15 cấu hình | S3 · W4 | P0 | – | – | – | 14 |  |
| T-023 | Pack Trường: S-01..S-04 (đề xuất thay, cảnh báo gián đoạn) | S3 · W4 | P0 | – | – | 28 | – |  |
| T-024 | S-06 bố trí người thay, xin miễn, dạy bù + UI điều phối (tổ trưởng/hiệu trưởng/BGH) + impact view | S3 · W4–W5 | P0 | – | – | 20 | – |  |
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
| T-037 | Màn trạng thái đang xử lý (S4) + lỗi / không trả lời được (S5) | S2 · W3 | P0 | – | 6 | – | – | Ngoài T-015 (S1 đã tính trong T-015) |
| T-038 | Màn người thay báo hoàn thành / xin miễn (S7) + trạng thái rỗng (S6) | S3 · W4 | P0 | – | – | 6 | – | UI của S-06; S2 đã tính trong T-024 |
| T-039 | Khung giao diện chung (component dùng lại, hộp thoại xác nhận) + trung tâm thông báo in-app | S2–S3 · W3–W4 | P0 | – | – | – | 10 | Phụ thuộc API thông báo (Lead bổ sung nếu kịp); M4 làm phần khung giao diện chung trước, trung tâm thông báo làm sau nếu API `/notifications` chưa có; S3 đã tính trong T-017 |
| T-040 | Màn ủy quyền duyệt (S8): hiệu trưởng tạo, xem, thu hồi ủy quyền theo cơ sở; BGH xem của mình | S3 · W4 | P0 | – | – | 8 | – | Giao M3 (M4 gần đầy việc); API `/delegations` đã có |
| T-041 | Backend Quy trình v2: cơ sở (campus), ủy quyền duyệt, duyệt một bước, bố trí / xin miễn / dạy bù | S3 · W4 | P0 | 8 | – | – | – | Xong về code, chờ review; ngoài T-014 và T-020 (tính phần cơ sở, ủy quyền, xin miễn, dạy bù) |
| | **Tổng giờ việc** | | | **148** | **130** | **148** | **146** | |

## Phân công màn hình frontend
Màn hình lấy từ `docs/ui-flow.md`. API là các endpoint trong `docs/api-contract.md`; làm khi backend chưa sẵn sàng thì dùng `npm run dev:mock`.

| Màn | Người dùng | Người làm | Task | API chính |
|---|---|---|---|---|
| S0 Đăng nhập | Tất cả | M1 | T-036 | `POST /auth/login`, `GET /me` |
| S1 Chat tạo đơn nghỉ | Giáo viên | M2 | T-015 | `POST /chat`, `POST /cases`, `POST /cases/{id}/submit` |
| S2 Bảng điều phối dạy thay | Tổ trưởng (cùng tổ), hiệu trưởng, BGH được ủy quyền | M3 | T-024 | `GET /cases`, `GET /cases/{id}/substitutes`, `POST /cases/{id}/assignment`, `POST /cases/{id}/exemption/resolve`, `POST /cases/{id}/makeup` |
| S3 Xác nhận / duyệt (HITL) | Hiệu trưởng, BGH được ủy quyền | M4 | T-017 | `GET /cases/{id}`, `POST /cases/{id}/decision` |
| S4 Đang xử lý, S5 Lỗi | Tất cả | M2 | T-037 | polling `GET /cases/{id}`, lỗi chuẩn `{"error": {...}}` |
| S6 Trạng thái rỗng | Tất cả | M3 | T-038 | – |
| S7 Người thay báo hoàn thành / xin miễn | Giáo viên được bố trí | M3 | T-038 | `POST /cases/{id}/report-done`, `POST /cases/{id}/exemption` |
| S8 Ủy quyền duyệt | Hiệu trưởng (BGH xem của mình) | M3 | T-040 | `POST/GET /delegations`, `DELETE /delegations/{id}` |
| Thông báo in-app, khung chung | Tất cả | M4 | T-039 | `GET /notifications` (chưa có) |

Quy ước: mỗi màn một PR nhỏ, review chéo M1↔M2 và M3↔M4 như trên; không commit `.env`; thêm trang mới thì khai báo ở `frontend/src/auth/access.ts`.

## Ghi chú
- Mỗi người cam kết 40 giờ/tuần × 6 tuần = 240 giờ. Bảng chỉ tính các việc đã liệt kê (~130–148 giờ/người); phần còn lại là dự phòng cho debug, làm lại, họp, học công cụ và tích hợp. Nếu một người sớm hết việc, kéo từ backlog (S-05, C-10, C-12, C-14, C-16).
- Cân bằng đã kiểm tra: chênh lệch giữa người nhiều nhất và ít nhất khoảng 18 giờ (Lead và M3 cao nhất, M4 sát sau, M2 thấp nhất; nếu M4 quá tải, chuyển trung tâm thông báo trong T-039 sang M2).
- Thứ tự cắt nếu G1 trễ (> 2 tuần): **bỏ S-08 (P1) trước**, rồi S-06 (xin miễn, dạy bù; giữ bố trí và báo hoàn thành) → thu hẹp S-04. Duyệt đã chỉ còn một bước nên không còn việc "gộp HITL còn 1 cấp".
- S-08 (T-035) chỉ bắt đầu sau cổng G2 nếu đúng tiến độ; làm 2 giai đoạn: GĐ1 điều chỉnh khi phát sinh, GĐ2 lập TKB cả kỳ chỉ khi GĐ1 xong sớm.
- Tên M2–M4 sẽ điền khi nhóm xác nhận.
