import { describe, expect, it } from 'vitest'
import { applyPlanEdits, fillBody, initialValues, missingInputs, rowCandidates } from './fill.ts'
import { loadCardFixture } from './fixtures.ts'
import type { Card, CardAction, PeriodRowsBlock } from './types.ts'

function planCard(): Card {
  return loadCardFixture('period_plan_with_suggestions').cards.find((c) => c.type === 'period_plan')!
}
const action = (card: Card, id: string): CardAction => card.actions.find((a) => a.id === id)!

describe('điền body nút (card-schema mục 4.1)', () => {
  it('thay "{{tên}}", giữ version nguyên văn, input tùy chọn để trống thì bỏ khóa', () => {
    const a = action(planCard(), 'makeup_all')
    const v = initialValues(a.inputs)
    expect(fillBody(a, v)).toEqual({ version: 3 })
    expect(fillBody(a, { ...v, note: 'ôn tập', makeup_date: '2026-12-02' })).toEqual({
      version: 3,
      note: 'ôn tập',
      makeup_date: '2026-12-02',
    })
  })

  it('input bắt buộc còn trống thì báo thiếu', () => {
    const a = action(planCard(), 'assign_one')
    expect(missingInputs(a.inputs, initialValues(a.inputs)).map((i) => i.name)).toEqual(['teacher_id'])
    expect(fillBody(a, { teacher_id: 'u-x' })).toEqual({ version: 3, teacher_id: 'u-x' })
  })
})

describe('sửa từng tiết (mục 4.2)', () => {
  it('đổi người một dòng và chuyển một dòng sang dạy bù chỉ sửa đúng mục đó', () => {
    const edited = applyPlanEdits(action(planCard(), 'assign_plan'), {
      p2: { kind: 'makeup', date: '2026-12-03' },
      p3: { kind: 'teacher', teacherId: 'u-sub2' },
    })
    expect(edited.body_template).toEqual({
      version: 3,
      assignments: [
        { period_id: 'p1', teacher_id: 'u-sub1' },
        { period_id: 'p2', makeup_date: '2026-12-03' },
        { period_id: 'p3', teacher_id: 'u-sub2' },
      ],
    })
  })

  it('dạy bù chưa chọn ngày thì không gửi makeup_date; ứng viên không trùng', () => {
    const edited = applyPlanEdits(action(planCard(), 'assign_plan'), { p1: { kind: 'makeup', date: '' } })
    expect((edited.body_template?.assignments as unknown[])[0]).toEqual({ period_id: 'p1' })
    const rows = (planCard().blocks.find((b) => b.type === 'period_rows') as PeriodRowsBlock).rows
    const ids = rowCandidates(rows[0]).map((c) => c.id)
    expect(new Set(ids).size).toBe(ids.length)
    expect(ids[0]).toBe('u-sub1')
  })
})
