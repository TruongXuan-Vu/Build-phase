const VN = 'Asia/Ho_Chi_Minh'
export const DAY_NAMES = ['', 'Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy', 'Chủ nhật'] as const
export const DAY_SHORT = ['', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'] as const

const pad = (n: number) => String(n).padStart(2, '0')
const utc = (iso: string) => new Date(`${iso.slice(0, 10)}T00:00:00Z`)
const toIso = (d: Date) => d.toISOString().slice(0, 10)

export const addDays = (iso: string, n: number) => toIso(new Date(utc(iso).getTime() + n * 86_400_000))
export const weekdayOf = (iso: string) => utc(iso).getUTCDay() || 7
export const mondayOf = (iso: string) => addDays(iso, 1 - weekdayOf(iso))
export const fmtShort = (iso: string) => `${iso.slice(8, 10)}/${iso.slice(5, 7)}`
export const fmtDate = (iso: string) => `${fmtShort(iso)}/${iso.slice(0, 4)}`
export const fmtRange = (from: string, to: string) => (from === to ? fmtDate(from) : `${fmtShort(from)} – ${fmtDate(to)}`)
export const fmtDay = (iso: string) => `${DAY_NAMES[weekdayOf(iso)]} ${fmtShort(iso)}`
export const weekLabel = (monday: string, lastDay: number) => `${fmtShort(monday)} – ${fmtDate(addDays(monday, lastDay - 1))}`

const parts = new Intl.DateTimeFormat('en-GB', { timeZone: VN, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
export function vnClock(at: number | string): { iso: string; minutes: number; hhmm: string } {
  const p = Object.fromEntries(parts.formatToParts(new Date(at)).map((x) => [x.type, x.value]))
  return { iso: `${p.year}-${p.month}-${p.day}`, minutes: Number(p.hour) * 60 + Number(p.minute), hhmm: `${p.hour}:${p.minute}` }
}
export const fmtAt = (at: string) => { const c = vnClock(at); return `${c.hhmm} ${fmtShort(c.iso)}` }

export const toMinutes = (hhmm: string) => Number(hhmm.slice(0, 2)) * 60 + Number(hhmm.slice(3, 5))
export const hhmm = (m: number) => `${pad(Math.floor(m / 60))}:${pad(m % 60)}`
export const num1 = (n: number) => String(Math.round(n * 10) / 10).replace('.', ',')
