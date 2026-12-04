import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { SseEvent } from '../src/api/sse.ts'
import { paced } from '../src/chat/pace.ts'
import { applyEvent, newTurn } from '../src/chat/turn.ts'

const LONG = 'Nghỉ ốm cần kèm giấy tờ.\n\n- Nội trú: giấy ra viện.  Ngoại trú: giấy chứng nhận nghỉ việc. '.repeat(8)
async function* from(events: SseEvent[]) { yield* events }
async function run(events: SseEvent[], smooth = true, signal = new AbortController().signal) {
  const waits: number[] = [], seen: SseEvent[] = []
  for await (const e of paced(from(events), { signal, smooth: () => smooth, wait: async (ms) => { waits.push(ms) } })) seen.push(e)
  return { waits, seen, total: waits.reduce((a, b) => a + b, 0) }
}
const token = (text: string): SseEvent => ({ event: 'token', data: { text } })
const done: SseEvent = { event: 'done', data: { response: LONG } }

test('một cục chữ lớn hiện dần nhiều bước, không mất hay đổi chữ nào, và xong trước khi kết thúc lượt', async () => {
  const { seen, total } = await run([token(LONG), done])
  const steps = seen.filter((e) => e.event === 'token')
  assert.ok(steps.length > 20, `chỉ có ${steps.length} bước`)
  assert.equal(steps.reduce((t, e) => applyEvent(t, e), newTurn('?', 0)).text, LONG)
  assert.equal(seen.at(-1), done)
  assert.ok(total > 300 && total <= 800, `mất ${total} ms`)
})

test('mô hình vốn gửi mẩu nhỏ thì không bị làm chậm', async () => {
  const { waits, seen } = await run([token('Nghỉ ốm '), token('cần giấy'), done])
  assert.deepEqual([waits.length, seen.length], [0, 3])
})

test('tab đang ẩn hoặc người dùng giảm chuyển động thì chữ hiện ngay', async () => {
  const { waits, seen } = await run([token(LONG), done], false)
  assert.deepEqual([waits.length, seen.length], [0, 2])
})

test('bấm dừng giữa cục chữ thì ngừng ngay', async () => {
  const ctl = new AbortController(), seen: SseEvent[] = []
  await assert.rejects(async () => {
    for await (const e of paced(from([token(LONG), done]), { signal: ctl.signal, smooth: () => true, wait: async () => {} })) { seen.push(e); if (seen.length === 3) ctl.abort() }
  })
  assert.equal(seen.length, 3)
})
