// Bộ lập phương án TẤT ĐỊNH chạy trên dữ liệu thời khóa biểu (không có LLM). Giao diện chỉ kể lại những gì ở đây tính ra.
import { DAYS, T, cellOfClass, cellOfTeacher, fx, isAvailable, teacherCells, tLabel } from './school.ts'
import { DAY_NAMES, num1, periodLabel } from './dates.ts'
import { SUBJECTS } from './subjects.ts'
import type { Cell, Day, PlanKind, SubjectId } from './types.ts'

export interface Candidate {
  id: string
  score: number
  reasons: string[]
  warnings: string[]
}
export interface Plan {
  id: string
  kind: PlanKind
  title: string
  who: string // giáo viên chính của phương án
  reasons: string[]
  warnings: string[]
  effect: string // hệ quả một dòng
  swap?: { partner: string; day: Day; period: number; partnerSubject: SubjectId | null }
  makeup?: { day: Day; period: number; week?: number } | null // week: 1 = tuần nghỉ (mặc định), 2 = tuần sau
}
export interface PeriodPlan {
  key: string
  cell: Cell
  plans: Plan[]
  candidates: Candidate[]
  recommended: PlanKind
}

export const pkey = (c: { class: string; day: number; period: number }) => `${c.class}|${c.day}|${c.period}`

function lessonCount(t: string, day: number) {
  return teacherCells(t, day as Day).filter((c) => c.kind === 'lesson').length
}

export function scoreCandidates(cell: Cell, absent: string, load: Map<string, number>): Candidate[] {
  const a = T.get(absent)!
  const out: Candidate[] = []
  const classTeachers = new Set(fx.cells.filter((c) => c.class === cell.class && c.kind === 'lesson').flatMap((c) => c.teachers))
  for (const t of fx.teachers) {
    if (t.id === absent || !t.inTimetable) continue
    if (cellOfTeacher(t.id, cell.day, cell.period)) continue // đang có tiết
    if (!isAvailable(t, cell.day, cell.period)) continue
    const reasons = ['Trống tiết này']
    const warnings: string[] = []
    let score = 10
    const co = cell.teachers.includes(t.id)
    if (cell.subject && t.subjects.includes(cell.subject)) {
      score += 40
      reasons.push(`Đúng chuyên môn ${SUBJECTS[cell.subject].name}`)
    } else if (t.dept && t.dept === a.dept) {
      score += 25
      reasons.push('Cùng tổ chuyên môn')
    }
    if (classTeachers.has(t.id)) {
      score += 12
      reasons.push(`Đã dạy lớp ${cell.class}`)
    }
    const l = t.total + (load.get(t.id) ?? 0)
    if (!t.inAssignment) {
      score -= 15
      warnings.push('Chưa khớp bảng phân công, chưa rõ số tiết')
    } else if (l >= 19) {
      score -= 30
      warnings.push(`Đã ${num1(l)}/19 tiết, vượt định mức`)
    } else {
      if (l + 1 >= 19) warnings.push('Nhận thêm tiết này là đủ 19/19 tiết, các tiết sau sẽ vượt định mức')
      score += Math.round((19 - l) * 1.2)
      reasons.push(`Đang ${num1(l)}/19 tiết`)
    }
    if (t.campus !== a.campus) {
      score -= 20
      warnings.push('Ở cơ sở khác, cần thời gian di chuyển')
    } else reasons.push('Cùng cơ sở')
    if (t.availability) reasons.push('Có trong khung giờ giáo viên dùng chung')
    const more = lessonCount(t.id, cell.day)
    if (more >= 5) {
      score -= 8
      warnings.push(`Hôm đó đã dạy ${more} tiết`)
    }
    if (co) score += 0
    out.push({ id: t.id, score, reasons, warnings })
  }
  return out.sort((x, y) => y.score - x.score || x.id.localeCompare(y.id))
}

function findSwap(cell: Cell, absent: string, used: Set<string>, reserved: Set<string>): Plan['swap'] | null {
  let best: { partner: string; day: Day; period: number; partnerSubject: SubjectId | null; score: number } | null = null
  for (const c of fx.cells) {
    if (c.class !== cell.class || c.kind !== 'lesson' || c.day === cell.day) continue
    if (c.teachers.length !== 1 || c.teachers[0] === absent) continue
    const b = c.teachers[0]
    if (used.has(b)) continue
    const bt = T.get(b)!
    if (cellOfTeacher(b, cell.day, cell.period) || !isAvailable(bt, cell.day, cell.period)) continue // B phải trống ở tiết vắng
    if (cellOfTeacher(absent, c.day, c.period) || reserved.has(`${c.day}|${c.period}`)) continue // A phải trống ở tiết của B (và chưa dành cho tiết khác)
    if (!isAvailable(T.get(absent)!, c.day, c.period)) continue
    const sameSession = (c.period <= 5) === (cell.period <= 5)
    let score = 30 - Math.abs(c.day - cell.day) * 2 + (sameSession ? 8 : 0)
    if (c.subject && cell.subject && c.subject === cell.subject) score += 15 // cùng môn: đổi cho nhau không lệch môn
    if (bt.campus !== T.get(absent)!.campus) score -= 25
    if (lessonCount(absent, c.day) >= 5) score -= 10
    if (!best || score > best.score) best = { partner: b, day: c.day, period: c.period, partnerSubject: c.subject, score }
  }
  return best ? { partner: best.partner, day: best.day, period: best.period, partnerSubject: best.partnerSubject } : null
}

/** Dạy bù chỉ SAU ngày nghỉ (cùng quy tắc với makeupOptions); nghỉ thứ Sáu thì để tuần sau. */
function findMakeup(cell: Cell, absent: string, reserved: Set<string>): { day: Day; period: number } | null {
  for (const d of DAYS.filter((x) => x > cell.day)) {
    for (const p of [2, 3, 4, 5, 1, 6, 7, 8]) {
      if (p === 1 && d === 1) continue
      if (cellOfClass(cell.class, d, p)) continue // lớp đã có tiết/hoạt động
      if (cellOfTeacher(absent, d, p) || reserved.has(`${d}|${p}`)) continue
      return { day: d, period: p }
    }
  }
  return null
}

const dayLabel = (d: number, p: number) => `${DAY_NAMES[d]} ${periodLabel(p).toLowerCase()}`

export function buildPackage(absent: string, day: Day): PeriodPlan[] {
  const a = T.get(absent)!
  const load = new Map<string, number>()
  const usedPartners = new Set<string>()
  const reserved = new Set<string>() // tiết trống của người nghỉ đã dành cho một phương án (đổi/dạy bù) để các phương án không đè nhau
  const cells = teacherCells(absent, day).filter((c) => c.kind === 'lesson' && c.subject !== 'shdc').sort((x, y) => x.period - y.period)
  const out: PeriodPlan[] = []
  for (const cell of cells) {
    const candidates = scoreCandidates(cell, absent, load)
    const top = candidates[0]
    const plans: Plan[] = []
    const co = cell.teachers.find((t) => t !== absent)
    if (co) {
      plans.push({
        id: 'co', kind: 'sub', who: co, title: `${tLabel(co)} dạy tiếp một mình`,
        reasons: ['Đang đứng lớp cùng ô với ' + tLabel(absent), 'Không cần thêm người'], warnings: [], effect: 'Không phát sinh thêm tiết dạy thay',
      })
    } else if (top) {
      plans.push({
        id: 'sub', kind: 'sub', who: top.id, title: `${tLabel(top.id)} dạy thay`, reasons: top.reasons.slice(0, 4), warnings: top.warnings,
        effect: `${tLabel(top.id)} thêm 1 tiết`,
      })
    }
    const sw = findSwap(cell, absent, usedPartners, reserved)
    if (sw) { usedPartners.add(sw.partner); reserved.add(`${sw.day}|${sw.period}`) }
    if (sw) {
      const bt = T.get(sw.partner)!
      plans.push({
        id: 'swap', kind: 'swap', who: sw.partner, swap: sw, title: `Đổi tiết với ${tLabel(sw.partner)}`,
        reasons: [`${tLabel(sw.partner)} trống ${dayLabel(cell.day, cell.period)}`, `${tLabel(absent)} trống ${dayLabel(sw.day, sw.period)}`, `Cùng dạy lớp ${cell.class}`, 'Lớp không mất tiết, không thêm tiết cho ai'],
        warnings: bt.campus !== a.campus ? ['Ở cơ sở khác'] : [],
        effect: `Tiết của ${tLabel(absent)} chuyển sang ${dayLabel(sw.day, sw.period)}`,
      })
    }
    const mk = findMakeup(cell, absent, reserved)
    if (mk) reserved.add(`${mk.day}|${mk.period}`)
    const sup = candidates.find((c) => c.id !== top?.id) ?? top
    plans.push({
      id: 'makeup', kind: 'makeup', who: sup?.id ?? '', makeup: mk, title: mk ? `Tự học có người coi, dạy bù ${dayLabel(mk.day, mk.period)}` : 'Tự học có người coi, dạy bù sau',
      reasons: [sup ? `${tLabel(sup.id)} trống tiết này, coi lớp` : 'Chưa có người coi lớp', mk ? `Lớp ${cell.class} và ${tLabel(absent)} cùng trống ${dayLabel(mk.day, mk.period)}` : 'Chưa tìm được tiết trống chung trong tuần'],
      warnings: mk ? [] : ['Cần xếp dạy bù ở tuần sau'], effect: mk ? 'Học sinh học bù, không mất tiết' : 'Tiết dạy bù chưa có lịch',
    })
    let recommended: PlanKind = 'makeup'
    if (co) recommended = 'sub'
    else if (top && cell.subject && T.get(top.id)!.subjects.includes(cell.subject) && !top.warnings.filter((w) => !w.startsWith('Nhận thêm')).length) recommended = 'sub'
    else if (sw) recommended = 'swap'
    else if (top) recommended = 'sub'
    const picked = plans.find((p) => p.kind === recommended)
    if (picked?.kind === 'sub' && picked.who) load.set(picked.who, (load.get(picked.who) ?? 0) + 1)
    out.push({ key: pkey(cell), cell, plans, candidates: candidates.slice(0, 8), recommended })
  }
  return out
}

/** Chuỗi tóm tắt kết quả của một lựa chọn (hiện trên ô ma). */
export function planCellText(p: Plan): string {
  if (p.kind === 'swap') return `Đổi tiết · ${tLabel(p.who)}`
  if (p.kind === 'makeup') return 'Tự học · dạy bù'
  return `${tLabel(p.who)} thay`
}
