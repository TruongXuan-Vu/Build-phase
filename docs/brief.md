# Trợ lý điều phối vắng mặt & dạy thay cho trường THCS — Brief

**Mã đề:** BO-07 (mở rộng)   **Đội:** P-069 (G18 / T069)   **Ngày:** 15/11/2026 (cập nhật 19/11/2026 theo quy tắc đã xác nhận với trường và bản đã triển khai)

## Bài toán
Khi một giáo viên xin nghỉ, người điều phối (tổ trưởng, ban giám hiệu) phải tự tra thời khóa biểu, hỏi từng người xem ai rảnh và đúng chuyên môn, rồi mới biết tuần đó có tiết kiểm tra hay không. Hiệu trưởng và ban giám hiệu thường chỉ duyệt đơn mà không thấy hệ quả (thiếu tiết, trùng lịch). Việc này hiện làm bằng giấy, Zalo và trí nhớ của người điều phối; càng gấp (nghỉ đột xuất cùng ngày) càng dễ sai.

## Người dùng mục tiêu
- **Giáo viên, tổ trưởng, thành viên BGH (người xin nghỉ / người dạy thay):** tạo đơn nhanh bằng chat; khi được bố trí dạy thay thì báo hoàn thành hoặc gửi lý do chính đáng để xin miễn (không từ chối tùy ý). Đo bằng: đơn đúng cấu trúc ≥ 90% không phải sửa tay.
- **Tổ trưởng cùng tổ (người điều phối; hiệu trưởng và BGH được ủy quyền chỉ dự phòng khi tổ không có tổ trưởng hoặc tổ trưởng là người nghỉ):** nhận phương án dạy thay đã kiểm tra trùng lịch, cùng chuyên môn, cùng cơ sở và công bằng số tiết, bố trí người thay, xử lý xin miễn, xếp dạy bù. Đo bằng: 0% đề xuất vi phạm ràng buộc cứng; thời gian ra quyết định giảm ≥ 50%.
- **Hiệu trưởng / BGH được ủy quyền (người duyệt):** duyệt một bước theo cơ sở trên một màn hình có đủ bằng chứng và cảnh báo gián đoạn; hiệu trưởng ủy quyền cho BGH theo cơ sở và khoảng ngày. Đo bằng: recall cảnh báo ≥ 80%.

Quy trình **đã xác nhận với trường** (phỏng vấn 18/11/2026): BGH duyệt đơn, một bước theo cơ sở; tổ trưởng sắp xếp người dạy thay và không có quyền duyệt; không giới hạn số tiết dạy thay mỗi ngày/tuần; ưu tiên người đã dạy thay ít hơn; hiệu trưởng xin nghỉ ngoài hệ thống. Còn chờ trường trả lời: dạy thứ 7, giờ từng tiết, ngưỡng cần giấy khám.

## Giải pháp
Một agent quản lý ca vắng mặt từ lúc nhận đơn tới lúc chốt người dạy thay, người luôn là bên quyết định cuối.
- Hiểu đơn viết tự nhiên ("nghỉ thứ Hai tuần sau") và chuyển thành đơn chuẩn.
- Trả lời chính sách nghỉ kèm trích dẫn nguyên văn; không có thì nói "không tìm thấy".
- Mã nguồn (không phải LLM) tính số dư phép, trùng lịch, số tiết thiếu.
- Đề xuất 2–3 giáo viên dạy thay bằng xếp hạng tất định do code tính (cùng môn, trống tiết, cùng cơ sở, ai dạy thay ít hơn lên trước), kèm lý do và cảnh báo tiết kiểm tra; không ai cùng môn trống tiết thì đề xuất dạy bù.
- Hỗ trợ thời khóa biểu (S-08, ưu tiên P1): giai đoạn 1 đề xuất điều chỉnh khi có phát sinh ngoài ý muốn; giai đoạn 2 đề xuất lập thời khóa biểu cả kỳ theo ràng buộc, chỉ làm khi giai đoạn 1 xong sớm.
- Duyệt một bước theo cơ sở (hiệu trưởng hoặc BGH được ủy quyền), mọi bước ghi audit log; việc cần người dùng xử lý hiện thành luồng trong khung Trợ lý, bấm nút trên thẻ để ghi.

## Vì sao cần AI
- **Bắt buộc LLM:** bóc tách đơn tự nhiên tiếng Việt, đọc và diễn giải văn bản chính sách có trích dẫn, giải thích phương án cho người duyệt.
- **Chỉ là phần mềm thường:** tính số dư, kiểm tra trùng lịch, đếm tiết, state machine duyệt, audit log. Cố ý không giao cho LLM.
- Bỏ LLM thì Trợ lý chạy luật offline (hiểu các câu xin nghỉ thường gặp, tra quy chế bằng từ khóa và embedding); mất phần hiểu câu tự do và diễn giải. Duyệt, bố trí, báo xong, dạy bù vẫn chạy đủ qua nút trên thẻ.

## Không làm (Non-goals)
- Không làm pack UBND xã hay bất kỳ pack thứ ba nào.
- Không chấm công, quyết toán công tác phí, HRMS, tích hợp hệ thống thật (dùng dữ liệu mẫu).
- Không gửi email/Zalo; việc cần làm chỉ hiện trong ứng dụng.
- Không theo dõi tiến độ bài giảng so với phân phối chương trình hay việc tiết dạy thay đã diễn ra thật (hệ thống không có dữ liệu này).
- Không tự phê duyệt: mọi ca đều qua người duyệt.

## Đo thành công bằng gì
- ≥ 90% ca tới bước duyệt không cần sửa tay; 100% phép tính do code đúng; 0 trích dẫn bịa lọt qua verifier.
- Hit@3 đề xuất dạy thay ≥ 70% (mục tiêu thăm dò, nhãn do nhóm gán nếu chưa có người dùng thật); 0% vi phạm ràng buộc cứng.
- Thời gian tới quyết định giảm ≥ 50% so với làm tay; chi phí LLM tham khảo < 0,02 USD/ca.

> Môi trường thử nghiệm: một trường Tiểu học và THCS (ẩn danh; đã phỏng vấn nhân sự trường ngày 18/11/2026). Dữ liệu demo là dữ liệu mẫu có nhãn; eval có thêm một bộ chạy trên thời khóa biểu thật đã ẩn danh (chỉ lưu ở máy, không đưa vào repo).
