# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Nhân sự trường THCS (đối tác thử nghiệm dự kiến: một trường THCS (ẩn danh), chưa xác nhận). Năm vai trò, chung một ứng dụng:

- **Giáo viên**: xin nghỉ qua chat; có thể được bố trí dạy thay, khi đó báo hoàn thành hoặc xin miễn kèm lý do. Người được bố trí dạy thay dùng **điện thoại là chính** (nhận việc giữa các tiết, trong hành lang), việc phải xong trong vài chạm.
- **Tổ trưởng chuyên môn**: xin nghỉ như giáo viên; điều phối người dạy thay cho đơn cùng tổ; **không duyệt**. Chủ yếu máy tính, thỉnh thoảng điện thoại.
- **Thành viên Ban Giám hiệu (BGH)**: duyệt và điều phối theo ủy quyền của hiệu trưởng cho từng cơ sở. Chủ yếu máy tính.
- **Hiệu trưởng**: duyệt đơn, tạo và thu hồi ủy quyền, xem nhật ký toàn trường; không tạo đơn trong hệ thống. Chủ yếu máy tính.
- **Điều phối viên (quản trị)**: cấu hình pack, xem nhật ký; chỉ xem trên thẻ.

Người dùng không phải dân kỹ thuật, đang giữa giờ làm việc, cần biết ngay việc nào của mình đang chờ.

## Product Purpose

Trợ lý điều phối vắng mặt và dạy thay: giáo viên nói "em xin nghỉ thứ Hai tuần sau", hệ thống dựng đơn, người có thẩm quyền duyệt, rồi tổ trưởng/BGH bố trí người dạy thay theo từng tiết, theo dõi đến khi hoàn tất và có nhật ký. Thành công là mọi việc của một người hiện đúng chỗ, đúng nút, và không ai phải hỏi "bước tiếp theo là gì".

## Positioning

Agent chỉ **đề xuất và giải thích**; mọi thao tác ghi đi qua nút trên thẻ do server sinh (kèm `disabled_reason` của engine), có khóa lạc quan theo `version`, có nhật ký. Không tự duyệt, không tự tính toán bằng LLM, không trả lời chính sách thiếu trích dẫn.

## Operating Context

- Mode giao diện: **Operate** (người dùng hoàn thành một tác vụ; sự rõ ràng, nhất quán và độ tin cậy hơn biểu cảm).
- Khung chính là **Trợ lý**: sidebar các luồng (cần làm, chờ người khác, đã xong), vùng chat và thẻ ở giữa. Trang phụ: Nhật ký thay đổi (hiệu trưởng, BGH, quản trị), Ủy quyền duyệt (hiệu trưởng, BGH), Chọn vai trò.
- Một người có thể có nhiều vai trò, chọn cho phiên.
- Dữ liệu là mô phỏng/ẩn danh; giao diện nói thẳng giới hạn (không gửi email/Zalo, không theo dõi tiết đã dạy thật, kết quả chỉ là đề xuất).

## Capabilities and Constraints

- Frontend: React 19, Vite, TypeScript, Tailwind 4, React Router; SPA sau đăng nhập. Access token chỉ giữ trong bộ nhớ; tải lại trang được khôi phục bằng cookie httpOnly (đóng trình duyệt hoặc Đăng xuất là hết phiên).
- Không đổi API hay logic backend. Hợp đồng thẻ ở `docs/card-schema.md` (code thắng): frontend **không tự suy quyền**, chỉ vẽ `actions` server trả về; nút khóa hiện `disabled_reason`; sau khi bấm khóa nút và hiện "Đang lưu"; `409 version_conflict` thì tải lại luồng.
- Mọi chuỗi hiển thị là tiếng Việt, ngày `dd/mm/yyyy`; **không bao giờ in mã trạng thái, `tone`, tên công cụ**; luôn in `label`.
- Người xin nghỉ không thấy lý do xin miễn của người thay.
- Tám loại thẻ: `own_request`, `pending_approval`, `period_plan`, `replan`, `assigned_to_me`, `makeup_pending`, `delegation_draft`, `leave_draft`.
- Chưa chốt (không bịa): thứ Bảy có học không, giờ chuông, ngưỡng nghỉ ốm cần giấy khám; hiệu trưởng cấp trường hay theo cơ sở.

## Brand Commitments

Tên sản phẩm trong giao diện: "Trợ lý điều phối vắng mặt & dạy thay"; trường thử nghiệm ẩn danh. Giọng văn **trung tính, lịch sự, xưng "bạn"**, ngắn, không thuật ngữ kỹ thuật ("Bạn đã duyệt đơn lúc 08:35", "Bạn được bố trí dạy thay 2 tiết"). Chưa có logo hay bộ nhận diện của trường.

## Evidence on Hand

- `docs/prd.md`, `docs/ui-flow.md`, `docs/card-schema.md`, `docs/ontology.md`.
- Mockup tham chiếu (Design Canvas) ở thư mục scratchpad `mock-live/project/*.dc.html`: Auth, Auth-mobile, S1-tao-don, S1-mobile, Tro-ly, Tro-ly-mobile, Nguoi-thay-mobile, Nhat-ky.
- Tài khoản mẫu `teacher@`, `teacher2@`, `dept_head@`, `bgh@`, `principal@`, `admin@demo.vn` (mật khẩu dev công khai) và chế độ `npm run dev:mock`.
- Không có khảo sát người dùng thật, không có số liệu sử dụng, không có lời chứng; đừng bịa.

## Product Principles

1. **Việc của tôi trước tiên.** Mỗi vai trò mở ra là thấy ngay việc cần làm, không phải tìm.
2. **Server quyết định, giao diện giải thích.** Nút khóa phải nói vì sao khóa, bằng tiếng người.
3. **Hành động rủi ro luôn có người xác nhận** và nói rõ hậu quả trước khi bấm; không hoàn tác thì phải nói thẳng.
4. **Điện thoại cho người dạy thay.** Báo xong hoặc xin miễn phải làm được một tay, trong vài chạm.
5. **Thành thật về giới hạn.** Lỗi, trạng thái rỗng và dữ liệu mẫu đều nói rõ chuyện gì xảy ra và làm gì tiếp; "đề xuất" không bao giờ trông như "đã quyết".

## Accessibility & Inclusion

WCAG 2.2 AA: tương phản chữ ≥ 4.5:1, focus nhìn thấy, điều khiển bằng bàn phím, vùng chạm ≥ 44px trên điện thoại, dialog/sheet quản lý focus và aria đúng, trạng thái không chỉ truyền bằng màu, tôn trọng `prefers-reduced-motion`. Tiếng Việt có dấu: không cắt chữ theo ký tự, kiểm tra dấu bị cắt ở dòng thấp. Người dùng có thể lớn tuổi, đọc trên màn hình nhỏ ngoài trời: cỡ chữ nội dung không dưới 14px.
