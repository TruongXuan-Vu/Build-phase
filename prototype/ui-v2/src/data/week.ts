import type { Change, PeriodDef, Slot, Week } from '../api/types.ts'
import { toMinutes } from './dates.ts'

export type Who = { mode: 'class' | 'teacher'; id: string }
export interface Cell { subject: string; detail: string; change: Change | null; ghost: boolean }

const shortName = (name: string) => name.split(/\s+/).slice(-2).join(' ')

export function cellAt(week: Week, who: Who, date: string, period: number): Cell | null {
  const here = (x: { date: string; period: number }) => x.date === date && x.period === period
  const slots: Slot[] = week.slots.filter(here)
  const changes = week.changes.filter(here)
  const base = slots[0]
  if (who.mode === 'teacher') {
    const away = changes.find((c) => c.absent_teacher_id === who.id && c.kind !== 'makeup')
    const extra = changes.find((c) => c.teacher_id === who.id && c !== away)
    if (extra) return { subject: extra.subject, detail: `${extra.class_id}${extra.kind === 'makeup' ? '' : ` · thay ${shortName(extra.absent_teacher_name)}`}`, change: extra, ghost: true }
    if (!base && !away) return null
    return { subject: base?.subject ?? away!.subject, detail: base?.class_id ?? away!.class_id, change: away ?? null, ghost: false }
  }
  const change = changes[0] ?? null
  if (!base && !change) return null
  const teachers = change ? [change.teacher_name ?? (change.kind === 'leave' ? change.absent_teacher_name : '')] : slots.map((s) => s.teacher_name)
  return { subject: base?.subject ?? change!.subject, detail: [...new Set(teachers.filter(Boolean))].map(shortName).join(' · '), change, ghost: !base }
}

export function badgeText(c: Change, who: Who): string {
  if (c.kind === 'leave') return c.label
  if (c.kind === 'makeup') return 'Dạy bù'
  if (c.kind === 'self_study') return 'Lớp tự học'
  if (who.mode === 'teacher' && c.absent_teacher_id === who.id && c.teacher_name) return shortName(c.teacher_name)
  return c.status === 'proposed' ? 'Đề xuất' : 'Dạy thay'
}

export type NowPos = { kind: 'in'; period: number; frac: number; left: number } | { kind: 'break'; after: number; next: PeriodDef; left: number } | { kind: 'out'; text: string }

export function nowPos(periods: PeriodDef[], m: number): NowPos {
  const ps = periods.map((p) => ({ p, a: toMinutes(p.starts_at), b: toMinutes(p.ends_at) }))
  if (!ps.length) return { kind: 'out', text: 'Chưa có giờ học' }
  const cur = ps.find((x) => m >= x.a && m < x.b)
  if (cur) return { kind: 'in', period: cur.p.period, frac: (m - cur.a) / (cur.b - cur.a), left: cur.b - m }
  const i = ps.findIndex((x) => m < x.a)
  if (i === 0) return { kind: 'out', text: `Chưa vào học, ${ps[0].p.label.toLowerCase()} bắt đầu lúc ${ps[0].p.starts_at}` }
  if (i < 0) return { kind: 'out', text: 'Đã hết giờ học hôm nay' }
  if (ps[i].p.session !== ps[i - 1].p.session) return { kind: 'out', text: `Nghỉ trưa, buổi chiều vào lúc ${ps[i].p.starts_at}` }
  return { kind: 'break', after: ps[i - 1].p.period, next: ps[i].p, left: ps[i].a - m }
}
