# Giao diện v2: Trợ lý dạy thay theo hướng AI-first

Tài liệu cho bản thử bấm được ở `prototype/ui-v2/` (chạy: xem `prototype/ui-v2/README.md`). Bản thử không gọi LLM, không có backend; trợ lý chạy theo kịch bản trên dữ liệu đã ẩn danh. Tài liệu này **không thay** `DESIGN.md` hay `PRODUCT.md`; các đề xuất sửa hai file đó nằm ở mục 9.

## 1. Ý tưởng chính

Trợ lý **làm trước, người duyệt sau**. Mỗi việc chia theo mức rủi ro:

| Mức | Ví dụ | Trợ lý làm gì |
|---|---|---|
| Hoàn tác được, chỉ đọc | tìm người trống tiết, soạn đơn, nhắc người được bố trí, tự ghi "đã dạy" khi không ai báo vắng | tự làm, báo lại trong chat |
| Ràng buộc, nhiều người bị ảnh hưởng | chốt gói dạy thay, áp dụng phân công mới | dựng sẵn cả gói, **một cú bấm** của người có thẩm quyền cho cả gói |
| Ngoại lệ | người dạy thay khác chuyên môn, chạm định mức 19 tiết | tách riêng cho tổ trưởng, không chặn việc duyệt phần còn lại |

Đề xuất của trợ lý luôn hiện **ngay trên thời khóa biểu** dưới dạng ô "ma" (viền nét đứt, hoa văn sọc, biểu tượng ✦, chữ "Đề xuất"), không bao giờ trông giống ô đã chốt.

## 2. Bố cục

### Web (từ 768px)

```
┌───────────────────────────────────────────────────────────────────────┐
│ ●● Trợ lý dạy thay                                        🔔 BQ  DEV │  thanh trên cùng, tối đặc, dính đỉnh
├──────────────┬─┬──────────────────────────────────────────────────────┤
│ Trợ lý       │┃│  Đơn nghỉ                     (tiêu đề trang 44px)   │
│ điều phối    │┃│  ┌ thẻ trắng: đơn, căn cứ quy chế ────────────────┐  │
│ (kính 45%)   │┃│  └────────────────────────────────────────────────┘  │
│              │┃│  (trên thẻ đơn: thanh chọn trang [Tổng quan|TKB|Đơn|Yêu cầu]) │
│  bong bóng   │┃│  ┌ thẻ trắng: thời khóa biểu, ô ma = đề xuất ─────┐  │
│  trắng       │┃│  │                                                │  │
│              │┃│  └────────────────────────────────────────────────┘  │
│ [ô nhập]     │┃│  ┌ thanh duyệt dính đáy ─ [Trả lại]  [■ Duyệt cả gói]┐ │
└──────────────┴─┴──────────────────────────────────────────────────────┘
                ↑ thanh chia kéo được (280–620px)
```

- **Tràn màn hình**: không có khung nổi, không lề ngoài, không bo góc ngoài. Nền pastel cố định phía sau mọi thứ.
- **Thanh trên cùng** (trước đây là sidebar): chỉ còn logo, tên trường, chuông, người dùng, nút DEV; **không điều hướng trang**. Dưới 1280px chỉ còn avatar (tên vẫn đọc được qua `title` và chữ ẩn cho trình đọc màn hình).
- **Thanh chọn trang** nằm ngay dưới tiêu đề trang, trên mọi trang: thẻ trắng chứa các trang của vai trò (giáo viên: Tổng quan, Thời khóa biểu, Đơn của tôi, Đơn cần duyệt, Lịch sử; trang "Yêu cầu" cũ đổi thành **Lịch sử**: chỉ xem lại diễn tiến và nút mở đúng trang để xử lý; Yêu cầu; tổ trưởng và BGH thêm Báo cáo; quản trị: Nhập dữ liệu, Thời khóa biểu, Báo cáo). Trang đang chọn: nền xám nhạt, chữ đậm, gạch dưới tối, `aria-current="page"`; quá hẹp thì cuộn ngang. Thanh này thay chỗ thẻ "Tóm tắt buổi sáng" trên web; nội dung tóm tắt vẫn có trong lời chào của trợ lý ở khung chat, và vẫn hiện trên điện thoại.
- **Khung chat đổi độ rộng được**: kéo thanh chia, hoặc focus vào nó rồi dùng ← → (Shift: bước 64px), Home/End; bấm đúp để về 340px. Độ rộng lưu trong `localStorage`. Thanh chia có `role="separator"` với `aria-valuenow`. Dưới 1100px chat nằm trên nội dung, không có thanh chia.
- Dưới 900px: thẻ thống kê tự xuống dòng, bảng rộng cuộn trong khung của nó.

### Điện thoại (390px): một thiết kế riêng

- Một cột thẻ trắng đặc; thanh tab tối đặc ở đáy; vùng chạm ≥ 44px (đo tự động: 0 điều khiển nhỏ hơn).
- Chat là **sheet từ dưới lên** (tab "Trợ lý"), không phải nút nổi, vì nút nổi từng che thanh hành động.
- **Được nhờ dạy thay là việc của mọi giáo viên, không phải vai riêng** (vai "Người dạy thay" đã bỏ). Tổ trưởng nhờ → thẻ "Được nhờ dạy thay" ở trang **Đơn cần duyệt** của giáo viên (Tổng quan, chuông thông báo và lời chào của trợ lý chỉ dẫn tới đó): **Nhận dạy thay** hoặc **Không nhận được** (chọn lý do; tổ trưởng thấy lý do, giáo viên nhờ dạy thay thì không). Nhận rồi: tiết vào thời khóa biểu của mình, có ghi chú bàn giao, vẫn báo được "có việc đột xuất". Không làm gì thì tiết tự ghi "đã dạy" khi hết tiết. Tổ trưởng thấy trạng thái trả lời trong Lịch sử.
- Nhập dữ liệu chỉ làm trên máy tính; điện thoại báo rõ điều đó.

## 3. Luồng (ảnh ở `prototype/ui-v2/screenshots/`)

**Giờ hiện tại trên thời khóa biểu.** Ở tuần hiện tại, cột hôm nay có một vạch đỏ (`--color-now #C8102E`, chữ trắng trên nền này 5,88:1) đặt đúng tỉ lệ thời gian đã trôi trong tiết đang học, ô của tiết đó có viền đỏ. Lúc giải lao, vạch nằm ở đáy tiết vừa xong. Trên bảng có dòng "Bây giờ 09:12 · Tiết 3 đang diễn ra, còn 23 phút" (hoặc "Giải lao…", "Nghỉ trưa…", "Đã hết giờ học hôm nay"). Đầu mỗi hàng ghi giờ vào tiết. Trên điện thoại, danh sách theo ngày có nhãn "Đang diễn ra". **Ngày** vẫn đóng băng ở 02/12/2026; chỉ **giờ** chạy theo đồng hồ thật, cập nhật mỗi 20 giây; `?now=HH:MM` cố định giờ (ảnh chụp dùng 09:12). Giờ chuông là **giả định** (sáng 07:00, tiết 45 phút; chiều 13:30) vì file của trường không có giờ chuông.

**Tiết cần người của tổ trưởng** nằm ở trang **Đơn trong tổ** (mục "Tiết cần người"): tiết hôm nay chưa chốt, và tiết dạy thay ngày mai nếu giáo viên được nhờ báo không nhận. Bấm "Chọn người dạy thay" → hộp chọn trong danh sách trợ lý xếp sẵn (lý do, cảnh báo định mức) → "Chốt và báo giáo viên". Lịch sử chỉ còn nút "Mở Đơn trong tổ".

**Ai thấy gì trong luồng xin nghỉ**

| | Người xin nghỉ | Tổ trưởng, Phó hiệu trưởng |
|---|---|---|
| Trước khi gửi | Đơn nháp, 4 tiết bị ảnh hưởng, căn cứ quy chế; gợi ý giờ dạy bù cho từng tiết: những giờ **sau ngày nghỉ**, trong tuần nghỉ hoặc **tuần sau**, mà cả giáo viên và lớp cùng trống (tuần sau giả định dùng lại thời khóa biểu hiện tại) | Không thấy (đơn chưa gửi) |
| Đã gửi, chờ duyệt | "Chờ bố trí"; giờ dạy bù mình đã gợi ý. **Không thấy ai dạy thay**, kể cả trên trang Thời khóa biểu (ô của mình chỉ ghi "Chờ duyệt") | Thời khóa biểu có ô đề xuất (nhãn ghi ngắn người nhận); bấm ô → popup phương án, có dòng "giáo viên gợi ý dạy bù …" và nút "Dùng giờ này" |
| Đã duyệt | Ai nhận tiết nào (để bàn giao bài). Giờ dạy bù mình gợi ý mà không được dùng thì có dòng **"Không dùng giờ bạn gợi ý" kèm lý do**, suy từ phương án đã chốt (đã có người dạy thay / đổi tiết nên lớp không mất tiết / người duyệt chọn giờ khác); trợ lý cũng nhắc trong chat. Người duyệt có thể **gõ kèm chú thích** (không bắt buộc); mặc định giáo viên chỉ thấy lý do hệ thống tự viết | Gói đã chốt. Trước khi duyệt, popup tiết và thanh duyệt báo trước: "giáo viên sẽ được báo lý do" |


| # | Luồng | Ảnh |
|---|---|---|
| 1 | Tổng quan **chỉ để xem và điều hướng**: giáo viên thấy lịch cả tuần của mình và một dòng "1 yêu cầu dạy thay chờ bạn trả lời → Mở Đơn cần duyệt" (không nhận/từ chối ở đây; trạng thái đơn không lặp lại vì đã có "Đơn của tôi"); tổ trưởng/phó hiệu trưởng xem theo lớp / theo giáo viên | `web-01-*`, `mobile-01-*` |
| 2 | Giáo viên xin nghỉ bằng một câu → trợ lý soạn đơn → giáo viên mở chi tiết, gợi ý giờ dạy bù (không bắt buộc) rồi gửi → trợ lý dựng 2–3 phương án mỗi tiết cho người duyệt → phó hiệu trưởng bấm ô trên thời khóa biểu để xem/sửa phương án trong popup → duyệt cả gói bằng một cú bấm → tổ trưởng xử lý ngoại lệ → giáo viên được báo ai nhận tiết nào | `web-02-*`, `mobile-02-*` |
| 3 | Giáo viên được nhờ dạy thay: Tổng quan báo → trang Đơn cần duyệt → nhận (tiết vào lịch, ghi chú bàn giao) hoặc không nhận (chọn lý do) → tổ trưởng thấy kết quả trong Lịch sử | `web-03-*`, `mobile-03-*` |
| 4 | Quản trị nhập file (web): kéo thả, tiến độ, hỏi tên tắt, khác biệt Lần 3 và Lần 4, ca đã chốt bị ảnh hưởng, "Áp dụng" (hộp thoại "không hoàn tác được") | `web-04-*` |
| 5 | Hộp yêu cầu, báo cáo tháng vượt định mức, xuất CSV | `web-05-*` |
| 6 | Trạng thái: đang tải, trống, trợ lý lỗi, người khác đã xử lý | `web-06-*`, `mobile-06-*` |
| 7 | Dự phòng: giảm trong suốt, giảm chuyển động | `web-07-*`, `mobile-07-*` |

## 4. Token (`prototype/ui-v2/src/tokens.css`)

Mọi màu nằm trong một file; component chỉ đọc token. Bốn lớp:

| Lớp | Phần tử | Giá trị |
|---|---|---|
| 1. Nền | toàn trang, `position: fixed` phía sau mọi thứ | `#F4F6F8` + 4 radial pastel: trên trái `#BFE3D6`, trên phải `#C7DCF5`, dưới phải `#F3D3DC`, dưới trái `#EFE3CF` |
| 2. Điều hướng | thanh trên cùng | `#1F2421` đặc, chữ trắng; mục chưa chọn trắng 80%, rê chuột nền trắng 8%; mục đang chọn nền trắng 14% + viền trắng 30%, bo 12px |
| 3. Kính sáng | khung Trợ lý điều phối | `rgba(255,255,255,.45)` + `blur(24px) saturate(140%)` (kèm `-webkit-`), viền trắng 70%, bo 20px, cách mép 16px |
| 4. Nội dung | thẻ, bảng, danh sách, bong bóng chat, ô nhập | `#FFFFFF`, bo 18px, bóng `0 8px 24px rgba(30,40,50,.08)`, viền trắng 90% |

| Token | Giá trị | Ghi chú |
|---|---|---|
| chữ chính / phụ / mờ | `#1A1F1C` / `#3A413D` / `#6B726E` | chữ mờ **chỉ** đặt trên trắng (4,93:1); trên `#F0F0F0` hoặc kính dùng chữ phụ |
| nút chính | `#1C211E`, chữ trắng | đúng **một** nút đen mỗi màn hình |
| nút kính | `rgba(70,76,82,.8)`, chữ trắng, viền trắng 35% | spec ban đầu là 0.6 nhưng chỉ đạt 3,06:1 trên thẻ trắng |
| huy hiệu | thông tin `#EEF0FF/#3E45C2`, cảnh báo `#FDE3CF/#8A3F0D`, trung tính `#F0F0F0/#555555`, đã chốt `#DFF3E6/#1F6B3A`, lỗi `#FDE4E4/#9B1C1C`, đề xuất `#EFEAFF/#4B2FA8` | màu mạnh chỉ ở huy hiệu, thanh tiến độ, logo |
| tiến độ | `#A3B54A` trên `#DDE2E6` | luôn kèm số % bằng chữ |
| ô thời khóa biểu | nền trắng, viền `#E6E9E7`; ô không phải tiết học `#F0F0F0`; cột hôm nay: đầu cột đen đặc | môn học là chấm màu 10px cạnh tên môn, không tô kín ô |
| ô trống | không viền, chữ "Trống" `#6B726E` | xem mục 8 |

**Chữ**: Inter 400/500/600 (có bộ chữ tiếng Việt). Tiêu đề trang 44px/600, giãn chữ −0,02em; số lớn 28px/600; nội dung 13–15px.

**Chuyển động**: thẻ hiện lên 280ms; cover flow 450ms `cubic-bezier(.16,1,.3,1)`. `?instant=1` và `prefers-reduced-motion` tắt hết; cover flow thành thẻ phẳng.

## 5. Đọc được chữ trên kính

1. **Dữ liệu không nằm trên kính.** Thẻ, bảng, bong bóng chat, ô nhập đều trắng đặc. Kính chỉ là khung.
2. **Chỉ một phần tử blur** trên web: khung Trợ lý điều phối (đo được: 1 phần tử có `backdrop-filter`; 0 bên trong lưới). Thanh trên cùng, thanh duyệt, hộp thoại đều đặc, nên không có blur lồng blur và không blur trên phần tử lặp lại hay đang chuyển động.
3. **Tính tương phản theo lớp chồng thật**, ở từng điểm màu đậm nhất của nền, không đo trên nền trắng giả định (`npm run a11y`). Cặp nào không đạt thì không dùng: chữ mờ trên kính 45% (4,12:1) và trên `#F0F0F0` (4,33:1) được thay bằng chữ phụ.
4. **Mở hộp thoại thì tắt blur** của khung chat bên dưới.
5. **Giảm trong suốt** (`prefers-reduced-transparency`): khung chat thành màu đặc `#F6F8F9`, nền thành màu trơn; 0 phần tử còn blur.

## 6. Cover flow 3D và danh sách phẳng

Dùng ở **hai chỗ**, cùng một component: (1) trang "Đơn của tôi" của giáo viên: mỗi thẻ là một đơn (đơn hiện tại ở cuối, hai đơn cũ là dữ liệu mẫu có nhãn), bấm thẻ giữa để mở popup chi tiết; đây là phần DUY NHẤT của trang và giãn hết chiều cao còn lại; (2) popup phương án của một tiết trên trang duyệt. Lăn chuột (dọc hoặc ngang) trên băng chuyền để chuyển thẻ; ở thẻ đầu/cuối thì trang cuộn tiếp như bình thường. Trên điện thoại cả hai là danh sách phẳng. Đổi qua nút DEV hoặc `?plans=cover|flat`.

| | Cover flow 3D | Phẳng |
|---|---|---|
| So sánh 2–3 phương án | thấy một thẻ rõ, hai thẻ bên nghiêng mờ; phải lật | thấy cả ba cùng lúc |
| Bàn phím, trình đọc màn hình | chấm chọn thẻ có `role="tablist"`; phải lật từng thẻ, thẻ nghiêng khó đọc | đơn giản nhất |
| Giảm chuyển động | tự thành phẳng | không đổi |
| Cảm giác "trợ lý đã chọn sẵn" | rõ: thẻ giữa là đề xuất | rõ nhờ huy hiệu "Đề xuất" và "Đang chọn" |

**Khuyến nghị:** cover flow hợp với danh sách đơn của giáo viên (lướt qua lịch sử, một đơn nổi bật). Với phương án của một tiết, nên dùng phẳng làm mặc định, vì người duyệt cần so sánh cả ba phương án cùng lúc.

## 7. Kết quả kiểm tra truy cập

Chi tiết: `prototype/ui-v2/screenshots/a11y-report.md` (sinh tự động).

- Tương phản: mọi cặp chữ đang dùng ≥ 4,5:1 (tiêu đề trên nền 11,9:1; mục chưa chọn trên thanh tối 10,5:1; nút kính 5,0:1; huy hiệu 5,6–7,9:1).
- Bàn phím: lưới thời khóa biểu là một điểm dừng Tab, di chuyển bằng mũi tên, Enter chọn ô; 57/57 điểm dừng có vòng focus hai lớp; duyệt cả gói được bằng Enter.
- Hộp thoại: giữ focus bên trong, Esc đóng được.
- Popup phương án: Enter trên ô của đơn nghỉ mở popup; Esc đóng và trả tiêu điểm về đúng ô.
- Trạng thái ô không chỉ bằng màu: viền khác kiểu + hoa văn + biểu tượng + chữ.
- Điện thoại: 0 điều khiển cao dưới 44px trên các màn mẫu.
- **Chưa kiểm**: trình đọc màn hình thật (NVDA, VoiceOver), phóng to 200%, chế độ tương phản cao của Windows, người dùng thật.

## 8. Chỗ lệch so với yêu cầu, và lý do

- **Màu chữ "Trống" `#9AA09C`** chỉ đạt 2,66:1 trên trắng, trái với quy tắc ≥ 4,5:1 trong cùng yêu cầu. Bản thử dùng `#6B726E` (chữ mờ, 4,93:1).
- **Nút kính 0.6 → 0.8**, như ở mục 4.
- **Bỏ blur ở thanh duyệt dính đáy và hộp thoại** để đúng quy tắc "chỉ thanh trên cùng và panel Trợ lý dùng backdrop-filter". Thanh trên cùng giờ là màu đặc nên không cần blur. Thanh tab điện thoại cũng bỏ blur; chỉ còn sheet trợ lý.
- **Nút DEV** nằm trên thanh trên cùng: nền trắng đặc, chữ tối, ghi tên vai trò.

## 9. Đề xuất cho `DESIGN.md` và `PRODUCT.md` (chưa sửa hai file)

- `PRODUCT.md` → Operating Context: thêm "trợ lý tự làm việc hoàn tác được; việc ràng buộc duyệt một lần cho cả gói; ngoại lệ tách cho tổ trưởng".
- `PRODUCT.md` → Product Principles: thêm "Đề xuất hiện ngay trên thời khóa biểu, không trong một thẻ riêng".
- `DESIGN.md`: thêm mục "lớp kính" (bốn lớp ở mục 4, quy tắc một phần tử blur, chữ mờ chỉ trên trắng) và trạng thái ô ma.
- `PRODUCT.md` → Accessibility: cỡ chữ nội dung tối thiểu 14px mâu thuẫn với "nội dung 13–15px" của bản thử; cần chọn một.

## 10. Câu hỏi còn mở

1. **Cơ sở phụ là giả lập.** Dữ liệu gốc không cho biết giáo viên nào ở cơ sở nào; bản thử tự gán để có ràng buộc "cùng cơ sở".
2. **Khung giờ rảnh**: 7 khung trong file gốc, 2 khớp được theo tên, 2 suy ra từ thời khóa biểu (đánh dấu "suy ra"), 3 chưa gắn được với ai.
3. **Tuần sau** giả định dùng lại thời khóa biểu tuần này.
4. **Khác biệt Lần 3 và Lần 4** chỉ so trên tổng số tiết, vì thời khóa biểu chỉ có cho Lần 5.
5. **Số liệu báo cáo tháng** (dạy thay, đổi tiết, ngày nghỉ) là dữ liệu mẫu, có ghi rõ trên màn hình.
6. **Phong cách**: yêu cầu đầu tiên là kính nhiều màu rực; các yêu cầu sau đổi sang nền pastel, thanh tối đặc, dữ liệu trắng. Bản hiện tại theo yêu cầu sau cùng.
7. Chưa có chế độ tối.
8. Có cần lưu độ rộng khung chat theo từng người (trên server) không, hay chỉ trên máy như hiện nay?
9. Yêu cầu dạy thay hiện tính vào định mức như tiết dạy thêm; cần quy chế của trường để biết có giới hạn số tiết dạy thay mỗi tuần không.
10. ~~Giờ chuông thật của trường~~: đã có (02/12/2026), xem "Giờ chuông thật của trường" bên dưới; bản thử còn giờ giả định.
11. Hai đơn cũ trong cover flow là dữ liệu mẫu (đơn 25/11/2026 trùng với mục đã có trong Hộp yêu cầu).


## Quy tắc sau review UX (02/12/2026)

- **Dạy thay gấp và chưa gấp:** tổ trưởng luôn *phân công*. Tiết hôm nay: người được phân công nhận báo ngay, kèm đếm ngược tới giờ vào tiết. Tiết ngày khác: người được phân công xác nhận, hoặc từ chối kèm lý do.
- **Trả lại:** phó hiệu trưởng trả gói cho **tổ trưởng**, không trả cho người xin nghỉ, và phải ghi lý do. Người xin nghỉ chỉ thấy "đang được bố trí lại".
- **Duyệt một phần:** còn tiết ngoại lệ thì phó hiệu trưởng duyệt các tiết đã ổn, tiết ngoại lệ giữ lại chờ tổ trưởng chốt. Giáo viên chỉ nhận một thông báo cho mỗi tiết.
- **Đơn của giáo viên:**
  - Bản nháp sửa được loại nghỉ, ngày, buổi / từng tiết và lý do.
  - Chưa duyệt thì rút đơn được. Đã duyệt thì "xin hủy nghỉ", cần phó hiệu trưởng đồng ý.
  - Nghỉ ốm có ô nộp giấy khám.
- **Dạy bù:** chỉ đề xuất *sau* ngày nghỉ.
- **Chuông:** chỉ đếm việc còn phải làm hoặc kết quả chưa xem. Bấm vào thì mở đúng trang.
- **Tên trang:** trang của giáo viên là "Việc cần trả lời" (điện thoại: "Trả lời"), khác với "Đơn cần duyệt" của phó hiệu trưởng.
- **Chat:** chip chỉ dẫn đường ("Xem yêu cầu dạy thay"), không nhận thay người dùng.
- **Thời khóa biểu của giáo viên:** Tổng quan là tuần này của mình. Trang Thời khóa biểu xem được tuần sau và lịch từng lớp.
- **Lịch sử:** chứa toàn bộ đơn cũ, có lọc theo tháng. "Đơn của tôi" chỉ giữ 2 đơn gần nhất.
- **Ngày demo:** vạch "Bây giờ" ghi rõ "Bản thử: ngày cố định, giờ theo máy".

## Bổ sung so với bản cũ `frontend/` (02/12/2026)

Đã quyết **không làm**:
- phiên trò chuyện mới;
- ủy quyền duyệt (Hiệu trưởng và Phó hiệu trưởng đều tự duyệt, không giao quyền cho nhau);
- nhiều cơ sở (chỉ một cơ sở);
- nút tải lại / nạp lại thủ công.

Đã thêm:

- **Đăng nhập, đổi vai trò:** người có nhiều vai trò chọn vai khi đăng nhập. Đổi vai và đăng xuất ở menu tài khoản. Vào trang không thuộc vai trò thì thấy trang "không có quyền", có nút về Tổng quan.
- **Trợ lý chỉ có một cuộc trò chuyện liên tục.**
  - Trao đổi cũ được tóm tắt vào *trí nhớ*, mở bằng nút "Nhớ · N". Người dùng xem và xóa từng điều, hoặc quên hết.
  - Câu trả lời hiện dần, có nút **Dừng**.
  - Việc báo cho người khác (như gửi đơn) thì trợ lý **hỏi xác nhận** ngay trong chat.
- **Ghi chú bàn giao:** người nghỉ viết cho từng tiết. Trợ lý tách bản nháp từ giáo án; người nghỉ xem lại rồi lưu. Người dạy thay chỉ thấy sau khi đơn được duyệt.
- **Dạy bù sau khi duyệt:** hiện giờ đã hẹn, đổi giờ, hoặc hẹn giờ nếu chưa có. Hết giờ thì tự ghi là đã dạy bù.
- **Xin miễn:** người đã nhận dạy thay báo "có việc đột xuất" kèm lý do. Tiết quay lại "Tiết cần người" của tổ trưởng.
- **Trạng thái tiết hôm nay:** sắp dạy, đang dạy, đã dạy (tự ghi). Tổ trưởng "báo người thay vắng" thì tiết quay lại cần người, để phân công gấp.
- **Việc cần trả lời** của giáo viên gom: yêu cầu dạy thay, tiết chờ hẹn dạy bù, tiết chưa có ghi chú bàn giao.
- **Nhật ký:** Ban Giám hiệu và quản trị xem; lọc theo người, hành động, ngày; xuất CSV; chỉ đọc.
- **Dữ liệu trường sau go-production:**
  - Sửa nhỏ làm qua trợ lý: trợ lý soạn thay đổi, kiểm tra trùng giờ và định mức, cho xem trước; người quản trị áp dụng, và hoàn tác được tới ngày có hiệu lực.
  - Nạp lại cả file chỉ dùng khi sang học kỳ mới.
- **Cập nhật trực tiếp** (người khác duyệt hay nhận thì màn tự đổi) là việc của backend (đẩy sự kiện). Giao diện không có nút tải lại.
- **Ban Giám hiệu:**
  - Vai Hiệu trưởng có cùng quyền với Phó hiệu trưởng: duyệt, duyệt một phần, trả lại, duyệt xin hủy nghỉ, xem Nhật ký.
  - Người duyệt trước thì khóa người kia, theo trạng thái "người khác đã xử lý".
  - Giáo viên thấy đơn "chờ Ban Giám hiệu duyệt". Lịch sử và Nhật ký ghi đúng tên người đã duyệt.
- **Màn đăng nhập:**
  - Màn lớn chia hai cột. Bên trái: tiêu đề, số liệu trường đã nạp, và ảnh chụp thật của bản thử theo 4 vai (dữ liệu ẩn danh, sinh bằng `scripts/login-assets.mjs`). Ảnh tự chuyển mỗi 6 giây, có thanh tiến độ; dừng khi rê chuột hoặc focus; tắt khi người dùng chọn giảm chuyển động. Bên phải là form: hiện/ẩn mật khẩu, giữ đăng nhập.
  - Ảnh co theo chiều cao màn, nên vừa một màn từ 1024×768 tới 2560×1440, không phải cuộn.
  - Điện thoại chỉ hiện form, kèm một câu giới thiệu.
- **Phân công dạy thay (sửa 02/12/2026):**
  - Tổ trưởng luôn *phân công*, không "nhờ".
  - Tiết hôm nay: người được phân công nhận báo ngay, không chờ xác nhận.
  - Tiết ngày khác: phân công có hiệu lực ngay (người được phân công đã là người dạy). Người đó xác nhận, hoặc từ chối kèm lý do (bắt buộc) chậm nhất 24 giờ trước giờ vào tiết (`COVER_DECLINE_HOURS`, sửa 02/12/2026, thay cho "17:00 hôm trước"). Không trả lời thì coi như nhận. Từ chối thì tiết quay lại "Tiết cần người"; tổ trưởng thấy lý do, giáo viên nghỉ không thấy.
  - Backend: một endpoint phân công `POST /cases/{id}/assignment`; trả lời bằng `POST /cover/periods/{id}/confirm` và `/decline`; tiết có `respond_by` (hạn trả lời, trống = gấp) và `confirmed_at`.
- **Giờ chuông thật của trường (người dùng cung cấp 02/12/2026; cấu hình `BELL_*` ở src/config.py):**
  - Mỗi tiết 45 phút, nghỉ 5 phút giữa hai tiết, không có ra chơi dài.
  - Sáng tiết 1..5: mùa đông (01/11–31/03) vào 06:45 (tiết 1 06:45–07:30 … tiết 5 10:05–10:50); mùa hè vào 07:00 (tiết 5 10:20–11:05).
  - Chiều tiết 6..10 (tiết 1..5 buổi chiều) vào 14:00: tiết 6 14:00–14:45 … tiết 10 17:20–18:05.
  - Bản thử (prototype/ui-v2/src/data/dates.ts) còn giờ giả định cũ, cần sửa theo giờ này.
