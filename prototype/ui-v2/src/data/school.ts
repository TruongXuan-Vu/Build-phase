import raw from './school.json' with { type: 'json' }
import type { Cell, Day, Fixture, Teacher } from './types.ts'

export const fx = raw as unknown as Fixture
export const teachers = fx.teachers
export const classes = fx.classes
export const T = new Map<string, Teacher>(teachers.map((t) => [t.id, t]))
export const teacherName = (id: string) => T.get(id)?.name ?? id
export const title = (t: Teacher) => (t.female ? 'Cô' : 'Thầy')
/** Đánh dấu trong picks: tiết đã qua, lớp tự học, cần dạy bù (không có người dạy thay). */
export const SELF = 'tuhoc'
export const tLabel = (id: string) => {
  if (id === SELF) return 'Lớp tự học'
  const t = T.get(id)
  return t ? `${title(t)} ${t.alias}` : id
}
export const key = (cls: string, day: number, period: number) => `${cls}|${day}|${period}`
export const slotKey = (day: number, period: number) => `${day}|${period}`

const byClass = new Map<string, Cell>()
const byTeacher = new Map<string, Cell>() // `${teacher}|${day}|${period}`
for (const c of fx.cells) {
  byClass.set(key(c.class, c.day, c.period), c)
  for (const t of c.teachers) byTeacher.set(`${t}|${c.day}|${c.period}`, c)
}
export const cellOfClass = (cls: string, day: number, period: number): Cell | undefined => {
  const c = byClass.get(key(cls, day, period))
  if (c) return c
  // Thứ Hai tiết 1: chào cờ cả trường (ô gộp trong file gốc)
  if (day === 1 && period === 1) return { class: cls, day: 1, period: 1, subject: null, teachers: [], kind: 'sinh_hoat' }
  return undefined
}
export const cellOfTeacher = (t: string, day: number, period: number) => byTeacher.get(`${t}|${day}|${period}`)
export const teacherCells = (t: string, day?: Day) => fx.cells.filter((c) => c.teachers.includes(t) && (day === undefined || c.day === day))
export const PERIODS = [1, 2, 3, 4, 5, 6, 7, 8]
export const DAYS: Day[] = [1, 2, 3, 4, 5]

export function isAvailable(t: Teacher, day: number, period: number): boolean {
  const a = t.availability
  if (!a) return true
  return (period <= 5 ? a.morning : a.afternoon).includes(day)
}
