# Trợ lý điều phối vắng mặt & dạy thay cho trường THCS — Brief

**Mã đề:** BO-07 (mở rộng)   **Đội:** P-069 (G18 / T069)   **Ngày:** 15/11/2026

## Bài toán
Khi một giáo viên xin nghỉ, giáo vụ phải tự tra thời khóa biểu, hỏi từng người xem ai rảnh và đúng chuyên môn, rồi mới biết tuần đó có tiết kiểm tra hay không. Tổ trưởng và hiệu trưởng thường chỉ duyệt đơn mà không thấy hệ quả (thiếu tiết, trùng lịch). Việc này hiện làm bằng giấy, Zalo và trí nhớ của giáo vụ; càng gấp (nghỉ đột xuất cùng ngày) càng dễ sai.

## Người dùng mục tiêu
- **Giáo viên (người xin nghỉ / người dạy thay):** tạo đơn nhanh bằng chat, chấp nhận hoặc từ chối đề nghị dạy thay. Đo bằng: đơn đúng cấu trúc ≥ 90% không phải sửa tay.
- **Giáo vụ:** nhận phương án dạy thay đã kiểm tra trùng lịch và quá tải. Đo bằng: 0% đề xuất vi phạm ràng buộc cứng; thời gian ra quyết định giảm ≥ 50%.
- **Tổ trưởng / Hiệu trưởng (người duyệt):** duyệt trên một màn hình có đủ bằng chứng và cảnh báo gián đoạn. Đo bằng: recall cảnh báo ≥ 80%.

## Giải pháp
Một agent quản lý ca vắng mặt từ lúc nhận đơn tới lúc chốt người dạy thay, người luôn là bên quyết định cuối.
- Hiểu đơn viết tự nhiên ("nghỉ thứ Hai tuần sau") và chuyển thành đơn chuẩn.
- Trả lời chính sách nghỉ kèm trích dẫn nguyên văn; không có thì nói "không tìm thấy".
- Mã nguồn (không phải LLM) tính số dư phép, trùng lịch, số tiết thiếu.
- Đề xuất 2–3 giáo viên dạy thay, kèm lý do xếp hạng và cảnh báo tiết kiểm tra.
- Đề xuất điều chỉnh thời khóa biểu khi có phát sinh ngoài ý muốn (S-08, ưu tiên P1). Lập thời khóa biểu cả kỳ không nằm trong cam kết 6 tuần.
- Duyệt nhiều cấp, mọi bước ghi audit log; thông báo trong ứng dụng.

## Vì sao cần AI
- **Bắt buộc LLM:** bóc tách đơn tự nhiên tiếng Việt, đọc và diễn giải văn bản chính sách có trích dẫn, giải thích phương án cho người duyệt.
- **Chỉ là phần mềm thường:** tính số dư, kiểm tra trùng lịch, đếm tiết, state machine duyệt, audit log. Cố ý không giao cho LLM.
- Bỏ LLM thì mất khả năng nhập đơn bằng ngôn ngữ tự nhiên và hỏi đáp chính sách; phần còn lại vẫn chạy được.

## Không làm (Non-goals)
- Không làm pack UBND xã hay bất kỳ pack thứ ba nào.
- Không chấm công, quyết toán công tác phí, HRMS, tích hợp hệ thống thật (dùng dữ liệu mẫu).
- Không gửi email/Zalo; thông báo chỉ trong ứng dụng.
- Không lập thời khóa biểu cả kỳ từ đầu (chỉ điều chỉnh khi có phát sinh).
- Không theo dõi tiến độ bài giảng so với phân phối chương trình hay việc tiết dạy thay đã diễn ra thật (hệ thống không có dữ liệu này).
- Không tự phê duyệt: mọi ca đều qua người duyệt.

## Đo thành công bằng gì
- ≥ 90% ca tới bước duyệt không cần sửa tay; 100% phép tính do code đúng; 0 trích dẫn bịa lọt qua verifier.
- Hit@3 đề xuất dạy thay ≥ 70% (mục tiêu thăm dò, nhãn do nhóm gán nếu chưa có người dùng thật); 0% vi phạm ràng buộc cứng.
- Thời gian tới quyết định giảm ≥ 50% so với làm tay; chi phí LLM tham khảo < 0,02 USD/ca.

> Môi trường thử nghiệm: Trường Tiểu học và THCS Mậu Lâm (**dự kiến, chưa xác nhận**). Dữ liệu demo là dữ liệu mẫu có nhãn, không phải dữ liệu thật của trường.
