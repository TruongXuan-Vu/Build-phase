// Điền body của nút theo docs/card-schema.md mục 4.1 và 4.2. Hàm thuần, không suy quyền: chỉ dùng cái server trả về.

import type { ActionInput, CardAction, PeriodRow } from './types.ts'

export type InputValue = string | string[]
export type InputValues = Record<string, InputValue>

const PLACEHOLDER = /^\{\{(\w+)\}\}$/

function isEmpty(v: InputValue | undefined): boolean {
  return v === undefined || (Array.isArray(v) ? v.length === 0 : v.trim() === '')
}

/** Giá trị ban đầu của từng input: `default` của server (period_selection là mảng period_id tường minh). */
export function initialValues(inputs: ActionInput[]): InputValues {
  const out: InputValues = {}
  for (const i of inputs) {
    if (i.kind === 'period_selection') out[i.name] = Array.isArray(i.default) ? i.default.map(String) : []
    else out[i.name] = i.default === null || i.default === undefined ? '' : String(i.default)
  }
  return out
}

/** Tên các input bắt buộc còn trống (để khóa nút gửi và báo người dùng). */
export function missingInputs(inputs: ActionInput[], values: InputValues): ActionInput[] {
  return inputs.filter((i) => i.required && isEmpty(values[i.name]))
}

/**
 * Thay chuỗi đúng bằng "{{tên}}" bằng giá trị input; input KHÔNG bắt buộc để trống thì bỏ hẳn khóa. Mọi giá trị khác
 * (số, chuỗi thường, mảng, đối tượng, `version`) gửi nguyên văn. Chỉ thay ở cấp đầu của body (đúng như builder sinh).
 */
export function fillBody(action: CardAction, values: InputValues): Record<string, unknown> | null {
  if (!action.body_template) return null
  const byName = new Map(action.inputs.map((i) => [i.name, i]))
  const out: Record<string, unknown> = {}
  for (const [key, raw] of Object.entries(action.body_template)) {
    const m = typeof raw === 'string' ? PLACEHOLDER.exec(raw) : null
    if (!m) {
      out[key] = raw
      continue
    }
    const name = m[1]
    const v = values[name]
    if (isEmpty(v)) {
      if (byName.get(name)?.required) out[key] = v ?? ''
      continue // tùy chọn mà trống: bỏ khóa
    }
    out[key] = v
  }
  return out
}

/** Lựa chọn của người điều phối cho một dòng period_plan: người thay (id) hoặc dạy bù (kèm ngày, có thể trống). */
export type RowChoice = { kind: 'teacher'; teacherId: string } | { kind: 'makeup'; date: string }

interface Assignment {
  period_id: string
  teacher_id?: string
  makeup_date?: string | null
  [k: string]: unknown
}

/** Lựa chọn hiện tại của một dòng theo `assignments` của nút assign_plan (không có mục = chưa chọn). */
export function choiceFromAssignments(assignments: Assignment[], periodId: string): RowChoice | null {
  const a = assignments.find((x) => x.period_id === periodId)
  if (!a) return null
  if (a.teacher_id) return { kind: 'teacher', teacherId: a.teacher_id }
  return { kind: 'makeup', date: a.makeup_date ?? '' }
}

/**
 * Áp các dòng đã sửa vào `body_template.assignments` của assign_plan (mục 4.2): đổi người thì thay teacher_id của mục
 * có period_id đó; chọn dạy bù thì thay cả mục bằng {period_id, makeup_date?}; dòng chưa có mục thì thêm vào.
 */
export function applyPlanEdits(action: CardAction, edits: Record<string, RowChoice>): CardAction {
  const tpl = action.body_template ?? {}
  const current = Array.isArray(tpl.assignments) ? (tpl.assignments as Assignment[]) : []
  const next: Assignment[] = current.map((a) => ({ ...a }))
  for (const [periodId, choice] of Object.entries(edits)) {
    const item: Assignment =
      choice.kind === 'teacher'
        ? { period_id: periodId, teacher_id: choice.teacherId }
        : choice.date
          ? { period_id: periodId, makeup_date: choice.date }
          : { period_id: periodId }
    const i = next.findIndex((a) => a.period_id === periodId)
    if (i >= 0) next[i] = item
    else next.push(item)
  }
  return { ...action, body_template: { ...tpl, assignments: next } }
}

/** Người chọn được cho một dòng: người đang dạy, người được đề xuất, rồi dự phòng (không trùng). */
export function rowCandidates(row: PeriodRow): { id: string; name: string; reason: string }[] {
  const out: { id: string; name: string; reason: string }[] = []
  const add = (id: string, name: string, reason: string) => {
    if (!out.some((x) => x.id === id)) out.push({ id, name, reason })
  }
  if (row.proposal?.teacher) add(row.proposal.teacher.id, row.proposal.teacher.name, row.proposal.reason)
  for (const f of row.proposal?.fallbacks ?? []) add(f.teacher.id, f.teacher.name, f.reason)
  if (row.current_teacher) add(row.current_teacher.id, row.current_teacher.name, 'Đang được bố trí')
  return out
}
