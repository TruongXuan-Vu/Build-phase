import { useState } from 'react'
import { api, ApiError } from '../api/client.ts'
import { refetchAll } from '../api/queries.ts'
import type { Card } from '../api/types.ts'
import { useNotify } from '../ui/Notice'

export type WriteResult<T> = { ok: true; data: T } | { ok: false; error: string; stale: boolean }

export const messageOf = (e: unknown) => (e instanceof Error ? e.message : String(e))

async function whoGotThere(card: Card | undefined): Promise<string> {
  if (!card?.case_id) return ''
  const fresh = await api.get('/api/v1/threads/{thread_id}', { path: { thread_id: card.thread_id } }).catch(() => null)
  const stamp = fresh?.cards.find((c) => c.id === card.id)?.stamp?.text
  return stamp && stamp !== card.stamp?.text ? ` ${stamp}.` : ''
}

export function useWrite() {
  const notify = useNotify()
  const [busy, setBusy] = useState(false)
  const write = async <T>(run: () => Promise<T>, done: string | null, card?: Card): Promise<WriteResult<T>> => {
    setBusy(true)
    try {
      const data = await run()
      await refetchAll()
      if (done) notify('ok', done)
      return { ok: true, data }
    } catch (e) {
      const stale = e instanceof ApiError && e.status === 409
      if (stale) {
        const who = await whoGotThere(card)
        await refetchAll()
        notify('bad', `${messageOf(e)}${who ? `.${who}` : ''}`)
      }
      return { ok: false, error: messageOf(e), stale }
    } finally {
      setBusy(false)
    }
  }
  return { busy, write }
}
