import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { api } from '../api/client.ts'
import { apiQuery, queryClient, refetchAll, useApi } from '../api/queries.ts'
import type { Card, Message } from '../api/types.ts'
import { messageOf, useWrite } from '../cards/useWrite'
import { useMe } from '../state/session'
import { useViewing } from '../state/viewing'
import { applyEvent, newTurn, type Extras, type Turn } from './turn'

const conversation = apiQuery('/api/v1/assistant/conversation')
const DROPPED = 'Mất kết nối giữa chừng nên chưa có câu trả lời.'

function useChatState() {
  const me = useMe()
  const viewing = useViewing()
  const q = useApi('/api/v1/assistant/conversation')
  const { busy: resuming, write } = useWrite()
  const storeKey = `ui-v2.chat.${me.id}`
  const [extras, setExtras] = useState<Record<string, Extras>>(() => JSON.parse(sessionStorage.getItem(storeKey) ?? '{}'))
  const [turn, setTurn] = useState<Turn | null>(null)
  const [before, setBefore] = useState<Message[]>([])
  const abort = useRef<AbortController | null>(null)
  useEffect(() => sessionStorage.setItem(storeKey, JSON.stringify(extras)), [extras, storeKey])
  useEffect(() => () => abort.current?.abort(), [])

  const send = async (text: string) => {
    const ctl = new AbortController()
    abort.current = ctl
    setBefore(q.data?.messages ?? [])
    let t = newTurn(text, Date.now())
    setTurn(t)
    try {
      for await (const evt of await api.stream('/api/v1/chat/stream', { message: text, viewing_thread_id: viewing?.threadId ?? null }, ctl.signal)) {
        t = applyEvent(t, evt)
        setTurn(t)
      }
      if (!t.end) t = { ...t, end: 'error', note: DROPPED }
    } catch (e) {
      t = { ...t, end: 'error', note: ctl.signal.aborted ? 'Bạn đã dừng câu trả lời này.' : messageOf(e) }
    }
    if (abort.current !== ctl) return
    setTurn(t)
    await refetchAll()
    const fresh = queryClient.getQueryData(conversation.queryKey)
    const target = fresh?.messages.findLast((m) => m.role === (t.end === 'error' ? 'user' : 'assistant'))
    if (target) {
      const { cards, citations, steps, note } = t
      setExtras((x) => ({ ...x, [target.id]: { cards, citations, steps, note } }))
    }
    setTurn(null)
  }
  const stop = () => abort.current?.abort()

  const answer = (resume: 'approve' | 'reject') =>
    write(() => api.post('/api/v1/chat/resume', { json: { session_id: q.data!.session_id, resume } }), null)

  const replaceCard = async (messageId: string, card: Card, caseId: string) => {
    const t = await api.get('/api/v1/threads/{thread_id}', { path: { thread_id: `case:${caseId}` } })
    setExtras((x) => ({ ...x, [messageId]: { ...x[messageId], cards: x[messageId].cards.flatMap((c) => (c.id === card.id ? t.cards : [c])) } }))
  }

  return { q, messages: turn ? before : (q.data?.messages ?? []), pending: turn ? null : (q.data?.pending ?? null), extras, turn, send, stop, answer, resuming, replaceCard }
}

const Ctx = createContext<ReturnType<typeof useChatState> | null>(null)
export const ChatProvider = ({ children }: { children: ReactNode }) => <Ctx.Provider value={useChatState()}>{children}</Ctx.Provider>
export function useChat() {
  const c = useContext(Ctx)
  if (!c) throw new Error('useChat cần ChatProvider')
  return c
}
