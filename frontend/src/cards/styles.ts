// Lớp Tailwind dùng chung (theo mockup: nút chính đen, nút phụ viền).
// Chiều cao dùng `min-h`, không dùng `h` cố định: nhãn tiếng Việt xuống dòng vẫn không bị cắt dấu.
// Điện thoại: vùng chạm tối thiểu 44px (min-h-11); từ md trở lên gọn lại 36px.

const BASE =
  'inline-flex min-h-11 items-center justify-center rounded-md px-3 py-2 text-center font-medium leading-5 transition-colors disabled:opacity-50 md:min-h-9 md:py-1.5'

export const BTN = {
  primary: `${BASE} bg-primary text-primary-foreground hover:bg-primary-hover`,
  secondary: `${BASE} border border-border bg-card shadow-xs hover:bg-accent`,
  danger: `${BASE} border border-border bg-card text-destructive-text shadow-xs hover:bg-accent`,
} as const

/** Ô nhập, ô chọn, vùng văn bản: viền đạt 3:1 (WCAG 1.4.11). */
export const FIELD = 'block w-full min-h-11 rounded-md border border-input bg-card px-3 py-2 md:min-h-9'

/** Chip gợi ý và lọc: vùng chạm 44px trên điện thoại. */
export const CHIP =
  'inline-flex min-h-11 items-center rounded-full border px-3 py-1 text-xs transition-colors md:min-h-8 disabled:opacity-50'
