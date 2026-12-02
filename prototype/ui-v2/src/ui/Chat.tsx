import { useEffect, useRef, useState } from 'react'
import { Icon } from './Icon'
import { Banner, Button } from './kit'
import { findPP, useStore, type State } from '../state/store'
import { exceptionKeys } from '../state/derive'
import { selectionChips, transcript, type Msg } from '../state/transcript'
import { useActions } from '../state/actions'
import { LEAVE_TEXT } from '../data/scenario'
import { DAY_NAMES, periodLabel } from '../data/dates'
import { SUBJECTS } from '../data/subjects'
import { tLabel } from '../data/school'
import { effectivePlan } from '../state/store'

export function selectionLabel(s: State, key: string | null) {
  const p = findPP(s, key)
  if (!p) return null
  return `Lớp ${p.cell.class} · ${DAY_NAMES[p.cell.day]} · ${periodLabel(p.cell.period)} · ${p.cell.subject ? SUBJECTS[p.cell.subject].short : ''}`
}

function Bubble({ m }: { m: Msg }) {
  const mine = m.from === 'user'
  return (
    <div className={`rise flex ${mine ? 'justify-end' : 'justify-start'}`}>
      <div className={`max-w-[92%] rounded-2xl px-3.5 py-2.5 text-[14px] leading-relaxed ${mine ? 'bg-btn-primary text-white' : 'bg-white text-ink'}`} >
        {m.steps && (
          <ul className="space-y-1.5" aria-label="Các bước trợ lý đang làm" aria-live="polite">
            {m.steps.map((st, i) => (
              <li key={i} className="flex items-start gap-2">
                {st.done ? <Icon n="check" size={16} className="mt-0.5 text-committed" /> : <span className="mt-1 size-3.5 animate-spin rounded-full border-2 border-ink-3 border-t-transparent" aria-hidden="true" />}
                <span className={st.done ? 'text-ink' : 'font-semibold text-ink'}>{st.text}</span>
              </li>
            ))}
          </ul>
        )}
        {m.text && <p>{m.text}</p>}
        {m.cite && (
          <figure className="mt-2 rounded-lg border border-line bg-neutral-bg p-2.5">
            <figcaption className="flex items-center gap-1.5 text-xs font-bold text-ink-2"><Icon n="book" size={14} />Căn cứ · {m.cite.label}</figcaption>
            <blockquote className="mt-1 text-[13px] leading-snug text-ink-2">{m.cite.text}</blockquote>
          </figure>
        )}
      </div>
    </div>
  )
}

export function ChatPanel({ className = '' }: { className?: string }) {
  const { s, d } = useStore()
  const act = useActions()
  const [text, setText] = useState('')
  const endRef = useRef<HTMLDivElement>(null)
  const msgs = transcript(s)
  const last = msgs[msgs.length - 1]
  const sel = s.view === 'leave' && s.role !== 'teacher' ? selectionLabel(s, s.leave.selected) : null
  const chips = [...(last?.chips ?? []), ...selectionChips(s, sel)].filter((c, i, a) => a.findIndex((x) => x.label === c.label) === i)
  useEffect(() => { endRef.current?.scrollIntoView({ block: 'end' }) }, [msgs.length, s.agent.done, s.leave.phase])

  const run = (a: string) => {
    const key = s.leave.selected
    const pp = findPP(s, key)
    if (a === 'startLeave') { setText(''); void act.startLeave() }
    else if (a === 'submit') act.submit()
    else if (a === 'why' && pp) {
      const pl = effectivePlan(s, pp.key)!
      act.say('Vì sao đề xuất như vậy?', `${pl.title}: ${pl.reasons.join('; ')}.${pl.warnings.length ? ' Lưu ý: ' + pl.warnings.join('; ') + '.' : ''}`)
    } else if (a === 'why') act.say('Vì sao đề xuất như vậy?', 'Mình ưu tiên người trống tiết, đúng chuyên môn, còn ít hơn định mức 19 tiết và cùng cơ sở. Bạn bấm vào một tiết trên bảng để xem lý do riêng của tiết đó.')
    else if (a === 'other' && pp) act.say('Tìm người khác cho tiết này', `Còn ${pp.candidates.length - 1} người trống tiết này. Gần nhất: ${pp.candidates.slice(1, 4).map((c) => tLabel(c.id)).join(', ')}. Bạn chọn ở mục "Đổi người dạy thay".`)
    else if (a === 'coverView') d({ t: 'patch', v: { view: 'approve', chatOpen: false } }) // chỉ dẫn đường; nhận / không nhận làm ở trang riêng, có ghi chú và lịch lớp
    else if (a === 'openException') { const k = exceptionKeys(s)[0]; if (k) d({ t: 'leave', v: { selected: k, planOpen: true } }) }
    else if (a === 'detail') { d({ t: 'patch', v: { view: 'leave', chatOpen: false } }); d({ t: 'leave', v: { detail: 'current' } }) }
  }
  const send = () => {
    const t = text.trim()
    if (!t) return
    setText('')
    if (s.role === 'teacher' && /nghỉ/i.test(t) && s.leave.phase === 'idle') void act.startLeave(t)
    else act.say(t, 'Mình chưa làm được việc này trong bản thử. Bạn thử câu: "' + LEAVE_TEXT + '".')
  }
  const err = s.ui === 'agentError'
  return (
    <aside aria-label="Trò chuyện với trợ lý" className={`glass-light flex min-h-0 flex-col rounded-[20px] ${className}`}>
      <header className="flex items-center gap-2.5 border-b border-white/70 px-4 py-3">
        <span className="grid size-9 place-items-center rounded-xl bg-btn-primary text-white"><Icon n="spark" size={18} /></span>
        <div className="min-w-0 flex-1">
          <h2 className="text-[15px] font-bold leading-tight">Trợ lý điều phối</h2>
          <p className="text-xs font-medium text-ink-2">{err ? 'Tạm thời không phản hồi' : s.agent.working ? 'Đang làm việc…' : 'Sẵn sàng · làm việc có thể hoàn tác thì tự làm'}</p>
        </div>
      </header>
      {err && (
        <div className="p-3">
          <Banner tone="danger" title="Trợ lý đang không phản hồi" action={<Button v="secondary" className="!min-h-11" onClick={() => d({ t: 'patch', v: { ui: 'normal' } })}>Thử lại</Button>}>
            Bạn vẫn xem và sửa thời khóa biểu như bình thường. Chọn người dạy thay bằng tay ở bảng bên phải.
          </Banner>
        </div>
      )}
      <div className="scroll-thin min-h-0 flex-1 space-y-3 overflow-y-auto px-3 py-3" role="log" aria-label="Hội thoại">
        {msgs.map((m) => <Bubble key={m.id} m={m} />)}
        <div ref={endRef} />
      </div>
      {sel && (
        <p className="mx-3 mb-1 flex items-center gap-1.5 rounded-lg bg-white px-2.5 py-1.5 text-xs font-semibold text-ink-2" aria-live="polite">
          <Icon n="eye" size={14} />Đang chọn: {sel}
        </p>
      )}
      {chips.length > 0 && !err && (
        <div className="flex flex-wrap gap-2 px-3 pb-2">
          {chips.map((c) => (
            <button key={c.label} type="button" onClick={() => (c.act === 'startLeave' ? (setText(c.label), setTimeout(() => run('startLeave'), s.instant ? 0 : 350)) : run(c.act))}
              className="min-h-11 rounded-full border border-btn-glass bg-white px-3 md:min-h-9 text-left text-[13px] font-medium text-ink hover:bg-neutral-bg">{c.label}</button>
          ))}
        </div>
      )}
      <form className="flex items-end gap-2 border-t border-white/70 p-3" onSubmit={(e) => { e.preventDefault(); send() }}>
        <label className="sr-only" htmlFor="chat-in">Nhắn cho trợ lý</label>
        <textarea id="chat-in" rows={2} value={text} disabled={err} onChange={(e) => setText(e.target.value)} placeholder={err ? 'Trợ lý đang tạm nghỉ' : 'Nhắn cho trợ lý…'}
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send() } }}
          className="min-h-12 flex-1 resize-none rounded-xl border border-input-edge bg-white px-3 py-2 text-[14px] placeholder:text-ink-3 disabled:bg-neutral-bg" />
        <Button v="secondary" icon="send" disabled={err || !text.trim()} aria-label="Gửi" className="!min-h-12 !px-3"><span className="sr-only">Gửi</span></Button>
      </form>
    </aside>
  )
}
