import assert from 'node:assert/strict'
import { test } from 'node:test'
import { readSse } from '../src/api/sse.ts'

test('ghép được sự kiện bị cắt giữa chừng, kể cả giữa một chữ có dấu, và bỏ qua dòng giữ kết nối', async () => {
  const bytes = new TextEncoder().encode(': keep-alive\n\nevent: token\ndata: {"text":"Chào bạn"}\n\nevent: done\ndata: {"response":"Đã xong"}\n\n')
  const body = new ReadableStream<Uint8Array>({
    start(c) {
      for (let i = 0; i < bytes.length; i += 3) c.enqueue(bytes.slice(i, i + 3))
      c.close()
    },
  })
  const got = []
  for await (const e of readSse(body)) got.push(e)
  assert.deepEqual(got, [{ event: 'token', data: { text: 'Chào bạn' } }, { event: 'done', data: { response: 'Đã xong' } }])
})
