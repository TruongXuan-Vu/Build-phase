import { Fragment, useEffect, useRef, useState, type ReactNode } from 'react'
import { useApi } from '../api/queries.ts'
import type { Card } from '../api/types.ts'
import { CardView, Citation } from '../cards/CardView'
import { messageOf } from '../cards/useWrite'
import { fmtDay } from '../data/dates'
import { go, navFor, type View } from '../state/nav'
import { usePeriodLabel, useSchool } from '../state/school'
import { useMe } from '../state/session'
import { useViewing } from '../state/viewing'
import { Icon } from '../ui/Icon'
import { Banner, Button } from '../ui/kit'
import { useChat } from './ChatProvider'
import { MemoryDialog } from './Memory'
import { placesOf, type Place } from './places.ts'
import type { Extras, Turn } from './turn'

const CHIPS: Record<string, string[]> = {
  teacher: ['Xin nghỉ ốm ngày mai vì sốt', 'Đơn của tôi đã duyệt chưa?', 'Tuần này tôi dạy thay tiết nào?'],
  dept_head: ['Hôm nay tổ tôi còn tiết nào chưa có người?', 'Ai trong tổ dạy thay nhiều nhất?', 'Xin nghỉ ốm ngày mai vì sốt'],
  bgh: ['Đơn nào đang chờ tôi duyệt?', 'Hôm nay có tiết nào chưa có người dạy?', 'Nghỉ ốm cần giấy tờ gì?'],
  principal: ['Đơn nào đang chờ tôi duyệt?', 'Hôm nay có tiết nào chưa có người dạy?', 'Nghỉ ốm cần giấy tờ gì?'],
  admin: ['Nghỉ ốm cần giấy tờ gì?', 'Ai duyệt đơn nghỉ?'],
}

const inline = (s: string): ReactNode[] => s.split(/\*\*(.+?)\*\*/g).map((x, i) => (i % 2 ? <b key={i}>{x}</b> : <Fragment key={i}>{x}</Fragment>))
const CITE_CODE = /\s*\[[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+\]/g
function Text({ text }: { text: string }) {
  return (
    <div className="space-y-1 break-words">
      {text.replace(CITE_CODE, '').split('\n').filter((l) => l.trim()).map((l, i) => {
        const li = /^\s*(?:[-*•]|\d+[.)])\s+(.*)$/.exec(l)
        return li ? <p key={i} className="flex gap-2 pl-1"><span aria-hidden="true">•</span><span>{inline(li[1])}</span></p> : <p key={i}>{inline(l.replace(/^#+\s*/, ''))}</p>
      })}
    </div>
  )
}

function Bubble({ mine, children }: { mine?: boolean; children: ReactNode }) {
  return <div className={`rise flex ${mine ? 'justify-end' : 'justify-start'}`}><div data-from={mine ? 'user' : 'assistant'} className={`max-w-[92%] rounded-2xl px-3.5 py-2.5 text-sm leading-relaxed ${mine ? 'bg-btn-primary text-white' : 'bg-white text-ink'}`}>{children}</div></div>
}

function Link({ icon, title, text, view = 'mine', to }: { icon: string; title: string; text: string; view?: View; to?: string }) {
  return (
    <button type="button" data-chat-link={to ?? view} onClick={() => go(view, to)} className="rise flex min-h-14 w-full max-w-[92%] items-center gap-3 rounded-2xl border border-line bg-white px-3.5 py-2 text-left hover:bg-neutral-bg">
      <Icon n={icon} /><span className="min-w-0 flex-1"><span className="block truncate text-sm font-semibold text-ink">{title}</span><span className="block truncate text-sm text-ink-2">{text}</span></span><Icon n="right" size={16} />
    </button>
  )
}

function DraftLink({ card }: { card: Card }) {
  const { draft } = useChat()
  if (draft?.card.id !== card.id) return <p className="px-1 text-sm text-ink-2">Bản nháp này đã được thay bằng bản mới hơn.</p>
  if (draft.dropped) return <p className="px-1 text-sm text-ink-2">Bạn đã bỏ bản nháp này.</p>
  if (draft.caseId) return <Link icon="check" title="Đã tạo đơn từ bản nháp này" text="Mở ở Đơn của tôi" to={draft.caseId} />
  return <Link icon="edit" title="Bản nháp đơn xin nghỉ" text="Chưa lưu, bấm để mở" to="draft" />
}

const SHOWN = 3

function Cards({ cards }: { cards: Card[] }) {
  const me = useMe()
  const period = usePeriodLabel()
  const threads = useApi('/api/v1/threads').data
  const nav = navFor(me.role)
  const places = placesOf(cards, nav.map((x) => x.v))
  const placed = new Set(places.map((p) => p.card.thread_id))
  const labelOf = ({ view, card }: Place): [string, string] => {
    const t = threads?.find((x) => x.id === card.thread_id)
    const rows = view === 'todo' ? card.blocks.flatMap((b) => (b.type === 'period_rows' ? b.rows : [])) : []
    if (!rows.length) return [t?.title ?? card.title, t?.subtitle ?? card.subtitle ?? '']
    const [r] = rows
    return [`${fmtDay(r.date)}${r.period ? `, ${period(r.period).toLowerCase()}` : ''}, lớp ${r.class_name ?? ''}${rows.length > 1 ? ` và ${rows.length - 1} tiết nữa` : ''}`, card.title.replace('Bạn được bố trí dạy', 'Dạy')]
  }
  return (
    <>
      {cards.filter((c) => c.type === 'leave_draft').map((c) => <DraftLink key={c.id} card={c} />)}
      {nav.map(({ v, l, i }) => {
        const here = places.filter((p) => p.view === v)
        return here.length > 0 && (
          <section key={v} aria-label={l} data-chat-places={v} className="space-y-1.5">
            {here.slice(0, SHOWN).map((p) => { const [title, text] = labelOf(p); return <Link key={p.id} icon={i} title={title} text={text} view={v} to={p.id} /> })}
            {here.length > SHOWN && <Link icon={i} title={`Xem cả ${here.length} mục`} text={l} view={v} />}
          </section>
        )
      })}
      {cards.filter((c) => c.type !== 'leave_draft' && !placed.has(c.thread_id)).map((c) => <CardView key={c.id} card={c} />)}
    </>
  )
}

function Attachments({ x }: { x: Extras }) {
  return (
    <>
      {x.citations.length > 0 && (
        <details className="max-w-[92%] rounded-2xl bg-white px-3.5 py-1 text-sm">
          <summary className="flex min-h-9 cursor-pointer items-center gap-1.5 font-semibold text-ink-2"><Icon n="book" size={14} />Căn cứ ({x.citations.length})</summary>
          <div className="space-y-2 pb-2">{x.citations.map((c) => <Citation key={c.id} source={[c.title, c.source].filter(Boolean).join(', ')} quote={c.text} verified={c.verified} />)}</div>
        </details>
      )}
      <Cards cards={x.cards} />
      {x.note && <p className="px-1 text-sm font-medium text-ink-2">{x.note}</p>}
    </>
  )
}

function Working({ turn }: { turn: Turn }) {
  const [, tick] = useState(0)
  useEffect(() => {
    const t = setInterval(() => tick((n) => n + 1), 1000)
    return () => clearInterval(t)
  }, [])
  const secs = Math.round((Date.now() - turn.startedAt) / 1000)
  return (
    <Bubble>
      <ul className="space-y-1.5" aria-label="Các bước trợ lý đang làm">
        {turn.steps.map((s, i) => <li key={i} className="flex items-start gap-2"><Icon n="check" size={16} className="mt-0.5 text-committed" />{s}</li>)}
        {!turn.end && <li className="flex items-start gap-2 font-semibold"><span className="mt-1 size-3.5 shrink-0 animate-spin rounded-full border-2 border-ink-3 border-t-transparent" aria-hidden="true" /><span>{turn.steps.at(-1) === turn.status ? 'Đang làm tiếp' : turn.status}…{secs >= 5 && <span className="block text-sm font-normal text-ink-2">Đã {secs} giây. Trợ lý thường cần 10 đến 40 giây.</span>}</span></li>}
      </ul>
      {turn.text && <div className="mt-2"><Text text={turn.text} /></div>}
    </Bubble>
  )
}

export function ChatPanel({ className = '', onClose }: { className?: string; onClose?: () => void }) {
  const me = useMe()
  const enabled = useSchool().data?.assistant_enabled ?? true
  const viewing = useViewing()
  const { q, messages, pending, extras, turn, send, stop, answer, resuming } = useChat()
  const [text, setText] = useState('')
  const [memOpen, setMemOpen] = useState(false)
  const endRef = useRef<HTMLDivElement>(null)
  const lastId = messages.at(-1)?.id
  useEffect(() => { endRef.current?.scrollIntoView({ block: 'end' }) }, [lastId, turn?.steps.length, turn?.status, turn?.text.length, turn?.cards.length, pending?.question])

  const busy = !!turn || resuming
  const submit = (t: string) => {
    if (!t.trim() || busy || !enabled) return
    setText('')
    void send(t.trim())
  }
  const shown = pending && messages.at(-1)?.text === pending.question ? messages.slice(0, -1) : messages
  const orphan = shown.length < messages.length ? extras[messages.at(-1)!.id] : undefined
  const hasTalk = shown.some((m) => m.role !== 'summary') || !!turn
  const memories = q.data?.memory_count ?? 0
  return (
    <aside aria-label="Trò chuyện với trợ lý" className={`glass-light flex min-h-0 flex-col rounded-[20px] ${className}`}>
      <header className="flex items-center gap-2.5 border-b border-white/70 px-4 py-3">
        <span className="grid size-9 place-items-center rounded-xl bg-btn-primary text-white"><Icon n="spark" size={18} /></span>
        <div className="min-w-0 flex-1">
          <h2 className="text-base font-bold leading-tight">Trợ lý điều phối</h2>
          <p className="truncate text-xs font-medium text-ink-2">{!enabled ? 'Đang tắt' : busy ? 'Đang trả lời…' : 'Sẵn sàng'}</p>
        </div>
        <button type="button" onClick={() => setMemOpen(true)} aria-label={`Trợ lý đang nhớ ${memories} điều về bạn. Xem và xóa`} title="Trợ lý nhớ gì về bạn" className="flex min-h-11 items-center gap-1 rounded-xl border border-btn-glass bg-white px-2.5 text-xs font-semibold text-ink"><Icon n="book" size={15} />Nhớ · {memories}</button>
        {onClose && <button type="button" aria-label="Đóng trò chuyện" onClick={onClose} className="grid size-11 shrink-0 place-items-center rounded-full bg-white"><Icon n="x" /></button>}
      </header>
      {memOpen && <MemoryDialog onClose={() => setMemOpen(false)} />}
      {!enabled && <div className="p-3"><Banner tone="neutral" title="Trợ lý đang tắt">Máy chủ chưa được cấu hình mô hình ngôn ngữ. Đơn, duyệt và phân công vẫn làm được ở các trang bên cạnh.</Banner></div>}
      {q.error && !q.data && <div className="p-3"><Banner tone="danger" title="Chưa mở được cuộc trò chuyện" action={<Button onClick={() => void q.refetch()}>Thử lại</Button>}>{messageOf(q.error)}</Banner></div>}
      <div className="scroll-thin min-h-0 flex-1 space-y-3 overflow-y-auto px-3 py-3" role="log" aria-label="Hội thoại" aria-busy={busy}>
        {!messages.length && !turn && q.data && enabled && <Bubble><p>Chào {me.name}. Bạn cần gì thì nhắn một câu, mình tra cứu và soạn sẵn. Việc nào báo cho người khác thì mình hỏi bạn trước khi làm.</p></Bubble>}
        {shown.map((m) => (
          <Fragment key={m.id}>
            {m.role === 'summary'
              ? <details className="mx-auto max-w-[92%] text-xs text-ink-2"><summary className="flex min-h-11 cursor-pointer items-center justify-center gap-1 font-medium"><Icon n="book" size={13} />Trao đổi trước đó đã được tóm tắt</summary><Text text={m.text} /></details>
              : <Bubble mine={m.role === 'user'}><Text text={m.text} /></Bubble>}
            {extras[m.id] && <Attachments x={extras[m.id]} />}
          </Fragment>
        ))}
        {orphan && <Attachments x={orphan} />}
        {turn && <><Bubble mine><Text text={turn.user} /></Bubble><Working turn={turn} /><Cards cards={turn.cards} /></>}
        <div ref={endRef} />
      </div>
      {viewing && enabled && <p className="mx-3 mb-1 flex items-center gap-1.5 rounded-lg bg-white px-2.5 py-1.5 text-xs font-semibold text-ink-2"><Icon n="eye" size={14} /><span className="truncate">Đang xem: {viewing.title}</span></p>}
      {pending && (
        <div role="alertdialog" aria-labelledby="cf-t" data-testid="pending" className="mx-3 mb-2 rounded-xl border-2 border-ink bg-white p-3">
          <p className="text-xs font-bold text-ink-2">{pending.action}</p>
          <div id="cf-t" className="mt-1 text-sm font-semibold text-ink"><Text text={pending.question} /></div>
          <div className="mt-2 flex flex-wrap gap-2"><Button v="primary" icon="check" disabled={resuming} onClick={() => void answer('approve')}>{resuming ? 'Đang làm…' : 'Đồng ý'}</Button><Button disabled={resuming} onClick={() => void answer('reject')}>Không</Button></div>
        </div>
      )}
      {enabled && !pending && !hasTalk && (
        <div className="no-scrollbar flex flex-nowrap gap-2 overflow-x-auto px-3 pb-2 md:flex-wrap" role="group" aria-label="Gợi ý câu hỏi">
          {(CHIPS[me.role] ?? []).map((c) => <button key={c} type="button" disabled={busy} onClick={() => submit(c)} className="min-h-11 shrink-0 whitespace-nowrap rounded-full border border-btn-glass bg-white px-3 text-left text-sm font-medium text-ink hover:bg-neutral-bg disabled:opacity-50 md:min-h-9 md:whitespace-normal">{c}</button>)}
        </div>
      )}
      <form className="border-t border-white/70 p-3" onSubmit={(e) => { e.preventDefault(); submit(text) }}>
        <label className="sr-only" htmlFor="chat-in">Nhắn cho trợ lý</label>
        <div className={`composer flex items-end gap-1.5 rounded-2xl border border-input-edge p-1.5 ${enabled ? 'bg-white' : 'bg-neutral-bg'}`}>
          <textarea id="chat-in" rows={1} value={text} disabled={!enabled} maxLength={4000} onChange={(e) => setText(e.target.value)} placeholder={enabled ? 'Nhắn cho trợ lý…' : 'Trợ lý đang tắt'}
            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); submit(text) } }}
            className="scroll-thin max-h-32 min-h-11 min-w-0 flex-1 resize-none bg-transparent px-2 py-3 text-sm leading-5 placeholder:text-ink-3" />
          {turn
            ? <button key="stop" type="button" aria-label="Dừng" title="Dừng trả lời" onClick={stop} className="grid size-11 shrink-0 place-items-center rounded-xl bg-btn-primary text-white"><span className="size-3.5 rounded-[3px] bg-white" aria-hidden="true" /></button>
            : <button key="send" type="submit" aria-label="Gửi" title="Gửi" disabled={!enabled || busy || !text.trim()} className="grid size-11 shrink-0 place-items-center rounded-xl bg-btn-primary text-white disabled:cursor-not-allowed disabled:bg-neutral-bg disabled:text-ink-3"><Icon n="send" /></button>}
        </div>
      </form>
    </aside>
  )
}
