export type Day = 1 | 2 | 3 | 4 | 5
export type SubjectId = 'toan' | 'van' | 'anh' | 'khtn' | 'sudia' | 'gdcd' | 'gdtc' | 'nt' | 'cn' | 'tin' | 'hdtn' | 'shdc' | 'ndgd'
export type CellKind = 'lesson' | 'selfstudy' | 'review' | 'sinh_hoat' | 'other'

export interface Cell {
  class: string
  day: Day
  period: number
  subject: SubjectId | null
  teachers: string[]
  kind: CellKind
}
export interface Teacher {
  id: string
  name: string
  alias: string
  female: boolean
  subjects: SubjectId[]
  mainSubject: SubjectId | null
  dept: string | null
  homeroom: string | null
  teaching: number
  duty: number
  total: number
  over: number
  inAssignment: boolean
  inTimetable: boolean
  availability: { morning: number[]; afternoon: number[]; inferred?: boolean } | null
  lessons: number
  campus: 'main' | 'branch'
}
export interface Fixture {
  school: { name: string; note: string }
  classes: string[]
  teachers: Teacher[]
  cells: Cell[]
  review: {
    aliasQuestions: { alias: string; classes: string[]; candidates: string[]; lessons: number }[]
    unmatched: { person: string; classes: string[]; lessons: number }[]
    diff: {
      changed: { teacher: string; totalFrom: number; totalTo: number; teachingFrom: number; teachingTo: number }[]
      addedCount: number
      removedCount: number
      removedTeachers: string[]
    }
    homonymSplits: number
  }
  stats: { cells: number; lessons: number }
}
export type Role = 'teacher' | 'head' | 'vice' | 'principal' | 'admin' // "được phân công dạy thay" là tình huống của giáo viên, không phải vai riêng
export type PlanKind = 'sub' | 'swap' | 'makeup'

/** Ban Giám hiệu: Hiệu trưởng và Phó hiệu trưởng đều duyệt đơn nghỉ (không có ủy quyền duyệt). */
export const isBGH = (r: Role) => r === 'vice' || r === 'principal'
