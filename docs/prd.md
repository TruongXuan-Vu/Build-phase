# PRD — Trợ lý điều phối vắng mặt & dạy thay cho trường THCS

**Phiên bản:** 2.0 (tách từ Brief/PRD v1.2, áp dụng thay đổi v0.4)   **Đội:** P-069 (G18 / T069)   **Ngày:** 15/11/2026
**Trạng thái:** DRAFT chờ mentor duyệt. Khi code lệch PRD, sửa PRD trong cùng PR với code.

## 1. Bối cảnh & Mục tiêu
BO-07 gốc dừng ở quyết định duyệt đơn nghỉ. Ở trường học, câu hỏi khó nhất là hậu quả sau khi duyệt: ai dạy thay, có trùng lịch không, đúng chuyên môn không, tuần đó có tiết kiểm tra không. Đề tài mở rộng BO-07 thành một lõi *agentic case management* dùng chung, cấu hình bằng domain pack (YAML):

*Tiếp nhận → kiểm tra chính sách/số dư → phân tích hệ quả → đề xuất người dạy thay → cảnh báo gián đoạn → HITL phê duyệt → theo dõi sau duyệt.*

- **Thời gian:** 6 tuần (BTC xác nhận 14/11/2026), 4 người × 40 giờ/tuần = 24 người-tuần.
- **Môi trường thử nghiệm:** Trường Tiểu học và THCS Mậu Lâm (dự kiến, chưa xác nhận). UBND xã **đã loại khỏi phạm vi**.
- **Một pack mở rộng (Trường THCS)** + pack doanh nghiệp tối thiểu chỉ là file cấu hình, dùng để nghiệm thu BO-07 gốc ở G1.
- **Mục tiêu đo được:** K1 ≥ 90% ca tới HITL không sửa tay; K6 = 100% phép tính do code; K5 = 0 trích dẫn bịa lọt qua verifier. K2 (hit@3 ≥ 70%) và K8 (< 0,02 USD/ca) là mục tiêu thăm dò/tham khảo, không phải cam kết.
- **Chống bịa:** sản phẩm không tự phê duyệt, không tự tính toán bằng LLM, không trả lời chính sách không có trích dẫn.

## 2. User personas
| Vai trò | Mô tả | Mục tiêu chính | Quyền hạn |
|---|---|---|---|
| Giáo viên | Người xin nghỉ; cũng có thể là người được đề xuất dạy thay | Tạo đơn nhanh, biết kết quả; chấp nhận/từ chối dạy thay | Tạo, xem, hủy đơn của mình; phản hồi đề nghị dạy thay |
| Giáo vụ | Quản lý thời khóa biểu, tổ chức dạy thay | Có phương án thay thế hợp lệ, thấy tác động lên lịch | Xem toàn bộ đơn đang xử lý, xác nhận phân công, xem impact |
| Tổ trưởng chuyên môn (duyệt cấp 1) | Duyệt đơn của tổ | Duyệt nhanh với đủ bằng chứng | Duyệt/từ chối/yêu cầu sửa đơn của tổ |
| Hiệu trưởng (duyệt cấp 2) | Duyệt cuối ca vượt ngưỡng | Chỉ xem ca cần quyết định | Duyệt cuối, xem toàn trường |
| Điều phối viên (Domain Admin) | Cấu hình pack, xử lý ngoại lệ | Pack đúng quy chế trường | Sửa YAML pack, xem dashboard |

RBAC: giáo viên chỉ thấy đơn của mình; tổ trưởng thấy đơn của tổ; hiệu trưởng thấy toàn trường. Mọi truy vấn gắn `tenant_id`.

## 3. User stories
Ưu tiên: P0 (bắt buộc MVP) / P1 / P2. Tiêu chí nghiệm thu đầy đủ ở bảng cuối mục.

| Mã | Story | Ưu tiên |
|---|---|---|
| US-001 | Là giáo viên, tôi muốn tạo đơn nghỉ qua chat, để agent kiểm tra số dư và chính sách giúp tôi (C-01, C-02, C-03) | P0 |
| US-002 | Là giáo vụ, tôi muốn xem đề xuất 2–3 giáo viên dạy thay, để chọn người phù hợp mà không phải tra tay (S-02, S-03) | P0 |
| US-003 | Là tổ trưởng, tôi muốn duyệt cấp 1 trên một màn hình có phương án và cảnh báo gián đoạn, để quyết định có căn cứ (C-07, S-04) | P0 |
| US-004 | Là hiệu trưởng, tôi muốn chỉ duyệt cuối các ca vượt ngưỡng, để không phải xem mọi đơn (C-06) | P0 |
| US-005 | Là điều phối viên, tôi muốn cấu hình pack bằng YAML, để đổi quy chế mà không sửa code lõi (XD-01) | P0 |
| US-006 | Là giáo viên được đề xuất dạy thay, tôi muốn chấp nhận hoặc từ chối, để hệ thống chuyển sang người kế tiếp nếu tôi từ chối (S-06) | P0 |
| US-007 | Là giáo viên, tôi muốn báo nghỉ đột xuất cùng ngày và được xử lý ưu tiên (C-15 dạng cấu hình) | P0 |
| US-008 | Là nhân viên doanh nghiệp (pack config), tôi muốn tạo đơn và được quản lý duyệt 2 cấp, để nghiệm thu BO-07 gốc ở G1 | P0 |
| US-009 | Là người duyệt, tôi muốn xem thông báo và audit trail trong ứng dụng (C-08, C-09 in-app) | P0 |
| US-010 | Là giáo vụ, tôi muốn hệ thống đề xuất điều chỉnh thời khóa biểu khi có phát sinh (giáo viên nghỉ dài, đổi tiết), để giảm việc xếp lại bằng tay (S-08). Giai đoạn 1: điều chỉnh khi phát sinh. Giai đoạn 2: đề xuất lập TKB cả kỳ theo ràng buộc, chỉ làm khi giai đoạn 1 xong sớm | P1 |

| Mã | Tiêu chí nghiệm thu |
|---|---|
| US-001 | Đơn đúng cấu trúc ≥ 90% (F1); số dư tính bằng code đúng 100% |
| US-002 | Đề xuất vi phạm ràng buộc cứng (trùng lịch, vượt số tiết tối đa) = 0% |
| US-003 | HITL gate có đủ bằng chứng trên 1 màn hình; recall cảnh báo ≥ 80% |
| US-004 | Ca vượt ngưỡng đi qua cấp 2 trong 100% trường hợp |
| US-005 | Đổi config không sửa code lõi; cấu hình pack Trường < 2 ngày công (K9) |
| US-006 | Từ chối → tự chuyển đề xuất kế tiếp; nhắc nếu chưa phản hồi |
| US-007 | Bật cấu hình urgent → rút gọn bước duyệt + thông báo in-app ưu tiên |
| US-008 | Demo end-to-end BO-07 gốc trên file config, không code riêng |
| US-009 | Mọi bước có audit; thông báo hiển thị trong ứng dụng, không gửi email/Zalo |
| US-010 | Phương án điều chỉnh không vi phạm ràng buộc cứng (trùng lịch, vượt số tiết tối đa) = 0%; giáo vụ xem, sửa và chốt phương án (agent không tự ghi TKB mới) |

## 4. Luồng chính (happy path)
1. Giáo viên đăng nhập, mở chat, gõ: "Em xin nghỉ thứ Hai tuần sau vì việc gia đình".
2. Agent bóc tách thành đơn có cấu trúc (loại nghỉ, ngày, số tiết bị ảnh hưởng); thiếu thông tin thì hỏi lại.
3. Code tính số dư phép và số ngày làm việc (có lịch nghỉ lễ); agent trả lời chính sách kèm trích dẫn nguyên văn, đã qua verifier.
4. Hệ thống sinh đơn chuẩn; giáo viên xem và bấm **Gửi duyệt**. Đây là hành động rủi ro đầu tiên (xem mục 5).
5. Agent tính cảnh báo gián đoạn (lớp nào, tiết nào, có tuần kiểm tra không) và đề xuất 2–3 giáo viên dạy thay kèm lý do xếp hạng.
6. Tổ trưởng nhận thông báo in-app, mở màn hình duyệt, xem đơn, phương án, cảnh báo, trích dẫn; chọn Duyệt / Từ chối / Yêu cầu sửa.
7. Ca vượt ngưỡng số ngày: hiệu trưởng duyệt cấp 2.
8. Giáo vụ xác nhận phân công; giáo viên được đề xuất nhận thông báo và chấp nhận (S-06). Từ chối thì chuyển người kế tiếp.
9. Ca chuyển `completed`; mọi bước đã ghi audit log; giáo viên nhận kết quả.

## 5. Human-in-the-loop
Agent chỉ **đề xuất**. Không có hành động rủi ro nào được thực hiện nếu chưa có xác nhận của người.

| Hành động rủi ro | Ai xác nhận | Ở bước nào | Thông tin hiển thị trước khi bấm |
|---|---|---|---|
| Gửi đơn vào quy trình duyệt | Giáo viên | Bước 4 | Đơn chuẩn, số dư còn lại, trích dẫn chính sách, ngày đã chuẩn hóa |
| Duyệt / từ chối đơn | Tổ trưởng, hiệu trưởng | Bước 6–7 | Đơn, phương án thay thế + lý do xếp hạng, cảnh báo gián đoạn, trích dẫn, kết quả tính toán |
| Chốt phân công dạy thay | Giáo vụ + giáo viên được đề xuất | Bước 8 | Lịch của người thay, số tiết/tuần, lớp bị ảnh hưởng, tiết kiểm tra |
| Hủy hoặc sửa đơn đã duyệt | Người tạo + người duyệt | Sau duyệt | Ảnh hưởng tới phân công đã chốt |
| Ghi dữ liệu (DB, trạng thái) | Hệ thống, sau khi người xác nhận | Mọi bước | Mỗi ghi có audit: ai, khi nào, kết quả công cụ |

Guardrail nằm **trong code** (state machine bắt buộc có người duyệt trước khi chuyển trạng thái), không chỉ trong prompt. Case không bao giờ tự duyệt 100%.

## 6. Xử lý lỗi & giới hạn
| Tình huống | Hệ thống hiển thị / làm gì |
|---|---|
| Agent không hiểu đơn hoặc thiếu trường | Hỏi lại cụ thể trường thiếu; nếu vẫn không đủ, chuyển người xử lý (kiểm tra schema/trường bắt buộc bằng code; C-12 đầy đủ nằm ở backlog) |
| Không tìm thấy chính sách liên quan | Trả "không tìm thấy trong văn bản hiện có", không đoán |
| Trích dẫn không khớp corpus | Verifier chặn, ghi log, hiện "chưa xác minh được nguồn" |
| LLM trả sai định dạng | Thử lại có giới hạn; hết lượt thì `finalize_with_partial` và báo người dùng |
| Hết quota / provider lỗi | Chuyển model dự phòng; nếu vẫn lỗi hiện "tạm thời chưa xử lý được", ca giữ trạng thái và không mất (checkpoint) |
| Không có người thay hợp lệ | Hiện "không có giáo viên thỏa ràng buộc", chuyển giáo vụ xử lý tay |
| Case xử lý chậm (5–20 giây) | Hiện trạng thái "đang xử lý" kèm tiến độ; chạy bất đồng bộ |

**Hệ thống KHÔNG làm được:** không theo dõi tiến độ bài giảng so với phân phối chương trình hay việc tiết dạy thay đã diễn ra thật (không có dữ liệu này); không gửi email/Zalo; không kết nối hệ thống thật của trường; kết quả trên dữ liệu mẫu chưa phản ánh triển khai thực tế. Các giới hạn này được nói thẳng trên giao diện.

## 7. Dữ liệu
Chỉ dùng dữ liệu **công khai, mô phỏng hoặc ẩn danh**.
| Tầng | Nội dung | Nguồn | Ghi chú |
|---|---|---|---|
| T1 — Chính sách | Bộ luật Lao động 2019, quy định nghỉ của viên chức/giáo viên, quy chế trường, lịch nghỉ lễ | Công khai | Mỗi văn bản kiểm tra hiệu lực trước khi đưa vào corpus |
| T2 — Cấu trúc | TKB 20 lớp, 30 giáo viên, lịch kiểm tra, danh sách GV | Dựng mẫu, đối chiếu phỏng vấn | File mẫu nội bộ, có nhãn |
| T3 — Quy trình | Cách duyệt, chọn người thay | Phỏng vấn 3–4 giáo viên (dự phòng) + 3 Google Forms | PII thật không qua API bên thứ ba |

Bộ test: ~60 ca có nhãn (40 Trường + 20 BO-07). Báo cáo ghi rõ T1/T2/T3 và không tuyên bố triển khai thực tế.

## 8. Tech stack (dự kiến)
- **Backend:** Python 3.12, FastAPI, LangGraph. **Frontend:** React + Vite (TypeScript) + Tailwind, ứng dụng một trang (SPA) sau đăng nhập; không dùng Next.js vì backend là FastAPI riêng và không cần SSR/SEO.
- **LLM:** Mistral (chính), Gemini (dự phòng + judge), Groq (demo). **Pin tên model cụ thể ở W1**, không dùng alias `-latest`.
- **RAG:** PostgreSQL + pgvector (Supabase); embedding cục bộ `intfloat/multilingual-e5-small` (384 chiều), chốt trước khi tạo bảng.
- **Khác:** Redis, Langfuse, RAGAS. **Deploy:** Render (BE) + Vercel (FE). **Auth:** JWT + RBAC.

## 9. Known Ambiguities
| # | Điều chưa chốt | Dự định chốt |
|---|---|---|
| 1 | Trường Mậu Lâm có đồng ý làm đối tác không | Cuối W1; nếu không, K2 đo bằng nhãn nhóm và nêu giới hạn |
| 2 | Tần suất giáo viên nghỉ thật (giá trị sản phẩm) | Trước G0 (cuối W2), theo ngưỡng X đặt trước survey |
| 3 | Tên LLM model cụ thể (Gemini 2.5 Flash route sang 3.x từ 01/12/2026) | W1 |
| 4 | Ngưỡng độ lệch phân công (K10) | Hỏi mentor, trước G1 |
| 5 | Ngày bắt đầu/kết thúc chính thức của 6 tuần | Chờ BTC/mentor |
| 6 | Hiệu lực một số văn bản chính sách (một số mốc cuối 2026) | Rà từng văn bản trước khi vào corpus, W2 |
| 7 | Vertical slice BO-07 có xong trong 2 tuần không | Điểm đo tốc độ cuối W3; nếu trễ cắt S-08 trước, rồi S-06, gộp HITL 1 cấp, thu hẹp S-04 |
| 8 | S-08 điều chỉnh TKB có cần thêm nguồn dữ liệu (số tiết/môn, phòng học) ngoài TKB mẫu không | Quyết ở G0 (cuối W2) sau khi có kết quả phỏng vấn giáo vụ. Phạm vi đã chốt gồm cả hai giai đoạn; giai đoạn 2 (lập TKB cả kỳ) khó hơn nhiều so với thay giáo viên nên là việc cắt đầu tiên, và cần định nghĩa ràng buộc cứng/mềm trước khi làm |

**Phạm vi (tóm tắt):** In-scope gồm C-01..C-09, C-11, C-15 (dạng cấu hình), XD-01, XD-02 rút gọn (`tenant_id`), pack Trường S-01..S-04 và S-06. **S-08 ở mức P1, làm theo 2 giai đoạn**: giai đoạn 1 là điều chỉnh TKB khi có phát sinh; giai đoạn 2 là đề xuất lập TKB cả kỳ, chỉ làm khi giai đoạn 1 xong và G3 (cuối W5) đúng tiến độ. S-08 chỉ bắt đầu sau khi G2 (cuối W4) đúng tiến độ và là việc đầu tiên bị cắt nếu G1/G2 trễ. Backlog: S-05, S-07, C-10, C-12..C-14, C-16, XD-03, NF-05.
