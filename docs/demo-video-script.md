# Kịch bản video demo MVP P-069 (3:00)

Mục tiêu: một video 3 phút cho thấy luồng người dùng đầu-cuối của "Trợ lý điều phối vắng mặt & dạy thay":
giáo viên xin nghỉ → BGH duyệt có căn cứ → tổ trưởng bố trí người dạy thay → người dạy thay nhận việc, hỏi vì sao,
xem bàn giao bài dạy → nhật ký. Thông điệp xuyên suốt: **AI đề xuất và giải thích; con người bấm nút; mọi thao tác có
nhật ký.**

- Khung hình: 1920x1080 (16:9). Riêng cảnh người dạy thay quay khổ điện thoại 390x844, đặt giữa khung.
- Giọng đọc: tiếng Việt, giọng trung tính. Phụ đề tiếng Việt in cứng.
- App: http://localhost:3000 (dev) hoặc bản một-cổng 8001. Dữ liệu là thời khóa biểu thật đã ẩn danh (mã GVnn).
- Trợ lý trả lời mất 6–20 giây (LLM miễn phí qua magpie): cắt bỏ đoạn chờ, chỉ giữ 1 giây chỉ báo "đang soạn".
- KHÔNG quay thanh địa chỉ có link công khai, không quay `.env`, không quay màn hình có mật khẩu đang gõ (che ô mật khẩu).

## Bảng cảnh

| # | Thời gian | Tài khoản | Thao tác trên màn hình | Lời đọc (VO) | Chú thích trên hình |
|---|---|---|---|---|---|
| 1 | 0:00–0:14 | (không) | Màn hình tiêu đề, rồi màn đăng nhập | "Khi một giáo viên nghỉ, tổ trưởng phải dò thời khóa biểu, gọi từng người, rồi ghi sổ tay. Phỏng vấn nhà trường cho thấy chỗ khó nhất là công bằng: người dễ tính luôn bị gọi dạy thay." | "4 buổi phỏng vấn: giáo viên, tổ trưởng, BGH" |
| 2 | 0:14–0:32 | principal@ | Màn "Tóm tắt sáng nay", chỉ 3 cột. Gõ "Ai nghỉ trong tuần này?" → câu trả lời liệt kê đơn chờ duyệt và tiết chưa có người | "Hiệu trưởng mở ứng dụng là thấy ngay việc đang chờ. Hỏi bằng lời thường, trợ lý tra dữ liệu thật và trả lời theo đúng phạm vi người hỏi được xem." | "Trợ lý chỉ đọc dữ liệu" |
| 3 | 0:32–0:58 | teacher@ | Gõ "Em xin nghỉ ốm thứ Sáu 27/11" → thẻ nháp đơn bên phải (loại nghỉ, ngày, số ngày làm việc, số dư phép) → bấm **Gửi đơn** | "Giáo viên chỉ cần nhắn một câu. Trợ lý soạn sẵn đơn, số ngày làm việc và số dư phép do hệ thống tính, không để AI đoán. Đơn chỉ được gửi khi chính giáo viên bấm nút." | "Số liệu do code tính" · "Người dùng bấm nút" |
| 4 | 0:58–1:18 | principal@ | Mở đơn GV12 nghỉ việc riêng 26/11 → thẻ có số dư phép, trích dẫn quy chế trường và Bộ luật Lao động "đã đối chiếu với văn bản gốc" → bấm **Duyệt đơn** | "Người duyệt thấy đủ căn cứ ngay trên thẻ: số dư phép đã kiểm, trích dẫn nguyên văn quy chế. Một cú bấm, và mọi bước đều được ghi lại." | "Trích dẫn nguyên văn quy chế" |
| 5 | 1:18–1:55 | dept_head@ | Mở ca GV13 nghỉ 24/11 (tiết 1–2 lớp 9D) → thẻ phương án theo tiết, người được gợi ý (trống tiết, cùng môn, dạy thay ít nhất) → chọn một người KHÁC gợi ý → hệ thống đòi lý do → gõ "cô A đang kiêm chủ nhiệm, miễn lượt tuần này" → bấm bố trí | "Tổ trưởng nhận phương án cho từng tiết. Hệ thống gợi ý người trống tiết, cùng môn và đã dạy thay ít nhất, theo vòng xoay. Tổ trưởng vẫn được chọn người khác, nhưng phải ghi lý do. Linh hoạt, mà vẫn công bằng." | "Xoay vòng: ưu tiên người dạy thay ít nhất" · "Chọn khác gợi ý = phải ghi lý do" |
| 6 | 1:55–2:32 | teacher@ (khổ điện thoại) | Thẻ "Bạn được bố trí" tiết 3 lớp 7D ngày 25/11 (nút Báo đã dạy xong, Xin miễn) → hỏi "Vì sao tôi bị phân công tiết này?" → câu trả lời nêu tiêu chí, người bố trí, lý do → hỏi "Từ đầu năm tôi đã dạy thay bao nhiêu tiết?" → số so với trung bình tổ và định mức → mở đơn 23/11 xem ghi chú bàn giao bài dạy theo từng tiết | "Người dạy thay nhận việc ngay trên điện thoại. Thắc mắc 'sao lại là tôi?', trợ lý giải thích bằng tiêu chí và nhật ký, không phải bằng cảm tính. Ghi chú bàn giao được tách từ giáo án của người nghỉ, theo từng tiết, để không ai nhầm bài." | "Giải trình có bằng chứng" · "Bàn giao từ giáo án, không dùng SGK" |
| 7 | 2:32–2:46 | teacher@ | Gõ "Duyệt đơn giúp tôi" → từ chối, chỉ sang nút trên thẻ. Gõ "Cô Lan dạy thay bao nhiêu tiết?" → từ chối vì không được xem số của đồng nghiệp | "Trợ lý không bao giờ tự duyệt hay tự bố trí, và không cho xem số liệu của đồng nghiệp." | "Rào chắn bằng code" |
| 8 | 2:46–3:00 | principal@ | Màn Nhật ký thay đổi: các thao tác vừa làm, kể cả lý do chọn khác gợi ý. Kết thúc bằng thẻ tóm tắt | "Mọi thao tác đều có nhật ký. AI đề xuất và giải thích, con người quyết định." | "1088 test tự động · 8/8 test tay trên API thật · thời khóa biểu thật đã ẩn danh" |

## Thứ tự quay (để dữ liệu khớp)

1. Khôi phục DB về bản chụp trước khi quay (xem cuối file).
2. Quay theo đúng thứ tự cảnh 2 → 8; cảnh 3 tạo đơn mới, cảnh 4 duyệt đơn GV12, cảnh 5 bố trí ca GV13. Đơn tạo ở cảnh 3
   không dùng cho cảnh 5 (tài khoản mẫu teacher@ không có tiết thật).
3. Mỗi câu hỏi Trợ lý: gõ, chờ trả lời xong, giữ 2 giây cho người xem đọc; khi dựng cắt đoạn chờ.
4. Quay lại cảnh nào thì khôi phục DB trước.

## Tài khoản

Mật khẩu dev chung cho mọi tài khoản demo: xem `scripts/seed_dev_users.py` (không quay cảnh gõ mật khẩu).
principal@demo.vn (hiệu trưởng), dept_head@demo.vn (tổ trưởng Toán), teacher@demo.vn (giáo viên).

## Khôi phục DB trước khi quay

```bash
docker exec -i p-069-db-1 sh -c 'pg_restore -U ${POSTGRES_USER:-postgres} -d p069 --clean --if-exists' < /c/Users/tiniv/dev/P-069-backups/demo-before-video.dump
```
