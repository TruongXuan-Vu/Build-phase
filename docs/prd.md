# PRD — Trợ lý điều phối vắng mặt & dạy thay cho trường THCS

**Phiên bản:** 2.1 (2.0 tách từ Brief/PRD v1.2; 2.1 ngày 19/11/2026 khớp với bản đã triển khai trên `develop` sau PR #27)   **Đội:** P-069 (G18 / T069)   **Ngày:** 15/11/2026, cập nhật 19/11/2026
**Trạng thái:** DRAFT chờ mentor duyệt. Khi code lệch PRD, sửa PRD trong cùng PR với code.
**Quy trình duyệt:** duyệt một bước theo cơ sở, hiệu trưởng ủy quyền cho BGH, không còn giáo vụ, cấp 2 và ngưỡng số ngày (Quy trình v2, nay đã xác nhận với trường). Chi tiết ở `docs/ontology.md`.
**Đã xác nhận với trường 18/11/2026:** BGH duyệt đơn; tổ trưởng cùng tổ điều phối người dạy thay, hiệu trưởng/BGH chỉ điều phối dự phòng (tổ không có tổ trưởng, hoặc tổ trưởng là người nghỉ); tổ trưởng không duyệt; không có trần 5 tiết/ngày, 18 tiết/tuần; định mức 19 tiết/tuần (THCS), 23 (tiểu học), 35 tuần chỉ để thống kê; gợi ý ưu tiên người dạy thay ít nhất (xoay vòng); người dạy thay chỉ lấy trong cơ sở của đơn (gợi ý và bố trí tay). **Còn chờ xác nhận:** thứ Bảy có học không, giờ chuông từng tiết, ngưỡng ngày nghỉ ốm cần giấy khám. Cấu hình ở `packs/truong-thcs.yaml`, cách đo ở `docs/xd01-k9.md`.

## 1. Bối cảnh & Mục tiêu
BO-07 gốc dừng ở quyết định duyệt đơn nghỉ. Ở trường học, câu hỏi khó nhất là hậu quả sau khi duyệt: ai dạy thay, có trùng lịch không, đúng chuyên môn không, tuần đó có tiết kiểm tra không. Đề tài mở rộng BO-07 thành một lõi *agentic case management* dùng chung, cấu hình bằng domain pack (YAML):

*Tiếp nhận → kiểm tra chính sách/số dư → phân tích hệ quả → đề xuất người dạy thay → cảnh báo gián đoạn → HITL phê duyệt → theo dõi sau duyệt.*

- **Thời gian:** 6 tuần (BTC xác nhận 14/11/2026), 4 người × 40 giờ/tuần = 24 người-tuần.
- **Môi trường thử nghiệm:** một trường Tiểu học và THCS (ẩn danh; đã phỏng vấn nhân sự trường ngày 18/11/2026). UBND xã **đã loại khỏi phạm vi**.
- **Một pack mở rộng (Trường THCS)** + pack doanh nghiệp tối thiểu chỉ là file cấu hình, dùng để nghiệm thu BO-07 gốc ở G1.
- **Mục tiêu đo được:** K1 ≥ 90% ca tới HITL không sửa tay; K6 = 100% phép tính do code; K5 = 0 trích dẫn bịa lọt qua verifier. K2 (hit@3 ≥ 70%) và K8 (< 0,02 USD/ca) là mục tiêu thăm dò/tham khảo, không phải cam kết.
- **Chống bịa:** sản phẩm không tự phê duyệt, không tự tính toán bằng LLM, không trả lời chính sách không có trích dẫn.

## 2. User personas
| Vai trò | Mô tả | Mục tiêu chính | Quyền hạn |
|---|---|---|---|
| Giáo viên | Người xin nghỉ; cũng có thể là người được bố trí dạy thay | Tạo đơn nhanh, biết kết quả; báo hoàn thành hoặc xin miễn khi được bố trí dạy thay | Tạo, xem, hủy đơn của mình; báo hoàn thành hoặc xin miễn (kèm lý do) khi được bố trí |
| Tổ trưởng chuyên môn | Gửi đơn như giáo viên; sắp xếp người dạy thay cho tổ | Có phương án thay thế hợp lệ cho đơn của tổ, thấy tác động lên lịch | Tạo và gửi đơn của mình; xem đơn cùng tổ; bố trí người thay, xử lý xin miễn và dạy bù cho đơn cùng tổ. **Không duyệt** |
| Thành viên Ban Giám hiệu (BGH) | Gửi đơn như giáo viên; duyệt theo ủy quyền của hiệu trưởng cho từng cơ sở | Duyệt nhanh đơn của cơ sở được ủy quyền | Tạo và gửi đơn của mình; duyệt đơn của cơ sở được ủy quyền (đơn của người có vai trò BGH chỉ hiệu trưởng duyệt); bố trí người thay và xử lý xin miễn **chỉ ở vai dự phòng** (tổ không có tổ trưởng hoặc tổ trưởng là người nghỉ) |
| Hiệu trưởng | Duyệt đơn của mọi cơ sở; ủy quyền cho BGH | Chỉ xem ca cần quyết định | Duyệt (một bước), tạo/thu hồi ủy quyền, xem toàn trường; điều phối ở vai dự phòng như BGH. Không tạo đơn trong hệ thống (xin nghỉ ngoài hệ thống) |
| Quản trị (Domain Admin) | Cấu hình pack, theo dõi | Pack đúng quy chế trường | Sửa file YAML pack (không có màn sửa trong giao diện; kiểm tra bằng `scripts/check_pack.py`); xem toàn trường, nhật ký và thống kê số tiết dạy thay của từng người; không bấm duyệt hay bố trí |

Một tài khoản có thể có nhiều vai trò (ví dụ BGH kiêm giáo viên); quyền xét theo mọi vai trò, người dùng chọn vai trò khi đăng nhập. RBAC: mọi người thấy đơn của mình và ca mình được bố trí dạy thay; tổ trưởng thấy thêm đơn của tổ; BGH thấy thêm các cơ sở đang được ủy quyền; hiệu trưởng và quản trị thấy toàn trường. Mọi truy vấn gắn `tenant_id`. Đơn được định tuyến duyệt theo **cơ sở** của đơn, không theo số ngày hay loại nghỉ.

## 3. User stories
Ưu tiên: P0 (bắt buộc MVP) / P1 / P2. Tiêu chí nghiệm thu đầy đủ ở bảng cuối mục.

| Mã | Story | Ưu tiên |
|---|---|---|
| US-001 | Là giáo viên, tôi muốn tạo đơn nghỉ qua chat, để agent kiểm tra số dư và chính sách giúp tôi (C-01, C-02, C-03) | P0 |
| US-002 | Là tổ trưởng (hoặc hiệu trưởng, BGH được ủy quyền ở vai dự phòng), tôi muốn xem đề xuất 2–3 giáo viên dạy thay, để bố trí người phù hợp mà không phải tra tay (S-02, S-03) | P0 |
| US-003 | Là hiệu trưởng hoặc BGH được ủy quyền, tôi muốn duyệt đơn của cơ sở trên một màn hình có phương án và cảnh báo gián đoạn, để quyết định có căn cứ (C-07, S-04) | P0 |
| US-004 | Là hiệu trưởng, tôi muốn ủy quyền duyệt cho thành viên BGH theo từng cơ sở trong một khoảng ngày và thu hồi được, để đơn không bị chậm khi tôi vắng (C-06) | P0 |
| US-005 | Là điều phối viên, tôi muốn cấu hình pack bằng YAML, để đổi quy chế mà không sửa code lõi (XD-01) | P0 |
| US-006 | Là giáo viên được bố trí dạy thay, tôi muốn báo hoàn thành, hoặc gửi lý do chính đáng để xin miễn/đổi (không từ chối tùy ý), để người điều phối giữ phân công, đổi người hoặc xếp dạy bù (S-06) | P0 |
| US-007 | Là giáo viên, tôi muốn báo nghỉ đột xuất cùng ngày và được xử lý ưu tiên (C-15 dạng cấu hình) | P0 |
| US-008 | Là nhân viên doanh nghiệp (pack config), tôi muốn tạo đơn và được quản lý duyệt, để nghiệm thu BO-07 gốc ở G1 | P0 |
| US-009 | Là người duyệt, tôi muốn thấy việc cần mình xử lý và audit trail trong ứng dụng (C-08, C-09 in-app; việc cần xử lý hiện thành luồng trong khung Trợ lý thay cho trung tâm thông báo riêng) | P0 |
| US-010 | Là người điều phối (tổ trưởng; hiệu trưởng, BGH được ủy quyền ở vai dự phòng), tôi muốn hệ thống đề xuất điều chỉnh thời khóa biểu khi có phát sinh (giáo viên nghỉ dài, đổi tiết), để giảm việc xếp lại bằng tay (S-08). Giai đoạn 1: điều chỉnh khi phát sinh. Giai đoạn 2: đề xuất lập TKB cả kỳ theo ràng buộc, chỉ làm khi giai đoạn 1 xong sớm | P1 |

| Mã | Tiêu chí nghiệm thu |
|---|---|
| US-001 | Đơn đúng cấu trúc ≥ 90% (F1); số dư tính bằng code đúng 100% |
| US-002 | Đề xuất vi phạm ràng buộc cứng (trùng lịch, khác cơ sở, người thay đang nghỉ) = 0%; thứ tự gợi ý tất định, ưu tiên người dạy thay ít hơn. Trường không giới hạn số tiết dạy thay nên không có ràng buộc "vượt số tiết tối đa" |
| US-003 | HITL gate có đủ bằng chứng trên 1 màn hình; recall cảnh báo ≥ 80% |
| US-004 | Ủy quyền có hiệu lực theo cơ sở và khoảng ngày; hết hạn hoặc bị thu hồi thì BGH không duyệt được (403); duyệt theo ủy quyền ghi `acting_for` vào audit |
| US-005 | Đổi config không sửa code lõi; cấu hình pack Trường < 2 ngày công (K9) |
| US-006 | Người thay chỉ báo hoàn thành hoặc xin miễn kèm lý do; xin miễn xử lý được bằng giữ phân công, đổi người hoặc dạy bù; không tìm được người thay thì chuyển chờ dạy bù; nhắc nếu chưa phản hồi (chưa làm) |
| US-007 | Đơn đột xuất có cờ `urgent` → luồng nổi lên đầu nhóm "cần bạn xử lý" (nhắc lại theo giờ: chưa làm); luồng duyệt không đổi |
| US-008 | Demo end-to-end BO-07 gốc trên file config, không code riêng |
| US-009 | Mọi bước có audit (nhật ký toàn trường có lọc và xuất CSV); việc cần xử lý hiện trong ứng dụng, không gửi email/Zalo |
| US-010 | Phương án điều chỉnh không vi phạm ràng buộc cứng (trùng lịch, khác cơ sở) = 0%; người điều phối xem, sửa và chốt phương án (agent không tự ghi TKB mới) |

## 4. Luồng chính (happy path)
1. Giáo viên đăng nhập, mở chat, gõ: "Em xin nghỉ thứ Hai tuần sau vì việc gia đình".
2. Agent bóc tách thành đơn có cấu trúc (loại nghỉ, ngày, số tiết bị ảnh hưởng); thiếu thông tin thì hỏi lại.
3. Code tính số dư phép và số ngày làm việc (có lịch nghỉ lễ); agent trả lời chính sách kèm trích dẫn nguyên văn, đã qua verifier.
4. Hệ thống sinh đơn chuẩn; giáo viên xem và bấm **Gửi duyệt**. Đây là hành động rủi ro đầu tiên (xem mục 5).
5. Code tính cảnh báo gián đoạn (lớp nào, tiết nào, có trùng lịch kiểm tra không) và xếp hạng 2–3 giáo viên dạy thay (cùng môn, trống tiết, cùng cơ sở, ai dạy thay ít hơn lên trước); agent diễn giải lý do bằng lời.
6. Hiệu trưởng, hoặc BGH được ủy quyền cho cơ sở của đơn, thấy luồng "Đơn chờ duyệt" ở thanh bên khung Trợ lý, mở thẻ duyệt, xem đơn, phương án, cảnh báo, trích dẫn; chọn Duyệt / Từ chối / Yêu cầu sửa.
7. Chỉ MỘT bước duyệt, một người duyệt là đủ (không còn tổ trưởng duyệt cấp 1, cấp 2 hay ngưỡng số ngày). Đơn của BGH chỉ hiệu trưởng duyệt.
8. Sau duyệt, tổ trưởng cùng tổ bố trí người dạy thay theo từng tiết (hiệu trưởng hoặc BGH được ủy quyền làm thay khi tổ không có tổ trưởng hoặc tổ trưởng là người nghỉ). Người thay báo hoàn thành, hoặc gửi lý do chính đáng để xin miễn (S-06); người điều phối xử lý xin miễn bằng giữ phân công, đổi người hoặc xếp dạy bù. Không tìm được người thay thì chuyển chờ dạy bù.
9. Ca chuyển `completed`; mọi bước đã ghi audit log; giáo viên nhận kết quả.

## 5. Human-in-the-loop
Agent chỉ **đề xuất**. Không có hành động rủi ro nào được thực hiện nếu chưa có xác nhận của người.

| Hành động rủi ro | Ai xác nhận | Ở bước nào | Thông tin hiển thị trước khi bấm |
|---|---|---|---|
| Gửi đơn vào quy trình duyệt | Giáo viên | Bước 4 | Đơn chuẩn, số dư còn lại, trích dẫn chính sách, ngày đã chuẩn hóa |
| Duyệt / từ chối đơn | Hiệu trưởng, hoặc BGH được ủy quyền cho cơ sở | Bước 6–7 | Đơn, phương án thay thế + lý do xếp hạng, cảnh báo gián đoạn, trích dẫn, kết quả tính toán |
| Bố trí người dạy thay, xử lý xin miễn, xếp dạy bù | Tổ trưởng cùng tổ (hiệu trưởng, BGH được ủy quyền ở vai dự phòng) | Bước 8 | Lịch của người thay, số tiết/tuần, lớp bị ảnh hưởng, tiết kiểm tra, lý do xin miễn |
| Hủy hoặc sửa đơn đã duyệt | Người tạo + người duyệt | Sau duyệt | Ảnh hưởng tới phân công đã chốt |
| Ghi dữ liệu (DB, trạng thái) | Hệ thống, sau khi người xác nhận | Mọi bước | Mỗi ghi có audit: ai, khi nào, kết quả công cụ |

Guardrail nằm **trong code** (state machine bắt buộc có người duyệt trước khi chuyển trạng thái), không chỉ trong prompt. Case không bao giờ tự duyệt 100%.

**Cách làm HITL trong bản đã triển khai:** agent **không có tool ghi** (chỉ đọc và soạn nháp). Mọi hành động ở bảng trên là **nút trên thẻ**; máy chủ dựng thẻ và danh sách nút từ trạng thái ca, vai trò của người xem và ủy quyền đang hiệu lực (`docs/card-schema.md`), không do LLM quyết định. Bấm nút gọi REST kèm `version` (khóa lạc quan, trùng thì `409` và tải lại). Vì vậy thẻ và nút vẫn chạy khi LLM lỗi.

## 6. Xử lý lỗi & giới hạn
| Tình huống | Hệ thống hiển thị / làm gì |
|---|---|
| Agent không hiểu đơn hoặc thiếu trường | Hỏi lại cụ thể trường thiếu; nếu vẫn không đủ, chuyển người xử lý (kiểm tra schema/trường bắt buộc bằng code; C-12 đầy đủ nằm ở backlog) |
| Không tìm thấy chính sách liên quan | Trả "không tìm thấy trong văn bản hiện có", không đoán |
| Trích dẫn không khớp corpus | Verifier chặn, ghi log, hiện "chưa xác minh được nguồn" |
| LLM trả sai định dạng | Thử lại có giới hạn; hết lượt thì `finalize_with_partial` và báo người dùng |
| Hết quota / provider lỗi / chưa có key | Chưa có key: Trợ lý tắt, trả một câu báo chưa cấu hình. Provider lỗi hay hết quota: câu trả lời báo lỗi; hiện băng "Trợ lý tạm thời không trả lời được" khi cần; thẻ và nút vẫn dùng đủ, ca không mất |
| Không có người thay hợp lệ | Hiện "không có giáo viên thỏa ràng buộc"; người điều phối chuyển ca sang chờ dạy bù hoặc bố trí tay |
| Case xử lý chậm (5–20 giây) | Hiện trạng thái "đang xử lý" kèm tiến độ; chạy bất đồng bộ |

**Hệ thống KHÔNG làm được:** không theo dõi tiến độ bài giảng so với phân phối chương trình hay việc tiết dạy thay đã diễn ra thật (không có dữ liệu này); không gửi email/Zalo; không kết nối hệ thống thật của trường; kết quả trên dữ liệu mẫu chưa phản ánh triển khai thực tế. Các giới hạn này được nói thẳng trên giao diện.

## 7. Dữ liệu
Chỉ dùng dữ liệu **công khai, mô phỏng hoặc ẩn danh**.
| Tầng | Nội dung | Nguồn | Ghi chú |
|---|---|---|---|
| T1 — Chính sách | Bộ luật Lao động 2019, quy định nghỉ của viên chức/giáo viên, quy chế trường, lịch nghỉ lễ | Công khai | Mỗi văn bản kiểm tra hiệu lực trước khi đưa vào corpus |
| T2 — Cấu trúc | TKB, lịch kiểm tra, danh sách GV | Bộ mẫu tổng hợp có nhãn trong repo (`eval/datasets/school_t2_sample.json`) + **TKB thật của trường đã ẩn danh** (16 lớp, 59 mã GV), chỉ lưu ở `data/` trên máy | File gốc và bảng ánh xạ tên không vào repo, không gửi ra dịch vụ ngoài |
| T3 — Quy trình | Cách duyệt, ủy quyền, chọn người thay | Phỏng vấn nhân sự trường (4 buổi, 18/11/2026) + Google Forms | PII thật không qua API bên thứ ba; transcript chỉ lưu trên máy |

Bộ test: bộ hàm thuần (40 ca engine Trường, quy tắc và trích dẫn, 26 ca quy chế, 3 ca bàn giao, 9 ca bố trí lệch gợi ý) cộng bộ 181 ca chạy trên TKB thật ẩn danh (nhãn lưu ở `data/`), chạy mặc định, không cần key; bộ Trợ lý (23 Trường, 13 công bằng, 30 theo vai trò, 20 BO-07) chỉ chạy với `--llm`, 3 lượt (`eval/README.md`). Báo cáo ghi rõ T1/T2/T3 và không tuyên bố triển khai thực tế.

## 8. Tech stack (đã triển khai, 19/11/2026)
- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2 + Alembic, LangGraph, Pydantic v2. **DB:** PostgreSQL (SQLite khi dev). **Frontend:** React 19 + Vite (TypeScript) + Tailwind 4, ứng dụng một trang (SPA) sau đăng nhập; không dùng Next.js vì backend là FastAPI riêng và không cần SSR/SEO. Trợ lý trả lời qua SSE (`POST /chat/stream`).
- **LLM:** OpenAI, `gpt-4o` sinh câu trả lời, `gpt-4o-mini` phân loại và chấm (judge). Không có model dự phòng: chưa có key thì Trợ lý tắt; provider lỗi thì câu trả lời báo lỗi. Cần ghim bản model có ngày (snapshot) trước khi chạy eval chính thức, không dùng alias.
- **RAG:** embedding cục bộ `intfloat/multilingual-e5-small` (384 chiều, fastembed/ONNX) + **Chroma** lưu trên đĩa; thiếu model hoặc index thì tìm từ khóa. Đoạn trích dẫn luôn lấy nguyên văn từ kho văn bản theo id (`docs/policy-rag.md`). Thay cho PostgreSQL + pgvector ở bản dự kiến: đủ cho kho văn bản nhỏ, không cần dịch vụ ngoài.
- **Khác:** chấm bằng LLM-judge tự viết (`eval/judge.py`) thay cho RAGAS. Observability: Langfuse hoặc LangSmith **chưa chốt**. **Deploy:** Render (BE) + Vercel (FE), **chưa deploy**. **Auth:** JWT + RBAC, tài khoản nhiều vai trò. **CI:** GitHub Actions (ruff, pytest, lint/test/build frontend).

## 9. Known Ambiguities
| # | Điều chưa chốt | Dự định chốt |
|---|---|---|
| 1 | Trường thử nghiệm (ẩn danh) có đồng ý làm đối tác không. **18/11:** đã phỏng vấn nhân sự trường và nhận TKB thật (ẩn danh); user testing với người dùng thật còn chờ | G3; nếu không có người dùng thật, K2 đo bằng nhãn nhóm và nêu giới hạn |
| 2 | Tần suất giáo viên nghỉ thật (giá trị sản phẩm) | Trước G0 (cuối W2), theo ngưỡng X đặt trước survey |
| 3 | Tên LLM model cụ thể. **Đã chọn OpenAI** `gpt-4o` / `gpt-4o-mini`; còn ghim bản snapshot có ngày | Trước eval LLM chính thức (G3) |
| 4 | Ngưỡng độ lệch phân công (K10) | Hỏi mentor, trước G1 |
| 5 | Ngày bắt đầu/kết thúc chính thức của 6 tuần | Chờ BTC/mentor |
| 6 | Hiệu lực một số văn bản chính sách (một số mốc cuối 2026) | Rà từng văn bản trước khi vào corpus, W2 |
| 7 | Vertical slice BO-07 có xong trong 2 tuần không | Điểm đo tốc độ cuối W3; nếu trễ cắt S-08 trước, rồi S-06 (xin miễn, dạy bù), thu hẹp S-04; duyệt đã chỉ còn một bước |
| 8 | S-08 điều chỉnh TKB có cần thêm nguồn dữ liệu (số tiết/môn, phòng học) ngoài TKB mẫu không | Quyết ở G0 (cuối W2) sau khi có kết quả phỏng vấn người lo thời khóa biểu. Phạm vi đã chốt gồm cả hai giai đoạn; giai đoạn 2 (lập TKB cả kỳ) khó hơn nhiều so với thay giáo viên nên là việc cắt đầu tiên, và cần định nghĩa ràng buộc cứng/mềm trước khi làm |
| 9 | Quy trình v2 (một bước duyệt theo cơ sở, hiệu trưởng ủy quyền cho BGH, người thay không từ chối tùy ý, tổ trưởng không duyệt). **Đã xác nhận với trường 18/11:** BGH duyệt, tổ trưởng không duyệt, tổ trưởng cùng tổ điều phối, hiệu trưởng/BGH dự phòng. Còn mở: BGH duyệt trực tiếp hay chỉ khi được hiệu trưởng ủy quyền (code hiện: theo ủy quyền); hiệu trưởng là cấp trường hay theo cơ sở (đang giả định cấp trường) | Phỏng vấn nhà trường, trước G1 |
| 10 | Giới hạn số lần xin miễn: luồng xin miễn, người điều phối chọn "giữ phân công", ca quay lại S7 có thể lặp vô hạn. **Code hiện:** tối đa 1 lần xin miễn mỗi người mỗi ca (`max_exemption_requests: 1`), sau đó chỉ còn đổi người hoặc dạy bù | Xác nhận với trường |
| 11 | Thứ Bảy có học không; giờ chuông từng tiết; nghỉ ốm bao nhiêu ngày thì cần giấy khám | Hỏi lại trường; trả lời xong thì chỉ sửa pack |
| 12 | Observability: Langfuse hay LangSmith | Trước G3 |

**Phạm vi (tóm tắt):** In-scope gồm C-01..C-09, C-11, C-15 (dạng cấu hình), XD-01, XD-02 rút gọn (`tenant_id`), pack Trường S-01..S-04 và S-06. **S-08 ở mức P1, làm theo 2 giai đoạn**: giai đoạn 1 là điều chỉnh TKB khi có phát sinh; giai đoạn 2 là đề xuất lập TKB cả kỳ, chỉ làm khi giai đoạn 1 xong và G3 (cuối W5) đúng tiến độ. S-08 chỉ bắt đầu sau khi G2 (cuối W4) đúng tiến độ và là việc đầu tiên bị cắt nếu G1/G2 trễ. Backlog: S-05, S-07, C-10, C-12..C-14, C-16, XD-03, NF-05.
