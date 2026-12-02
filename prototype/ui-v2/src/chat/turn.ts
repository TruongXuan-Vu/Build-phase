import type { SseEvent } from '../api/sse.ts'
import type { Card } from '../api/types.ts'

export interface Cite { id: string; source: string; title: string; text: string; verified: boolean; url?: string | null }
export interface Extras { cards: Card[]; citations: Cite[]; steps: string[]; note?: string }
export interface Turn extends Extras { user: string; status: string; text: string; startedAt: number; end?: 'done' | 'interrupt' | 'error' }

export const newTurn = (user: string, startedAt: number): Turn => ({ user, startedAt, status: 'Đang gửi', text: '', cards: [], citations: [], steps: [] })

export function applyEvent(t: Turn, { event, data }: SseEvent): Turn {
  switch (event) {
    case 'status': {
      const text = String(data.text ?? '')
      return { ...t, status: text, steps: data.step === true && t.steps.at(-1) !== text ? [...t.steps, text] : t.steps }
    }
    case 'token':
      return { ...t, text: t.text + String(data.text ?? '') }
    case 'card': {
      const raw = data.card as Card
      const card = raw.type === 'leave_draft' ? { ...raw, id: `${raw.id}/${t.startedAt}` } : raw
      return { ...t, cards: [...t.cards.filter((c) => c.id !== card.id), card] }
    }
    case 'done':
      return { ...t, end: 'done', text: String(data.response ?? t.text), citations: (data.citations as Cite[] | undefined) ?? [] }
    case 'interrupt':
      return { ...t, end: 'interrupt', text: String(data.question ?? '') }
    case 'error':
      return { ...t, end: 'error', note: String(data.message ?? 'Trợ lý tạm thời không trả lời được.') }
    default:
      return t
  }
}
