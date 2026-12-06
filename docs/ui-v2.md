# Giao diện v2: Trợ lý dạy thay theo hướng AI-first

Tài liệu thiết kế của `frontend/` (chạy và kiểm tra: `frontend/README.md`). Từ 03/12/2026 giao diện gọi API v2 và LLM thật. Tài liệu này **không thay** `DESIGN.md` hay `PRODUCT.md`; các đề xuất sửa hai file đó nằm ở mục 8.

**Có trong bản thử kịch bản nhưng chưa có trên giao diện này, vì backend chưa có:** đổi tiết giữa hai giáo viên, nộp giấy khám, nghỉ nửa ngày hoặc theo tiết, giáo viên gợi ý giờ dạy bù trước khi duyệt, nhập file thời khóa biểu trên trình duyệt. Bản thử đó ở nhánh `feat/ui-v2-prototype`.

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
│ ●● Trợ lý dạy thay                                        🔔 BQ ▾  │  thanh trên cùng, tối đặc, dính đỉnh
├──────────────┬─┬──────────────────────────────────────────────────────┤
│ Trợ lý       │┃│  [Tổng quan | Thời khóa biểu | Đơn của tôi | …]       │
│ điều phối    │┃│  ┌ thẻ trắng: đơn, căn cứ quy chế ────────────────┐  │
│ (kính 45%)   │┃│  └────────────────────────────────────────────────┘  │
│  bong bóng   │┃│  ┌ thẻ trắng: thời khóa biểu, ô ma = đề xuất ─────┐  │
│  trắng       │┃│  │                                                │  │
│              │┃│  └────────────────────────────────────────────────┘  │
│ [ô nhập]     │┃│  ┌ thanh duyệt dính đáy ─ [Trả lại]  [■ Duyệt cả gói]┐ │
└──────────────┴─┴──────────────────────────────────────────────────────┘
                ↑ thanh chia kéo được (280–620px)
```

- **Tràn màn hình**: không có khung nổi, không lề ngoài, không bo góc ngoài. Nền pastel cố định phía sau mọi thứ.
- **Vừa một màn hình** (từ 1100px): cửa sổ không cuộn. Tổng quan và Thời khóa biểu co hàng theo chiều cao còn lại; danh sách và bảng dài cuộn trong khung của chúng. `npm run fit` đo ở 1280x720, 1366x768, 1440x900, 1920x1080.
- **Bản nháp Trợ lý soạn** mở ở thẻ giữa băng chuyền Đơn của tôi; popup sửa ngay loại nghỉ, ngày, lý do và có một nút "Tạo đơn nháp". Trong hội thoại chỉ có một dòng dẫn tới đơn.
- **Thẻ nghiệp vụ không nằm trong chat.** Câu trả lời có đơn hay tiết nào thì chat hiện dòng dẫn (tối đa 3, thêm "Xem cả n mục"), nút bấm chỉ có ở trang. Mọi kết quả cùng thuộc một trang thì trang đó tự mở khi trả lời xong, trừ khi người dùng đã tự chuyển trang (`src/chat/places.ts`).
- **Thanh trên cùng** (trước đây là sidebar): chỉ còn logo, tên trường, chuông, người dùng; **không điều hướng trang**. Dưới 1280px chỉ còn avatar (tên vẫn đọc được qua `title` và chữ ẩn cho trình đọc màn hình).
- **Thanh chọn trang** nằm trên cùng vùng nội dung của mọi trang; trang không có tiêu đề lớn vì tên trang đã ở thanh này: thẻ trắng chứa các trang của vai trò (danh sách ở `src/state/nav.ts`). Trang đang chọn: nền xám nhạt, chữ đậm, gạch dưới tối, `aria-current="page"`; quá hẹp thì cuộn ngang.
- **Khung chat đổi độ rộng được**: kéo thanh chia, hoặc focus vào nó rồi dùng ← → (Shift: bước 64px), Home/End; bấm đúp để về 340px. Độ rộng lưu trong `localStorage`. Thanh chia có `role="separator"` với `aria-valuenow`. Dưới 1100px chat nằm trên nội dung, không có thanh chia.
- Dưới 900px: thẻ thống kê tự xuống dòng, bảng rộng cuộn trong khung của nó.

### Điện thoại (390px): một thiết kế riêng

- Thanh tab của giáo viên có Tổng quan, Đơn, Trả lời; của tổ trưởng có Tổng quan, Trong tổ, Trả lời; của quản trị có Dữ liệu, Lịch, Tài khoản. Thời khóa biểu đã có ở Tổng quan nên nằm trong "Thêm" (`phoneNav` ở `src/state/nav.ts`). Thẻ phân công có tối đa hai nút thì nút ghim ở đáy.
- Một cột thẻ trắng đặc; thanh tab tối đặc ở đáy; vùng chạm ≥ 44px (đo tự động: 0 điều khiển nhỏ hơn).
- Chat mở thành **một trang riêng** (`#/chat` qua tab "Trợ lý"), không phải popup hay nút nổi, để giữ đủ chỗ đọc và gõ trên màn hình nhỏ.
- **Được phân công dạy thay là việc của mọi giáo viên, không phải vai riêng.** Thẻ phân công nằm ở trang **Việc cần trả lời**; Tổng quan và chuông dẫn tới đó.

## 3. Luồng

| Vai | Làm gì, ở trang nào |
|---|---|
| Giáo viên | Nhắn Trợ lý một câu, hoặc bấm "Tạo đơn" ở **Đơn của tôi**, rồi gửi duyệt. Trước khi duyệt không thấy ai dạy thay; duyệt rồi thì thấy tên từng tiết. Gửi đơn xong là viết được ghi chú bàn giao, không phải đợi duyệt |
| Tổ trưởng | **Đơn trong tổ**: chọn người dự kiến cho từng tiết của đơn đang chờ; phân công tiết chưa có người |
| Phó hiệu trưởng, Hiệu trưởng | **Đơn cần duyệt**: xem đơn và người dạy thay đề xuất cạnh nhau (hệ thống gợi ý, tổ trưởng chọn), thời khóa biểu ở dưới; duyệt cả đơn, duyệt phần đã ổn, trả lại cho tổ trưởng, yêu cầu sửa hoặc từ chối |
| Người được phân công dạy thay | **Việc cần trả lời**: xác nhận, hoặc từ chối kèm lý do trước hạn; không trả lời thì coi như nhận. Tiết trùng đơn nghỉ đang chờ duyệt nằm ở nhóm "Chờ kết quả đơn nghỉ của bạn" |
| Quản trị | **Dữ liệu trường**: viết một câu hoặc điền form, xem trước, áp dụng, hoàn tác. **Tài khoản**: tìm người theo tên, xem lần đăng nhập gần nhất, cấp lại mật khẩu; mật khẩu mới chỉ hiện một lần, có nút chép |

Nút nào bấm được do server quyết định; nút khóa kèm lý do. Người khác xử lý trước thì màn báo ai đã làm và tự tải lại. Màn tự lấy dữ liệu mới mỗi 15 giây và khi quay lại tab.

**Giờ hiện tại trên thời khóa biểu.** Ở tuần hiện tại, dòng "Bây giờ" cho biết tiết đang diễn ra, giải lao hoặc hết giờ học. Giờ chuông lấy từ server.

## 4. Token (`frontend/src/tokens.css`)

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
| ô trống | không viền, chữ "Trống" `#6B726E` | xem mục 7 |

**Chữ**: Inter 400/500/600 (có bộ chữ tiếng Việt). Sáu cỡ, khai báo ở `tokens.css`: 12px (giờ, huy hiệu, dòng phụ), 14px (nội dung), 16px (tên thẻ, ô nhập), 20px (tên mục), 28px (số lớn, tên trang trên điện thoại), và cỡ tiêu đề màn đăng nhập. Không viết hoa cả dòng. `tests/type-scale.test.ts` chặn cỡ chữ lẻ.

**Chuyển động**: thẻ hiện lên 280ms. `prefers-reduced-motion` tắt hết, trừ mờ dần giữa các cảnh đăng nhập.

**Màu trạng thái**: một trạng thái một màu, ở danh sách và trong đơn (server gửi `badge`). Việc đang chờ người xem có chấm đỏ trước tên đơn và dòng việc cần làm in đậm.

## 5. Đọc được chữ trên kính

1. **Dữ liệu không nằm trên kính.** Thẻ, bảng, bong bóng chat, ô nhập đều trắng đặc. Kính chỉ là khung.
2. **Chỉ một phần tử blur** trên web: khung Trợ lý điều phối (đo được: 1 phần tử có `backdrop-filter`; 0 bên trong lưới). Thanh trên cùng, thanh duyệt, hộp thoại đều đặc, nên không có blur lồng blur và không blur trên phần tử lặp lại hay đang chuyển động.
3. **Tính tương phản theo lớp chồng thật**, ở từng điểm màu đậm nhất của nền, không đo trên nền trắng giả định (`npm run a11y`). Cặp nào không đạt thì không dùng: chữ mờ trên kính 45% (4,12:1) và trên `#F0F0F0` (4,33:1) được thay bằng chữ phụ.
4. **Mở hộp thoại thì tắt blur** của khung chat bên dưới.
5. **Giảm trong suốt** (`prefers-reduced-transparency`): khung chat thành màu đặc `#F6F8F9`, nền thành màu trơn; 0 phần tử còn blur.

## 5b. Cover flow ở "Đơn của tôi"

Trên web, trang "Đơn của tôi" là một băng chuyền 3D: mỗi thẻ là một đơn, đơn có ngày nghỉ muộn nhất ở cuối và nằm giữa khi mở trang. Bấm thẻ giữa để mở popup chi tiết, có thanh tiến trình của đơn. Lật bằng nút mũi tên, phím ← →, chấm bên dưới hoặc lăn chuột; ở thẻ đầu và thẻ cuối thì trang cuộn tiếp. Người dùng chọn giảm chuyển động thì thẻ không xoay. Trên điện thoại là danh sách phẳng.

Popup chọn người dạy thay dùng danh sách phẳng, vì người chọn cần so sánh mọi phương án cùng lúc.

## 6. Kết quả kiểm tra truy cập

Đo ngày 03/12/2026 bằng `npm run a11y` và `npm run screens` (báo cáo: `frontend/screenshots/a11y-report.md`, sinh tự động, không nằm trong git).

- Tương phản: mọi cặp chữ đang dùng đạt 4,5:1.
- Bàn phím: lưới thời khóa biểu là một điểm dừng Tab, di chuyển bằng mũi tên; mọi điểm dừng có vòng tiêu điểm.
- Hộp thoại: giữ tiêu điểm bên trong, Esc đóng và trả tiêu điểm về nút đã mở.
- Trạng thái ô không chỉ bằng màu: viền khác kiểu, biểu tượng và chữ.
- Điện thoại 390px: không điều khiển nào thấp hơn 44px, không trang nào tràn ngang, ở mọi trang của năm vai.
- **Chưa kiểm**: trình đọc màn hình thật (NVDA, VoiceOver), phóng to 200%, chế độ tương phản cao của Windows, người dùng thật.

## 7. Chỗ lệch so với yêu cầu, và lý do

- **Màu chữ "Trống" `#9AA09C`** chỉ đạt 2,66:1 trên trắng, trái với quy tắc ≥ 4,5:1 trong cùng yêu cầu. Bản thử dùng `#6B726E` (chữ mờ, 4,93:1).
- **Nút kính 0.6 → 0.8**, như ở mục 4.
- **Bỏ blur ở thanh duyệt dính đáy và hộp thoại** để đúng quy tắc "chỉ thanh trên cùng và panel Trợ lý dùng backdrop-filter". Thanh trên cùng giờ là màu đặc nên không cần blur. Thanh tab điện thoại cũng bỏ blur; chỉ còn sheet trợ lý.

## 8. Đề xuất cho `DESIGN.md` và `PRODUCT.md` (chưa sửa hai file)

- `PRODUCT.md` → Operating Context: thêm "trợ lý tự làm việc hoàn tác được; việc ràng buộc duyệt một lần cho cả gói; ngoại lệ tách cho tổ trưởng".
- `PRODUCT.md` → Product Principles: thêm "Đề xuất hiện ngay trên thời khóa biểu, không trong một thẻ riêng".
- `DESIGN.md`: thêm mục "lớp kính" (bốn lớp ở mục 4, quy tắc một phần tử blur, chữ mờ chỉ trên trắng) và trạng thái ô ma.
- `PRODUCT.md` → Accessibility: cỡ chữ nội dung tối thiểu 14px mâu thuẫn với "nội dung 13–15px" của bản thử; cần chọn một.

## 9. Câu hỏi còn mở

1. Chưa có chế độ tối.
2. Có cần lưu độ rộng khung chat theo từng người trên server không, hay chỉ trên máy như hiện nay?
3. Tiết dạy thay đang tính vào định mức như tiết dạy thêm; cần quy chế của trường để biết có giới hạn số tiết dạy thay mỗi tuần không.

## Quy tắc sau review UX (02/12/2026)

- **Dạy thay gấp và chưa gấp:** tổ trưởng luôn *phân công*. Tiết hôm nay: người được phân công nhận báo ngay, kèm đếm ngược tới giờ vào tiết. Tiết ngày khác: người được phân công xác nhận, hoặc từ chối kèm lý do.
- **Trả lại:** phó hiệu trưởng trả gói cho **tổ trưởng**, không trả cho người xin nghỉ, và phải ghi lý do. Người xin nghỉ chỉ thấy "đang được bố trí lại".
- **Duyệt một phần:** còn tiết ngoại lệ thì phó hiệu trưởng duyệt các tiết đã ổn, tiết ngoại lệ giữ lại chờ tổ trưởng chốt. Giáo viên chỉ nhận một thông báo cho mỗi tiết.
- **Đơn của giáo viên:**
  - Bản nháp sửa được loại nghỉ, ngày và lý do.
  - Chưa duyệt thì rút đơn được. Đã duyệt thì "xin hủy nghỉ", cần phó hiệu trưởng đồng ý.
- **Dạy bù:** chỉ đề xuất *sau* ngày nghỉ.
- **Chuông:** chỉ đếm việc còn phải làm hoặc kết quả chưa xem. Bấm vào thì mở đúng trang.
- **Tên trang:** trang của giáo viên là "Việc cần trả lời" (điện thoại: "Trả lời"), khác với "Đơn cần duyệt" của phó hiệu trưởng.
- **Chat:** chip chỉ dẫn đường ("Xem yêu cầu dạy thay"), không nhận thay người dùng.
- **Thời khóa biểu của giáo viên:** Tổng quan là tuần này của mình. Trang Thời khóa biểu xem được tuần sau và lịch từng lớp.
- **Lịch sử:** chứa toàn bộ đơn cũ, có lọc theo tháng. "Đơn của tôi" chỉ giữ 2 đơn gần nhất.

## Bổ sung so với giao diện v1 (02/12/2026)

Đã quyết **không làm**:
- phiên trò chuyện mới;
- ủy quyền duyệt (Hiệu trưởng và Phó hiệu trưởng đều tự duyệt, không giao quyền cho nhau);
- nhiều cơ sở (chỉ một cơ sở);
- nút tải lại / nạp lại thủ công.

Đã thêm:

- **Đăng nhập, đổi vai trò:** đăng xuất hoặc người khác đăng nhập thì về trang đầu; đổi vai thì giữ trang nếu vai mới xem được. người có nhiều vai trò chọn vai khi đăng nhập. Đổi vai và đăng xuất ở menu tài khoản. Vào trang không thuộc vai trò thì thấy trang "không có quyền", có nút về Tổng quan.
- **Đổi mật khẩu:** ở menu tài khoản, trên cả web và điện thoại (`src/ui/Password.tsx`). Đổi xong thì trình duyệt đang dùng vẫn đăng nhập, máy khác về màn đăng nhập. Nhập sai quá nhiều lần thì màn đăng nhập ghi còn bao nhiêu phút.
- **Trợ lý chỉ có một cuộc trò chuyện liên tục.**
  - Trao đổi cũ được tóm tắt vào *trí nhớ*, mở bằng nút "Nhớ · N". Người dùng xem và xóa từng điều, hoặc quên hết.
  - Câu trả lời hiện dần, có nút **Dừng**.
  - Việc báo cho người khác (như gửi đơn) thì trợ lý **hỏi xác nhận** ngay trong chat.
- **Ghi chú bàn giao:** người nghỉ viết cho từng tiết. Trợ lý tách bản nháp từ giáo án; người nghỉ xem lại rồi lưu. Viết được ngay khi đơn chờ duyệt; người dạy thay chỉ thấy sau khi đơn được duyệt. Đơn bị yêu cầu sửa thì ghi chú giữ lại cho những tiết còn trong đơn.
- **Dạy bù sau khi duyệt:** hiện giờ đã hẹn, đổi giờ, hoặc hẹn giờ nếu chưa có. Hết giờ thì tự ghi là đã dạy bù.
- **Xin miễn:** người đã nhận dạy thay báo "có việc đột xuất" kèm lý do. Tiết quay lại "Tiết cần người" của tổ trưởng.
- **Trạng thái tiết hôm nay:** sắp dạy, đang dạy, đã dạy (tự ghi). Tổ trưởng "báo người thay vắng" thì tiết quay lại cần người, để phân công gấp.
- **Việc cần trả lời** của giáo viên gom: yêu cầu dạy thay, tiết chờ hẹn dạy bù, tiết chưa có ghi chú bàn giao.
- **Nhật ký:** Ban Giám hiệu và quản trị xem; lọc theo người, hành động, ngày; xuất CSV; chỉ đọc.
- **Dữ liệu trường sau go-production:**
  - Sửa nhỏ làm qua trợ lý: trợ lý soạn thay đổi, kiểm tra trùng giờ và định mức, cho xem trước; người quản trị áp dụng, và hoàn tác được tới ngày có hiệu lực.
  - Khi soạn trên trang Dữ liệu trường, quản trị viên có thể ghi lý do nội bộ. Lý do đi cùng bản ghi xem trước và lịch sử thay đổi, chỉ hiện cho người có quyền xem hồ sơ. Thông báo cho giáo viên liên quan chỉ hiển thị lịch đã thay đổi.
  - Nạp lại cả file chỉ dùng khi sang học kỳ mới.
- **Cập nhật trực tiếp** (người khác duyệt hay nhận thì màn tự đổi) là việc của backend (đẩy sự kiện). Giao diện không có nút tải lại.
- **Ban Giám hiệu:**
  - Vai Hiệu trưởng có cùng quyền với Phó hiệu trưởng: duyệt, duyệt một phần, trả lại, duyệt xin hủy nghỉ, xem Nhật ký.
  - Người duyệt trước thì khóa người kia, theo trạng thái "người khác đã xử lý".
  - Giáo viên thấy đơn "chờ Ban Giám hiệu duyệt". Lịch sử và Nhật ký ghi đúng tên người đã duyệt.
- **Màn đăng nhập:**
  - Màn lớn chia hai cột. Bên trái là ba cảnh khác nhau của sản phẩm (`src/ui/LoginIntro.tsx`): nhắn một câu và đơn được soạn sẵn; danh sách đồng nghiệp xếp hạng kèm lý do; đơn đã duyệt và màn điện thoại của người dạy thay. Nền mỗi cảnh là màu trạng thái của bước đó (cần người, đề xuất, đã chốt). Ba cảnh nằm trên một dải trượt ngang 600ms, nội dung cảnh mới hiện lần lượt. Các cảnh tự chạy một lần rồi dừng, bấm vào bước nào thì xem bước đó; người dùng chọn giảm chuyển động thì không tự chạy, bấm thì cảnh đổi bằng mờ dần. Bên phải là form, có nút hiện/ẩn mật khẩu.
  - Vừa một màn từ 1024×768, không phải cuộn.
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
