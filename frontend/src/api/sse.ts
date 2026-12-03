export interface SseEvent { event: string; data: Record<string, unknown> }

export function parseBlock(block: string): SseEvent | null {
  let event = 'message'
  const data: string[] = []
  for (const line of block.split('\n')) {
    if (!line || line.startsWith(':')) continue
    const i = line.indexOf(':')
    const field = i < 0 ? line : line.slice(0, i)
    const value = i < 0 ? '' : line.slice(i + 1).replace(/^ /, '')
    if (field === 'event') event = value
    else if (field === 'data') data.push(value)
  }
  if (!data.length) return null
  try {
    const parsed: unknown = JSON.parse(data.join('\n'))
    return { event, data: typeof parsed === 'object' && parsed !== null ? (parsed as Record<string, unknown>) : {} }
  } catch {
    return null
  }
}

export async function* readSse(body: ReadableStream<Uint8Array>): AsyncGenerator<SseEvent> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  try {
    for (;;) {
      const { value, done } = await reader.read()
      buffer = (buffer + decoder.decode(value, { stream: !done })).replace(/\r\n/g, '\n')
      const blocks = buffer.split('\n\n')
      buffer = done ? '' : blocks.pop()!
      for (const b of blocks) {
        const evt = parseBlock(b)
        if (evt) yield evt
      }
      if (done) return
    }
  } finally {
    await reader.cancel().catch(() => {})
  }
}
