// NGÀY demo đóng băng: thứ Tư 02/12/2026. KHÔNG dùng new Date() cho ngày. Riêng GIỜ trong ngày (vạch "bây giờ" trên thời khóa biểu)
// lấy theo đồng hồ thật ở src/ui/useNow.ts, hoặc ?now=HH:MM để ảnh chụp ổn định.
import type { Day } from './types.ts'
export const DAY_NAMES = ['', 'Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu'] as const
export const DAY_SHORT = ['', 'T2', 'T3', 'T4', 'T5', 'T6'] as const
export const TODAY_DAY: Day = 3
export const DAYS_W: Day[] = [1, 2, 3, 4, 5]
const pad = (n: number) => String(n).padStart(2, '0')
/** Thứ Hai của tuần cách tuần hiện tại `offset` tuần (tuần hiện tại: 30/11/2026). */
export function weekStart(offset: number): Date {
  return new Date(Date.UTC(2026, 10, 30 + offset * 7))
}
export function dateOf(offset: number, day: Day): Date {
  return new Date(Date.UTC(2026, 10, 30 + offset * 7 + (day - 1)))
}
export const fmt = (d: Date) => `${pad(d.getUTCDate())}/${pad(d.getUTCMonth() + 1)}/${d.getUTCFullYear()}`
export const fmtShort = (d: Date) => `${pad(d.getUTCDate())}/${pad(d.getUTCMonth() + 1)}`
export const TODAY = dateOf(0, TODAY_DAY)
export const weekLabel = (offset: number) => `${fmtShort(dateOf(offset, 1))} – ${fmt(dateOf(offset, 5))}`
/** Tiết 1–5 buổi sáng, 6–8 buổi chiều (hiển thị "Chiều · Tiết 1–3"). */
export const periodLabel = (p: number) => (p <= 5 ? `Tiết ${p}` : `Chiều · Tiết ${p - 5}`)
export const periodShort = (p: number) => (p <= 5 ? `${p}` : `C${p - 5}`)
export const num1 = (n: number) => String(Math.round(n * 10) / 10).replace('.', ',')

/** Giờ chuông (phút từ 00:00). GIẢ ĐỊNH lịch phổ biến; file thời khóa biểu của trường không có giờ chuông (câu hỏi mở trong docs). */
/** Giờ chuông thật của trường: mỗi tiết 45 phút, nghỉ 5 phút giữa hai tiết. Sáng mùa đông (01/11–31/03) vào 06:45,
 *  mùa hè 07:00; chiều vào 14:00. Ngày demo 02/12/2026 là mùa đông. */
const bells = (start: number, n: number, first: number): Record<number, [number, number]> => Object.fromEntries(Array.from({ length: n }, (_, i) => [first + i, [start + i * 50, start + i * 50 + 45] as [number, number]]))
export const MORNING_START = { winter: 6 * 60 + 45, summer: 7 * 60 }
export const BELL: Record<number, [number, number]> = { ...bells(MORNING_START.winter, 5, 1), ...bells(14 * 60, 3, 6) }
export const hhmm = (m: number) => `${pad(Math.floor(m / 60))}:${pad(m % 60)}`
export type NowPos =
  | { kind: 'in'; period: number; frac: number; left: number }
  | { kind: 'break'; after: number; next: number; left: number } // giữa hai tiết: vạch nằm ở đáy tiết vừa xong
  | { kind: 'out'; text: string }
/** Vị trí của "bây giờ" so với giờ chuông. */
export function nowPos(m: number): NowPos {
  const ps = Object.keys(BELL).map(Number)
  for (const p of ps) { const [a, b] = BELL[p]; if (m >= a && m < b) return { kind: 'in', period: p, frac: (m - a) / (b - a), left: b - m } }
  for (let i = 0; i < ps.length - 1; i++) {
    const [, b] = BELL[ps[i]], [a] = BELL[ps[i + 1]]
    if (m >= b && m < a) return ps[i] === 5 ? { kind: 'out', text: `Nghỉ trưa, buổi chiều vào lúc ${hhmm(a)}` } : { kind: 'break', after: ps[i], next: ps[i + 1], left: a - m }
  }
  return m < BELL[1][0] ? { kind: 'out', text: `Chưa vào học, tiết 1 bắt đầu lúc ${hhmm(BELL[1][0])}` } : { kind: 'out', text: 'Đã hết giờ học hôm nay' }
}
