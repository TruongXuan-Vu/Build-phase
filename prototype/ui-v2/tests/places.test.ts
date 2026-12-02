import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { Card } from '../src/api/types.ts'
import { landing, placesOf } from '../src/chat/places.ts'
import type { View } from '../src/state/nav.ts'

const TEACHER: View[] = ['overview', 'timetable', 'mine', 'todo', 'history']
const HEAD: View[] = ['overview', 'timetable', 'leave', 'mine', 'todo', 'history', 'report']
const card = (type: Card['type'], id: string, status = 'assigned') => ({
  type, id: `case:${id}/${type}`, thread_id: `case:${id}`, case_id: id, blocks: [{ type: 'period_rows', rows: [{ status: { code: status } }] }], actions: [],
}) as unknown as Card
const at = (cards: Card[], pages: View[]) => placesOf(cards, pages).map((p) => [p.view, p.id])

test('một phân công dạy thay: mở thẳng thẻ đó ở Việc cần trả lời', () => {
  const places = placesOf([card('assigned_to_me', 'a')], TEACHER)
  assert.deepEqual(landing(places), { view: 'todo', id: 'a' })
})

test('nhiều phân công: mở trang, không chọn sẵn thẻ nào', () => {
  const places = placesOf(['a', 'b', 'c', 'd'].map((x) => card('assigned_to_me', x)), TEACHER)
  assert.equal(places.length, 4)
  assert.deepEqual(landing(places), { view: 'todo', id: undefined })
})

test('kết quả thuộc nhiều trang: không tự chuyển trang', () => {
  assert.equal(landing(placesOf([card('own_request', 'a'), card('assigned_to_me', 'b')], TEACHER)), null)
  assert.equal(landing([]), null)
})

test('nhiều thẻ của một đơn chỉ là một chỗ để mở', () => {
  assert.deepEqual(at([card('pending_approval', 'a'), card('period_plan', 'a')], HEAD), [['leave', 'case:a']])
})

test('tổ trưởng: tiết mình dạy thay về Việc cần trả lời, đơn trong tổ về Đơn trong tổ', () => {
  assert.deepEqual(at([card('assigned_to_me', 'a')], HEAD), [['todo', 'a']])
  assert.deepEqual(at([card('pending_approval', 'a'), card('pending_approval', 'b')], HEAD), [['leave', 'case:a'], ['leave', 'case:b']])
})

test('tiết đã dạy xong không còn ở Việc cần trả lời: mở Lịch sử', () => {
  assert.deepEqual(at([card('assigned_to_me', 'a', 'done')], TEACHER), [['history', 'case:a']])
})
