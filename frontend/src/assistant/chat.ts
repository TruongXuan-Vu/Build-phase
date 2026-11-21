// Trạng thái một cuộc trò chuyện với Trợ lý và cách áp từng sự kiện stream vào đó (docs/card-schema.md mục 7).
// Hàm thuần để test được không cần giao diện.

import type { Card, StreamCitation } from '../cards/types.ts'
import type { SseEvent } from '../lib/sse.ts'

export interface ChatMessage {
  id: string
  from: 'me' | 'ai' | 'sys'
  text: string
  at: string // ISO
  /** Đang chạy: nhãn hiện tại ("Đang hiểu câu hỏi", hoặc bước vừa làm). */
  status?: string
  /** Các việc đã làm (sự kiện status có `step: true`): việc + kết quả bằng tiếng Việt, không có tên công cụ. */
  steps?: string[]
  cards?: Card[]
  citations?: StreamCitation[]
  /** Lỗi giữa chừng: thông báo chung của server. */
  error?: string
  /** Trợ lý chờ người xác nhận một hành động (khung HITL). */
  interrupt?: { question: string; action: string }
}

export interface Conversation {
  sessionId: string | null
  messages: ChatMessage[]
  busy: boolean
}

export const EMPTY: Conversation = { sessionId: null, messages: [], busy: false }

let seq = 0
export function newId(): string {
  seq += 1
  return `m${Date.now().toString(36)}${seq}`
}

/** Áp một sự kiện vào tin nhắn trợ lý đang chạy (id = `aiId`). Trả { conversation, llmDown? }. */
export function applyEvent(conv: Conversation, aiId: string, evt: SseEvent): { conv: Conversation; llmDown?: boolean } {
  const patch = (fn: (m: ChatMessage) => ChatMessage, extra: Partial<Conversation> = {}) => ({
    ...conv,
    ...extra,
    messages: conv.messages.map((m) => (m.id === aiId ? fn(m) : m)),
  })
  const d = (evt.data ?? {}) as Record<string, unknown>
  switch (evt.event) {
    case 'meta':
      return { conv: { ...conv, sessionId: typeof d.session_id === 'string' ? d.session_id : conv.sessionId } }
    case 'status': {
      // `step: true` = một việc đã làm, có kết quả ("Xem đơn chờ bạn duyệt: ..."): giữ vào danh sách bước.
      // Không có `step` = nhãn tạm ("Đang hiểu câu hỏi"): chỉ hiện khi đang chạy, không thành bước.
      const text = String(d.text ?? '')
      const isStep = d.step === true
      return {
        conv: patch((m) => ({
          ...m,
          status: text,
          steps: isStep && m.steps?.at(-1) !== text ? [...(m.steps ?? []), text] : m.steps,
        })),
      }
    }
    case 'token':
      return { conv: patch((m) => ({ ...m, text: m.text + String(d.text ?? '') })) }
    case 'card': {
      const card = d.card as Card | undefined
      if (!card) return { conv }
      return {
        conv: patch((m) => ({ ...m, cards: [...(m.cards ?? []).filter((c) => c.id !== card.id), card] })),
      }
    }
    case 'done':
      return {
        conv: patch(
          (m) => ({
            ...m,
            status: undefined,
            // chữ đã stream (token) chỉ là bản nháp: thay bằng câu trả lời đã qua bước kiểm tra của server
            text: String(d.response ?? m.text),
            citations: Array.isArray(d.citations) ? (d.citations as StreamCitation[]) : [],
          }),
          { busy: false },
        ),
        llmDown: false,
      }
    case 'interrupt':
      return {
        conv: patch(
          (m) => ({
            ...m,
            status: undefined,
            interrupt: { question: String(d.question ?? ''), action: String(d.action ?? '') },
          }),
          { busy: false },
        ),
      }
    case 'error':
      return {
        conv: patch((m) => ({ ...m, status: undefined, error: String(d.message ?? 'Trợ lý tạm thời không trả lời được.') }), {
          busy: false,
        }),
        llmDown: true,
      }
    default:
      return { conv }
  }
}

/** Sự kiện này bật (error) hay tắt (done) banner "Trợ lý tạm thời không trả lời được"; sự kiện khác không đổi. */
export function llmDownAfter(evt: SseEvent): boolean | undefined {
  return applyEvent(EMPTY, '', evt).llmDown
}

/** Gợi ý câu hỏi theo vai trò: chỉ những việc Trợ lý làm được (đọc, tra quy chế, soạn nháp). */
export function chipsFor(role: string): string[] {
  if (role === 'teacher' || role === 'dept_head' || role === 'bgh') {
    const base = ['Xin nghỉ ốm ngày mai vì sốt', 'Đơn của tôi đã duyệt chưa?', 'Tuần này tôi dạy thay tiết nào?']
    return role === 'teacher' ? [...base, 'Nghỉ ốm cần giấy tờ gì?'] : [...base, 'Ai điều phối người dạy thay?']
  }
  return ['Ai duyệt đơn nghỉ?', 'Ai điều phối người dạy thay?', 'Nghỉ ốm cần giấy tờ gì?']
}
