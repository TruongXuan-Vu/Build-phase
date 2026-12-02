import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { CardAction } from '../src/api/types.ts'
import { fillBody, initialValues, missingInputs } from '../src/cards/fill.ts'

const action: CardAction = {
  id: 'resolve_replace', label: 'Đổi người', kind: 'primary', method: 'POST', path: '/api/v1/cases/c/exemption/resolve',
  body_template: { version: 3, option: 'replace', teacher_id: '{{teacher_id}}', note: '{{note}}', period_ids: '{{period_ids}}' },
  inputs: [
    { name: 'teacher_id', kind: 'teacher_picker', label: 'Người thay mới', required: true, default: 'u-2' },
    { name: 'note', kind: 'note', label: 'Lý do', required: false, default: null },
    { name: 'period_ids', kind: 'period_selection', label: 'Các tiết', required: true, default: ['p1', 'p2'] },
  ],
}

test('điền mẫu: giữ nguyên giá trị thường, bỏ khóa tùy chọn để trống, luôn gửi danh sách tiết', () => {
  const values = initialValues(action.inputs)
  assert.deepEqual(fillBody(action, values), { version: 3, option: 'replace', teacher_id: 'u-2', period_ids: ['p1', 'p2'] })
  assert.equal(fillBody(action, { ...values, note: 'đúng môn' })!.note, 'đúng môn')
})

test('thiếu mục bắt buộc thì chỉ ra mục đó', () => {
  assert.deepEqual(missingInputs(action.inputs, { teacher_id: ' ', note: '', period_ids: [] }).map((i) => i.name), ['teacher_id', 'period_ids'])
})

test('nút không có mẫu body thì không gửi body', () => {
  assert.equal(fillBody({ ...action, body_template: null }, {}), undefined)
})
