import assert from 'node:assert/strict'
import { test } from 'node:test'
import { applyEvent, newTurn, type Turn } from '../src/chat/turn.ts'

const play = (...events: [string, Record<string, unknown>][]): Turn => events.reduce((t, [event, data]) => applyEvent(t, { event, data }), newTurn('hỏi', 0))

test('chữ đang gõ chỉ là bản nháp: câu trả lời cuối của máy chủ thay thế nó', () => {
  const t = play(['status', { text: 'Đang hiểu câu hỏi' }], ['status', { text: 'Tra quy chế: 2 đoạn', step: true }], ['status', { text: 'Tra quy chế: 2 đoạn', step: true }], ['token', { text: 'Tôi đã gửi' }], ['done', { response: 'Chưa gửi.', citations: [] }])
  assert.deepEqual([t.text, t.steps, t.end], ['Chưa gửi.', ['Tra quy chế: 2 đoạn'], 'done'])
})

test('cùng một thẻ gửi hai lần thì giữ bản mới', () => {
  const t = play(['card', { card: { id: 'a', version: 1 } }], ['card', { card: { id: 'a', version: 2 } }])
  assert.deepEqual(t.cards.map((c) => c.version), [2])
})
