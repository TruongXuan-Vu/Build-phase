// Đọc text/event-stream từ fetch (POST nên không dùng được EventSource). Định dạng: docs/card-schema.md mục 7.

export interface SseEvent {
  event: string
  data: unknown
}

/** Tách một khối "event: x\ndata: {...}" thành sự kiện; dòng chú thích (": keep-alive") và khối rỗng bỏ qua. */
export function parseBlock(block: string): SseEvent | null {
  let event = 'message'
  const data: string[] = []
  for (const raw of block.split('\n')) {
    const line = raw.replace(/\r$/, '')
    if (!line || line.startsWith(':')) continue
    const i = line.indexOf(':')
    const field = i < 0 ? line : line.slice(0, i)
    const value = i < 0 ? '' : line.slice(i + 1).replace(/^ /, '')
    if (field === 'event') event = value
    else if (field === 'data') data.push(value)
  }
  if (data.length === 0) return null
  const text = data.join('\n')
  try {
    return { event, data: JSON.parse(text) }
  } catch {
    return { event, data: text }
  }
}

/** Phát lần lượt các sự kiện khi dữ liệu về (khối có thể bị cắt giữa chừng giữa hai lần đọc). */
export async function* readSse(body: ReadableStream<Uint8Array>): AsyncGenerator<SseEvent> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  try {
    for (;;) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n')
      let cut = buffer.indexOf('\n\n')
      while (cut >= 0) {
        const evt = parseBlock(buffer.slice(0, cut))
        buffer = buffer.slice(cut + 2)
        if (evt) yield evt
        cut = buffer.indexOf('\n\n')
      }
    }
    buffer += decoder.decode()
    const last = parseBlock(buffer)
    if (last) yield last
  } finally {
    reader.releaseLock()
  }
}
