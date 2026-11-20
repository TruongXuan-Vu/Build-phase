---
name: Trợ lý điều phối vắng mặt & dạy thay
description: Giao diện Operate đơn sắc cho trường THCS: giấy trắng, mực đen, một sắc vàng cho "đang chờ" và một sắc xanh cho "đang làm".
colors:
  background: "oklch(0.99 0 0)"
  foreground: "oklch(0.21 0.03 265)"
  card: "oklch(1 0 0)"
  primary: "oklch(0.21 0.03 265)"
  primary-hover: "oklch(0.31 0.03 265)"
  primary-foreground: "oklch(1 0 0)"
  secondary: "oklch(0.94 0 0)"
  muted: "oklch(0.97 0 0)"
  muted-foreground: "oklch(0.44 0 0)"
  accent: "oklch(0.94 0 0)"
  border: "oklch(0.92 0 0)"
  ring: "oklch(0.21 0.03 265)"
  sidebar: "oklch(0.98 0 0)"
  waiting: "oklch(0.81 0.17 75.35)"
  active: "oklch(0.55 0.22 264.53)"
  destructive: "oklch(0.63 0.19 23.03)"
  warn: "oklch(0.55 0.15 70)"
  success: "oklch(0.55 0.14 150)"
typography:
  title:
    fontFamily: "Plus Jakarta Sans, DM Sans, system-ui, sans-serif"
    fontSize: "1.5rem"
    fontWeight: 600
    lineHeight: 1.33
  headline:
    fontFamily: "Plus Jakarta Sans, DM Sans, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 600
    lineHeight: 1.5
  card-title:
    fontFamily: "Plus Jakarta Sans, DM Sans, system-ui, sans-serif"
    fontSize: "15px"
    fontWeight: 600
    lineHeight: 1.6
  body:
    fontFamily: "DM Sans, system-ui, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: "20px"
  label:
    fontFamily: "DM Sans, system-ui, sans-serif"
    fontSize: "12px"
    fontWeight: 500
    lineHeight: "16px"
  mono:
    fontFamily: "IBM Plex Mono, ui-monospace, monospace"
    fontSize: "12px"
    fontWeight: 400
rounded:
  sm: "4px"
  md: "6px"
  lg: "8px"
  full: "9999px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  xl: "24px"
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.primary-foreground}"
    rounded: "{rounded.md}"
    padding: "0 12px"
    height: "36px"
  button-primary-hover:
    backgroundColor: "{colors.primary-hover}"
  button-secondary:
    backgroundColor: "{colors.card}"
    textColor: "{colors.foreground}"
    rounded: "{rounded.md}"
    padding: "0 12px"
    height: "36px"
  button-secondary-hover:
    backgroundColor: "{colors.accent}"
  button-danger:
    backgroundColor: "{colors.card}"
    textColor: "{colors.destructive}"
    rounded: "{rounded.md}"
    padding: "0 12px"
    height: "36px"
  card:
    backgroundColor: "{colors.card}"
    textColor: "{colors.foreground}"
    rounded: "{rounded.lg}"
  field:
    backgroundColor: "{colors.card}"
    textColor: "{colors.foreground}"
    rounded: "{rounded.md}"
    padding: "8px 12px"
  nav-item:
    textColor: "{colors.muted-foreground}"
    rounded: "{rounded.md}"
    height: "36px"
    padding: "0 10px"
  nav-item-active:
    backgroundColor: "{colors.secondary}"
    textColor: "{colors.foreground}"
  badge:
    textColor: "{colors.foreground}"
    rounded: "{rounded.full}"
    padding: "0 8px"
  chip:
    backgroundColor: "{colors.card}"
    textColor: "{colors.foreground}"
    rounded: "{rounded.full}"
    padding: "4px 12px"
---

# Design System: Trợ lý điều phối vắng mặt & dạy thay

## Overview

**Creative North Star: "Bảng phân công" (The Duty Board)**

Giao diện giống một bảng phân công trên tường phòng giáo vụ: nền giấy trắng, chữ mực đen, đường kẻ mảnh, và chỉ hai màu tín hiệu. Vàng nghĩa là *đang chờ*, xanh nghĩa là *đang làm*; mọi thứ còn lại là đen trắng xám. Màu không để trang trí; màu để nói trạng thái của một việc. Người dùng là giáo viên, tổ trưởng, BGH và hiệu trưởng giữa giờ làm việc, nên giao diện phải đọc được trong một liếc và bấm đúng nút trong vài chạm, kể cả bằng một tay trên điện thoại.

Cấu trúc nhất quán, không bất ngờ: thanh bên các luồng (cần làm, chờ người khác, đã xong), vùng giữa là hội thoại với Trợ lý và các thẻ có nút, cột phải là hồ sơ ca. Thẻ là đơn vị của công việc: đầu thẻ (loại, tiêu đề, huy hiệu trạng thái), các khối thông tin, thanh nút do server quyết định, dấu "ai đã làm lúc nào". Giao diện không tự suy quyền; nó vẽ nút server trả về và nói vì sao nút khóa.

**Key Characteristics:**
- Đơn sắc đen-trắng-xám, hai màu tín hiệu (vàng chờ, xanh làm), thêm đỏ chỉ cho hành động không hoàn tác và lỗi.
- Phẳng ở trạng thái nghỉ: chỉ viền mảnh và một bóng nhẹ cho thẻ và nút phụ; không bóng đổ lớn, không gradient, không kính mờ.
- Hai họ chữ (DM Sans thân, Plus Jakarta Sans tiêu đề), cỡ nhỏ và dày đặc thông tin (14px thân, 12px nhãn), số dạng tabular.
- Tiếng Việt có dấu, giọng trung tính xưng "bạn"; mã trạng thái và tên công cụ không bao giờ hiện ra.
- Chuyển động ngắn (0,3s, một lần khi thẻ hiện ra), tắt hẳn khi `prefers-reduced-motion`.

## Colors

Bảng màu gần như không có sắc độ: xám trung tính đến từ trắng tới đen, cộng hai màu tín hiệu và hai màu cảnh báo. Mọi giá trị khai báo OKLCH trong `@theme` của `frontend/src/index.css` (nguồn chuẩn); frontmatter ở trên lặp đúng giá trị đó.

### Primary
- **Mực xanh đen** (oklch(0.21 0.03 265), gần #111827): nút chính, chữ nội dung, huy hiệu "TL" của Trợ lý, nút lọc đang chọn, toast. Nút chính hover chuyển sang **Mực nhạt** (oklch(0.31 0.03 265)).

### Secondary (tín hiệu trạng thái)
- **Vàng chờ** (oklch(0.81 0.17 75.35)): việc đang chờ ai đó; chấm huy hiệu `warning`, chip "Đột xuất" (ở 40% độ đặc), thẻ "Kiểm tra" trên dòng tiết, băng báo "Người khác đã xử lý trước bạn" (viền, nền 10%), biểu tượng lưu ý. Không dùng làm màu chữ.
- **Xanh làm** (oklch(0.55 0.22 264.53)): việc đang tiến hành hoặc chưa đọc; chấm huy hiệu `info`, chấm chưa đọc ở thanh bên.

### Tertiary (kết quả)
- **Xanh lá thành** (oklch(0.55 0.14 150)): chấm huy hiệu `success`, "Đang hiệu lực" của ủy quyền.
- **Đỏ hủy** (oklch(0.63 0.19 23.03)): chữ nút nguy hiểm, thông báo lỗi, chấm `danger`.
- **Nâu cảnh báo** (oklch(0.55 0.15 70)): chữ cho hệ quả cần lưu ý trong khối `impact_notes`.

### Neutral
- **Giấy** (oklch(0.99 0 0)): nền trang. **Thẻ** (oklch(1 0 0)): nền thẻ, ô nhập, nút phụ.
- **Giấy bên** (oklch(0.98 0 0)): nền thanh bên. **Xám mờ** (oklch(0.97 0 0)): dải dấu "ai đã làm", mã ca, chú thích.
- **Xám chọn** (oklch(0.94 0 0)): mục đang chọn, hover, dòng trạng thái. **Đường kẻ** (oklch(0.92 0 0)): mọi viền và đường chia.
- **Chữ phụ** (oklch(0.44 0 0)): chữ nhãn, chú thích, lý do khóa nút.

### Named Rules
**Quy tắc Hai Tín Hiệu.** Chỉ có vàng và xanh mang nghĩa trạng thái. Không thêm màu thứ ba cho "đẹp". Màu không đứng một mình: luôn đi cùng chữ nhãn (`label`), vì có người dùng không phân biệt được màu.
**Quy tắc Mã Không Lộ.** `tone`, `status.code`, `tag.code` chỉ để chọn màu; không bao giờ in ra. Luôn in `label` tiếng Việt.

## Typography

**Body Font:** DM Sans (dự phòng `system-ui, sans-serif`); **Display Font** cho tiêu đề (h1–h3): Plus Jakarta Sans. Nạp từ Google Fonts.
**Mono Font:** IBM Plex Mono, chỉ cho mã ca rút gọn 8 ký tự và mã trích dẫn `[PACK-…]`.

**Character:** Một họ chữ hình học trung tính, đọc nhanh ở cỡ nhỏ; phân cấp bằng trọng lượng (500 và 600) và màu chữ phụ, không bằng cỡ chữ lớn. Số dạng tabular để cột ngày, tiết thẳng hàng.

### Hierarchy
- **Title** (600, 24px, 32px): tiêu đề màn đơn (Đăng nhập, 403, 404, chọn vai trò).
- **Headline** (600, 16px, 24px): tiêu đề trang trong khung (Trợ lý, Nhật ký, Ủy quyền).
- **Card title** (600, 15px, 24px): tiêu đề thẻ, tên luồng ở cột phải.
- **Body** (400/500, 14px, 20px): nội dung, nút, ô nhập. Đoạn văn dùng `text-wrap: pretty`, tiêu đề `balance`.
- **Label** (500, 12px, 16px): loại thẻ, nhãn trường, lý do khóa nút, chú thích. Mốc thời gian ở thanh bên 11px (thấp nhất hệ thống).
- **Mono** (400, 12px): mã ca, mã trích dẫn.

### Named Rules
**Quy tắc Dấu Đủ Chỗ.** Tiếng Việt xếp dấu chồng (ệ, ẫ, ổ): `line-height` tối thiểu 1.33 cho chữ nhỏ, không `truncate` làm cụt dấu ở dòng thấp, không dùng `leading-none` cho nội dung có dấu.
**Quy tắc Chữ Ngắn Gọn.** Câu ngắn, chủ động, xưng "bạn"; không thuật ngữ kỹ thuật.

## Layout

Khung ứng dụng là ba vùng cố định. **Thanh bên** 17rem (`md:w-68`) dính trên cùng, cao bằng màn hình, cuộn riêng phần luồng; dưới là menu trang theo vai trò, người dùng, đổi vai trò. **Vùng giữa** là cột flex: đầu trang, dòng thông báo lỗi Trợ lý (nếu có), vùng cuộn thẻ và tin nhắn, ô nhập dính đáy. **Cột phải** 20rem (`lg:w-80`) là hồ sơ ca, dính, cuộn riêng; dưới `lg` nó rơi xuống dưới vùng giữa, dưới `md` thanh bên thu thành nút "Cuộc trò chuyện" bật/tắt ở đầu trang.

Nhịp khoảng cách theo bước 4px: 4, 8, 12, 16, 24. Lề ngang của vùng nội dung 16px trên điện thoại, 24px từ `sm`. Thẻ xếp dọc cách nhau 20px; bên trong thẻ mỗi khối cách nhau bằng đường kẻ mảnh với đệm 16×12px. Màn đơn (đăng nhập, chọn vai trò, 403, 404) là một cột 24–28rem canh giữa, cách đầu 64px.

Điểm ngắt dùng của Tailwind: `sm` 640, `md` 768 (thanh bên cố định), `lg` 1024 (cột phải). Điện thoại 390px là bề mặt chính cho người dạy thay.

## Elevation & Depth

Phẳng. Độ sâu đến từ viền 1px màu đường kẻ và nền thẻ (trắng) trên nền giấy (hầu trắng), không từ bóng. Hệ thống có đúng một bóng.

### Shadow Vocabulary
- **Bóng giấy** (`box-shadow: 0 1px 2px 0 rgb(0 0 0 / 0.09)`): thẻ, nút phụ, toast. Không thêm bóng khi hover.

### Named Rules
**Quy tắc Phẳng Mặc Định.** Không bóng đổ lớn, không gradient, không `backdrop-filter`. Hộp xác nhận nổi bật bằng viền đen đậm, không bằng bóng.

## Shapes

Góc bo vừa phải, nhất quán: nút và ô nhập 6px (`rounded-md`), thẻ và hộp thông báo 8px (`rounded-lg`), huy hiệu và chip hình viên thuốc (`rounded-full`), nhãn nhỏ trên dòng tiết 4px. Viền 1px màu đường kẻ ở mọi nơi; viền đen 1px chỉ cho hộp cần quyết định (xác nhận, ngắt). Biểu tượng là ký tự chữ (›, ✓, ☰, ✕) và chấm tròn, không thư viện biểu tượng.

## Components

### Buttons
- **Shape:** chữ nhật bo 6px, cao 36px, đệm ngang 12px, chữ 14px/500.
- **Primary:** nền mực đen, chữ trắng; hover mực nhạt. Dùng cho hành động chính duy nhất của một thẻ.
- **Secondary:** nền thẻ, viền mảnh, bóng giấy; hover xám chọn. **Danger:** như secondary nhưng chữ đỏ hủy; hành động nguy hiểm không tô nền đỏ.
- **Disabled:** độ đặc 50%, con trỏ `not-allowed`; lý do khóa hiện bằng chữ ngay dưới thanh nút (`aria-describedby`), không chỉ ở `title`.
- **Focus:** vòng 2px màu ring, cách 2px, cho mọi điều khiển.

### Chips
- **Bộ lọc/gợi ý:** viên thuốc, nền thẻ, viền mảnh, 12px. Bộ lọc đang chọn đảo màu (nền đen, chữ trắng, `aria-pressed`). Chip "Đột xuất" nhỏ hơn, nền vàng chờ 40%.

### Cards / Containers
- **Corner Style:** 8px. **Background:** thẻ trắng. **Shadow:** bóng giấy. **Border:** 1px đường kẻ.
- **Cấu trúc:** đầu thẻ (loại thẻ nhãn 12px, tiêu đề 15px, tiêu đề phụ, huy hiệu bên phải), các khối ngăn bằng đường kẻ, thanh nút, dải dấu "ai đã làm" nền xám mờ có dấu ✓.
- **Hiện ra:** trượt lên 8px và hiện dần trong 0,3s, một lần.

### Inputs / Fields
- **Style:** nền thẻ, viền mảnh, bo 6px, đệm 8×12px, chữ 14px; nhãn ngay trên ô, trường không bắt buộc ghi "(không bắt buộc)".
- **Focus:** vòng 2px màu ring. **Error:** thông báo đỏ hủy ngay dưới biểu mẫu, `role="alert"`.

### Navigation
- **Thanh bên:** mục menu cao 36px, chữ phụ; mục đang chọn nền xám chọn, chữ mực. Luồng là hàng hai dòng (tiêu đề đậm nếu chưa đọc + dòng phụ), nhóm theo "Cần bạn xử lý / Đang chờ người khác / Đã xong", chấm xanh làm cho chưa đọc, giờ ở góc phải.
- **Điện thoại:** thanh bên ẩn, nút "☰ Cuộc trò chuyện" mở ra dưới thanh đầu.

### Thẻ việc (signature component)
Thẻ là sản phẩm. Tám loại cùng khung; khác nhau ở khối bên trong (`facts`, `period_rows`, `checks`, `citation`, `impact_notes`, `timeline`) và nút. Dòng tiết (`PeriodRowView`) là mẫu lặp: ngày và tiết bên trái (cột 7rem), người dạy ở giữa kèm lý do một dòng, nhãn "Kiểm tra/Dạy bù" và trạng thái bên phải. Hộp xác nhận (`alertdialog`) hiện ngay trong thẻ, viền đen, nói rõ hậu quả và "Không hoàn tác được".

## Do's and Don'ts

### Do:
- **Do** để server quyết định nút: chỉ vẽ `actions` trả về, và với nút khóa luôn hiện `disabled_reason` bằng chữ.
- **Do** khóa mọi nút của thẻ khi đang lưu và hiện "Đang lưu…"; khi 409 hiện "Người khác đã xử lý trước bạn" kèm nút "Tải lại".
- **Do** nói rõ hậu quả trước hành động rủi ro; hành động không hoàn tác ghi thẳng "Không hoàn tác được".
- **Do** in `label` tiếng Việt cho mọi trạng thái, ngày dạng `dd/mm/yyyy`, giờ Việt Nam.
- **Do** giữ vùng chạm ≥ 44px trên điện thoại và đảm bảo tương phản chữ ≥ 4.5:1.

### Don't:
- **Don't** in mã trạng thái, `tone`, tên công cụ hay mã UUID đầy đủ cho người dùng.
- **Don't** thêm màu thứ ba cho trạng thái, bóng đổ lớn, gradient hay kính mờ.
- **Don't** chỉ truyền trạng thái bằng màu; luôn kèm chữ.
- **Don't** để người xin nghỉ thấy lý do xin miễn của người thay, ở bất kỳ thẻ nào.
- **Don't** dùng GSAP hay chuyển động trang trí; chuyển động chỉ để báo trạng thái xuất hiện.
