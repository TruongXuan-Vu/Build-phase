import { buildPackage, scoreCandidates, type Candidate, type PeriodPlan } from './planner.ts'
import { T, fx, teacherCells, cellOfClass, cellOfTeacher, DAYS } from './school.ts'
import type { Cell, Day, Role } from './types.ts'

/** Người xin nghỉ trong kịch bản: giáo viên có đúng 4 tiết ngày thứ Ba. */
export const ABSENT = 'gv21'
export const LEAVE_DAY: Day = 2
export const LEAVE_WEEK = 1 // tuần 07/12–11/12/2026
export const LEAVE_TEXT = 'Em xin nghỉ thứ Ba tuần sau vì đi khám bệnh'
export const PACKAGE: PeriodPlan[] = buildPackage(ABSENT, LEAVE_DAY)

/** Giờ dạy bù giáo viên có thể gợi ý cho một tiết, dạng "tuần|ngày|tiết" (tuần 1 = tuần nghỉ, 2 = tuần sau đó).
 *  Chỉ SAU ngày nghỉ, lúc lớp và giáo viên cùng trống; tối đa 4 giờ mỗi tuần, gần ngày nghỉ trước.
 *  Tuần sau giả định dùng lại thời khóa biểu hiện tại (câu hỏi mở trong docs/ui-v2.md). */
export function makeupOptions(pp: PeriodPlan): string[] {
  const out: string[] = []
  for (const [week, days] of [[1, DAYS.filter((x) => x > pp.cell.day)], [2, DAYS]] as const) {
    let n = 0
    for (const d of days) {
      for (const p of [1, 2, 3, 4, 5, 6, 7, 8]) {
        if (n >= 4) break
        if (d === 1 && p === 1) continue // chào cờ
        if (cellOfClass(pp.cell.class, d, p) || cellOfTeacher(ABSENT, d, p)) continue
        out.push(`${week}|${d}|${p}`); n++
      }
    }
  }
  return out
}
export const parseSlot = (slot: string) => { const [week, day, period] = slot.split('|').map(Number); return { week, day: day as Day, period } }

/** Đơn cũ của người xin nghỉ: DỮ LIỆU MẪU để cover flow có nhiều hơn một thẻ (ghi rõ trên giao diện). */
export const PAST_LEAVES = [
  { id: 'old2', type: 'Nghỉ ốm', date: 'Thứ Hai 20/10/2026', periods: 3, reason: 'sốt', status: 'Đã xong', lines: ['3 tiết: 2 tiết có người dạy thay, 1 tiết đã dạy bù Thứ Năm 23/10/2026', 'Đã nộp giấy khám 21/10/2026'] },
  { id: 'old', type: 'Nghỉ việc riêng', date: 'Thứ Tư 25/11/2026', periods: 1, reason: 'việc gia đình', status: 'Đã xong', lines: ['1 tiết: đã dạy bù Thứ Sáu 27/11/2026'] },
] as const

// Người ngoài thời khóa biểu (đã đặt tên giả, không phải người thật)
export const STAFF = {
  vice: { name: 'Lục Bảo Quân', title: 'Phó hiệu trưởng', female: false },
  principal: { name: 'Tạ Minh Khuê', title: 'Hiệu trưởng', female: true },
  admin: { name: 'Khuất Kỳ Phụng', title: 'Văn phòng · quản trị dữ liệu', female: true },
}

export const HEAD = fx.teachers.find((t) => t.dept === 'Ngữ văn' && t.id !== ABSENT && t.inAssignment)!.id

/** Ca đang diễn ra hôm nay (thứ Tư 02/12/2026): một giáo viên nghỉ ốm đã được duyệt, 3 tiết, 2 đã chốt, 1 chưa. */
export const TODAY_ABSENT = (() => {
  const c = fx.teachers.filter((t) => t.id !== ABSENT && t.id !== HEAD && t.inAssignment).map((t) => ({ t, n: teacherCells(t.id, 3).filter((x) => x.kind === 'lesson').length }))
  return (c.find((x) => x.n === 3) ?? c.find((x) => x.n >= 3)!).t.id
})()
export const TODAY_PKG: PeriodPlan[] = buildPackage(TODAY_ABSENT, 3)
/** Yêu cầu dạy thay gửi tới CHÍNH giáo viên ở vai "Giáo viên": tổ trưởng phân công dạy thay một tiết cùng môn ngày mai (Thứ Năm 03/12/2026),
 *  lúc giáo viên trống. Được phân công dạy thay là việc phụ của mọi giáo viên, không phải một vai riêng. */
export const COVER_REQ = (() => {
  const A = T.get(ABSENT)!
  for (const t of fx.teachers) {
    if (t.id === ABSENT || t.id === HEAD || t.id === TODAY_ABSENT || t.dept !== A.dept) continue
    for (const c of teacherCells(t.id, 4)) {
      if (c.kind !== 'lesson' || c.teachers.length !== 1 || !c.subject || !A.subjects.includes(c.subject) || cellOfTeacher(ABSENT, 4, c.period)) continue
      return { from: t.id, cell: c, day: 4 as const, load: A.total }
    }
  }
  throw new Error('Không tìm được tiết để phân công dạy thay')
})()
export const TODAY_COMMITTED = new Set(TODAY_PKG.slice(0, 2).map((p) => p.key)) // tiết cuối chưa chốt

export const personOf = (role: Role): { id: string; name: string; title: string } => {
  if (role === 'teacher') return { id: ABSENT, name: T.get(ABSENT)!.name, title: 'Giáo viên' }
  if (role === 'head') return { id: HEAD, name: T.get(HEAD)!.name, title: 'Tổ trưởng chuyên môn Ngữ văn' }
  if (role === 'vice') return { id: 'vice', name: STAFF.vice.name, title: STAFF.vice.title }
  if (role === 'principal') return { id: 'principal', name: STAFF.principal.name, title: STAFF.principal.title }
  return { id: 'admin', name: STAFF.admin.name, title: STAFF.admin.title }
}
export const ROLE_LABEL: Record<Role, string> = {
  teacher: 'Giáo viên', head: 'Tổ trưởng chuyên môn', vice: 'Phó hiệu trưởng (duyệt)', principal: 'Hiệu trưởng (duyệt)', admin: 'Quản trị dữ liệu',
}

/** Tiết tổ trưởng cần chọn người (trang "Đơn trong tổ"): tiết hôm nay chưa chốt, và tiết dạy thay ngày mai nếu giáo viên được phân công từ chối. */
export interface OpenSlot { key: string; cell: Cell; absent: string; date: string; urgent: boolean; candidates: Candidate[] } // urgent: tiết hôm nay, nhận báo ngay; còn lại người được phân công có thể từ chối
export function openSlots(coverDeclined: boolean, noshow: Record<string, boolean> = {}): OpenSlot[] {
  const out: OpenSlot[] = TODAY_PKG.filter((p) => !TODAY_COMMITTED.has(p.key) || noshow[p.key]).map((p) => ({ key: p.key, cell: p.cell, absent: TODAY_ABSENT, date: 'hôm nay', urgent: true, candidates: p.candidates }))
  if (coverDeclined) {
    const c = COVER_REQ.cell
    out.push({ key: 'coverReq', cell: c, absent: COVER_REQ.from, date: 'ngày mai', urgent: false, candidates: scoreCandidates(c, COVER_REQ.from, new Map()).filter((x) => x.id !== ABSENT).slice(0, 8) })
  }
  return out
}
