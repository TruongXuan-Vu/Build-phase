// Định dạng ngày giờ hiển thị (giờ Việt Nam), và tên/màu theo loại thẻ. Mã chỉ để chọn màu, không in ra màn hình.

import type { CardType, PeriodRow, Tone } from './types.ts'

const WEEKDAY = ['CN', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7']

/** "2026-11-23" -> "T2 23/11". */
export function dayLabel(iso: string): string {
  const [y, m, d] = iso.split('-').map(Number)
  if (!y || !m || !d) return iso
  const wd = new Date(Date.UTC(y, m - 1, d)).getUTCDay()
  return `${WEEKDAY[wd]} ${String(d).padStart(2, '0')}/${String(m).padStart(2, '0')}`
}

/** "2026-11-23" -> "23/11/2026". */
export function fullDate(iso: string): string {
  const [y, m, d] = iso.split('-')
  return y && m && d ? `${d}/${m}/${y}` : iso
}

const VN = 'Asia/Ho_Chi_Minh'

/** ISO UTC -> "08:05" (hôm nay) hoặc "08:05 18/11". */
export function timeLabel(iso: string, now: Date = new Date()): string {
  const t = new Date(iso)
  if (Number.isNaN(t.getTime())) return ''
  const hm = t.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit', hour12: false, timeZone: VN })
  const day = (x: Date) => {
    const [dd, mm] = x.toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit', timeZone: VN }).split(/\D+/)
    return `${dd}/${mm}`
  }
  return day(t) === day(now) ? hm : `${hm} ${day(t)}`
}

/** ISO UTC -> "08:05 18/11/2026" (giờ Việt Nam): cho nhật ký, nơi dòng cũ phải đọc được ngày đầy đủ. */
export function dateTimeLabel(iso: string): string {
  const t = new Date(iso)
  if (Number.isNaN(t.getTime())) return ''
  const hm = t.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit', hour12: false, timeZone: VN })
  const d = t.toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit', year: 'numeric', timeZone: VN })
  return `${hm} ${d}`
}

const WEEKDAY_LONG = ['Chủ nhật', 'Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy']

/** "Thứ Tư, 18/11/2026" (giờ Việt Nam). */
export function todayLabel(now: Date = new Date()): string {
  const [d, m, y] = now.toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit', year: 'numeric', timeZone: VN }).split(/\D+/)
  const wd = new Date(Date.UTC(Number(y), Number(m) - 1, Number(d))).getUTCDay()
  return `${WEEKDAY_LONG[wd]}, ${d}/${m}/${y}`
}

/** Nhãn tiếng Việt của trạng thái ca (khớp `CASE_STATE_LABELS` của backend). Mã lạ thì không có nhãn, không in mã ra. */
const CASE_STATE: Record<string, string> = {
  draft: 'Nháp',
  submitted: 'Đã gửi',
  changes_requested: 'Cần sửa',
  awaiting_approval: 'Chờ duyệt',
  awaiting_substitute: 'Chờ bố trí',
  substitute_assigned: 'Đã bố trí',
  exemption_requested: 'Có xin miễn chờ xử lý',
  makeup_pending: 'Chờ dạy bù',
  completed: 'Hoàn tất',
  rejected: 'Bị từ chối',
  cancelled: 'Đã hủy',
}

export function caseStateLabel(code: string): string | undefined {
  return CASE_STATE[code]
}

export const CARD_KIND: Record<CardType, string> = {
  own_request: 'Đơn của bạn',
  pending_approval: 'Đơn nghỉ',
  period_plan: 'Phương án trọn ca theo tiết',
  replan: 'Lập lại phương án',
  assigned_to_me: 'Bạn được bố trí',
  makeup_pending: 'Chờ dạy bù',
  delegation_draft: 'Ủy quyền duyệt',
  leave_draft: 'Bản nháp đơn',
  handover_notes: 'Bàn giao bài dạy',
  handover_draft: 'Bản nháp bàn giao',
}

export function cardKind(type: string): string {
  return (CARD_KIND as Record<string, string>)[type] ?? 'Thẻ'
}

/** Lớp Tailwind cho chấm màu của badge. */
export const TONE_DOT: Record<Tone, string> = {
  neutral: 'bg-muted-foreground',
  info: 'bg-active',
  success: 'bg-success',
  warning: 'bg-waiting',
  danger: 'bg-destructive',
}

/** Lớp Tailwind cho huy hiệu trạng thái dạng viên thuốc (nền nhạt, viền, chữ đậm). Chữ nhãn luôn hiện, màu chỉ để nhấn. */
export const TONE_BADGE: Record<Tone, string> = {
  neutral: 'border-border bg-muted text-muted-foreground',
  info: 'border-active/30 bg-active/10 text-active',
  success: 'border-success/30 bg-success/10 text-success',
  warning: 'border-waiting bg-waiting/15 text-warn',
  danger: 'border-destructive/40 bg-destructive/10 text-destructive-text',
}

export function initials(name: string): string {
  // Bỏ phần trong ngoặc (vd "Giáo viên Mẫu (Toán, A)") rồi lấy chữ cái đầu của hai từ cuối còn lại.
  const parts = name.replace(/\(.*?\)/g, ' ').trim().split(/\s+/).filter(Boolean)
  if (parts.length === 0) return '?'
  const first = parts.length > 1 ? parts[parts.length - 2][0] : ''
  return (first + parts[parts.length - 1][0]).toUpperCase()
}

export function periodWhen(row: PeriodRow): string {
  return `${dayLabel(row.date)}${row.period ? ` · Tiết ${row.period}` : ' · cả ca'}`
}

export function periodWhat(row: PeriodRow): string {
  return [row.class_name, row.subject].filter(Boolean).join(' · ')
}
