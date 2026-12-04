import type { SseEvent } from '../api/sse.ts'

const TICK_MS = 24
const MAX_TICKS = 29
const SMALL_WORDS = 6

export interface Pace { signal: AbortSignal; smooth?: () => boolean; wait?: (ms: number) => Promise<void> }

const sleep = (ms: number) => new Promise<void>((done) => setTimeout(done, ms))
// Tab ẩn bị trình duyệt giãn setTimeout tới 1 giây một nhịp, nên ở đó chữ hiện ngay.
const watched = () => !document.hidden && !matchMedia('(prefers-reduced-motion: reduce)').matches

export async function* paced(events: AsyncIterable<SseEvent>, { signal, smooth = watched, wait = sleep }: Pace): AsyncGenerator<SseEvent> {
  for await (const evt of events) {
    const words = evt.event === 'token' ? (String(evt.data.text ?? '').match(/\s*\S+|\s+$/g) ?? []) : []
    if (words.length <= SMALL_WORDS) { yield evt; continue }
    const size = Math.ceil(words.length / MAX_TICKS)
    for (let i = 0; i < words.length; ) {
      signal.throwIfAborted()
      const next = smooth() ? i + size : words.length
      yield i === 0 && next >= words.length ? evt : { event: 'token', data: { text: words.slice(i, next).join('') } }
      i = next
      if (i < words.length) await wait(TICK_MS)
    }
  }
}
