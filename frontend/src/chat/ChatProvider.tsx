import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { api } from '../api/client.ts'
import { apiQuery, queryClient, refetchAll, useApi } from '../api/queries.ts'
import type { Card, Message } from '../api/types.ts'
import { messageOf, useWrite } from '../cards/useWrite'
import { useMe } from '../state/session'
import { go, navFor } from '../state/nav'
import { useViewing } from '../state/viewing'
import { paced } from './pace.ts'
import { landing, placesOf } from './places.ts'
import { applyEvent, newTurn, type Extras, type Turn } from './turn'

const conversation = apiQuery('/api/v1/assistant/conversation')
export interface Draft { card: Card; caseId?: string; dropped?: boolean }
const DROPPED = 'Mất kết nối giữa chừng nên chưa có câu trả lời.'

function useChatState() {
  const me = useMe()
  const viewing = useViewing()
  const q = useApi('/api/v1/assistant/conversation')
  const { busy: resuming, write } = useWrite()
  const storeKey = `ui-v2.chat.${me.id}`
  const [extras, setExtras] = useState<Record<string, Extras>>(() => JSON.parse(sessionStorage.getItem(storeKey) ?? '{}'))
  const draftKey = `ui-v2.draft.${me.id}`
  const [draft, setDraft] = useState<Draft | null>(() => JSON.parse(sessionStorage.getItem(draftKey) ?? 'null'))
  const [turn, setTurn] = useState<Turn | null>(null)
  const [before, setBefore] = useState<Message[]>([])
  const abort = useRef<AbortController | null>(null)
  useEffect(() => sessionStorage.setItem(storeKey, JSON.stringify(extras)), [extras, storeKey])
  useEffect(() => sessionStorage.setItem(draftKey, JSON.stringify(draft)), [draft, draftKey])
  useEffect(() => () => abort.current?.abort(), [])

  const send = async (text: string) => {
    const ctl = new AbortController()
    abort.current = ctl
    const from = location.hash
    setBefore(q.data?.messages ?? [])
    let t = newTurn(text, Date.now())
    setTurn(t)
    try {
      const events = await api.stream('/api/v1/chat/stream', { message: text, viewing_thread_id: viewing?.threadId ?? null }, ctl.signal)
      for await (const evt of paced(events, { signal: ctl.signal })) {
        t = applyEvent(t, evt)
        setTurn(t)
        const card = evt.event === 'card' ? t.cards.at(-1) : undefined
        if (card?.type === 'leave_draft') {
          setDraft({ card })
          go('mine')
        }
      }
      if (!t.end) t = { ...t, end: 'error', note: DROPPED }
      // Đang ở trang chat (điện thoại) thì ở lại đọc câu trả lời; chỉ bản nháp đơn mới đưa sang Đơn của tôi.
      const to = t.end === 'done' && location.hash === from && from !== '#/chat' ? landing(placesOf(t.cards, navFor(me.role).map((x) => x.v))) : null
      if (to) go(to.view, to.id)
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

  const settleDraft = (v: Pick<Draft, 'caseId' | 'dropped'>) => setDraft((d) => d && { ...d, ...v })

  return { q, messages: turn ? before : (q.data?.messages ?? []), pending: turn ? null : (q.data?.pending ?? null), extras, turn, send, stop, answer, resuming, draft, settleDraft }
}

const Ctx = createContext<ReturnType<typeof useChatState> | null>(null)
export const ChatProvider = ({ children }: { children: ReactNode }) => <Ctx.Provider value={useChatState()}>{children}</Ctx.Provider>
export function useChat() {
  const c = useContext(Ctx)
  if (!c) throw new Error('useChat cần ChatProvider')
  return c
}
