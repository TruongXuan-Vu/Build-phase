import { describe, expect, it } from 'vitest'
import { parseBlock, readSse } from './sse.ts'

function streamOf(chunks: string[]): ReadableStream<Uint8Array> {
  const enc = new TextEncoder()
  return new ReadableStream({
    start(c) {
      for (const ch of chunks) c.enqueue(enc.encode(ch))
      c.close()
    },
  })
}

describe('SSE', () => {
  it('tách event và data JSON, bỏ dòng chú thích', () => {
    expect(parseBlock(': keep-alive\nevent: card\ndata: {"a":1}')).toEqual({ event: 'card', data: { a: 1 } })
    expect(parseBlock(': keep-alive')).toBeNull()
    expect(parseBlock('data: chữ thường')).toEqual({ event: 'message', data: 'chữ thường' })
  })

  it('ghép khối bị cắt giữa hai lần đọc, chấp nhận CRLF', async () => {
    const out = []
    for await (const e of readSse(streamOf(['event: card\r\nda', 'ta: {"x":"Tiết 3"}\r\n\r\nevent: done\n', 'data: {}\n\n'])))
      out.push(e)
    expect(out).toEqual([
      { event: 'card', data: { x: 'Tiết 3' } },
      { event: 'done', data: {} },
    ])
  })
})
