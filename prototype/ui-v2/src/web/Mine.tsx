import { useEffect, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { api } from '../api/client.ts'
import { useApi } from '../api/queries.ts'
import type { Card, CaseOut } from '../api/types.ts'
import { ActionDialog } from '../cards/Actions'
import { fillBody, initialValues, type Values } from '../cards/fill'
import { FIELD } from '../cards/Inputs'
import { useWrite } from '../cards/useWrite'
import { useChat } from '../chat/ChatProvider'
import { addDays, fmtRange } from '../data/dates'
import { go } from '../state/nav'
import { useNow, usePeriodLabel, useSchool } from '../state/school'
import { useMe } from '../state/session'
import { useSetViewing } from '../state/viewing'
import { CoverFlow } from '../ui/CoverFlow'
import { Icon } from '../ui/Icon'
import { Badge, Button, Dialog, EmptyState, Skeleton, type Tone } from '../ui/kit'
import { Loaded } from '../ui/Query'
import { ThreadCards } from './History'

const STATE: Record<string, [string, Tone]> = {
  draft: ['Nháp', 'neutral'], changes_requested: ['Cần sửa', 'pending'], awaiting_approval: ['Chờ duyệt', 'info'], returned: ['Đang được bố trí lại', 'info'],
  awaiting_substitute: ['Đã duyệt, đang bố trí', 'info'], substitute_assigned: ['Đã có người dạy', 'committed'], exemption_requested: ['Đang bố trí lại', 'info'],
  makeup_pending: ['Chờ dạy bù', 'info'], completed: ['Hoàn tất', 'committed'], rejected: ['Không được duyệt', 'danger'], cancelled: ['Đã rút', 'neutral'],
}

export function NewLeave({ onClose }: { onClose: () => void }) {
  const school = useSchool().data
  const { iso: today } = useNow()
  const { busy, write } = useWrite()
  const [f, setF] = useState({ leave_type: '', date_from: '', date_to: '', reason: '', urgent: false })
  const [error, setError] = useState('')
  const set = (v: Partial<typeof f>) => setF((x) => ({ ...x, ...v }))
  const save = async () => {
    if (!f.leave_type || !f.date_from || !f.reason.trim()) return setError('Chọn loại nghỉ, ngày nghỉ và ghi lý do.')
    const r = await write(() => api.post('/api/v1/cases', { json: { ...f, reason: f.reason.trim(), date_to: f.date_to || f.date_from } }), 'Đã tạo đơn nháp. Xem lại rồi bấm Gửi duyệt.')
    if (!r.ok) return setError(r.error)
    onClose()
    go('mine', r.data.id)
  }
  const label = 'grid gap-1 text-[13px] font-semibold text-ink-2'
  return createPortal(
    <Dialog title="Tạo đơn xin nghỉ" onClose={onClose} actions={<><Button onClick={onClose} disabled={busy}>Để sau</Button><Button v="primary" disabled={busy} data-action="create_leave" onClick={() => void save()}>{busy ? 'Đang lưu…' : 'Tạo đơn nháp'}</Button></>}>
      <form className="grid gap-3" onSubmit={(e) => { e.preventDefault(); void save() }}>
        <label className={label}>Loại nghỉ<select className={`${FIELD} min-h-11`} value={f.leave_type} onChange={(e) => set({ leave_type: e.target.value })}><option value="">Chọn…</option>{(school?.leave_types ?? []).map((t) => <option key={t.code} value={t.code}>{t.name}</option>)}</select></label>
        <div className="grid grid-cols-2 gap-3">
          <label className={label}>Từ ngày<input type="date" className={`${FIELD} min-h-11`} value={f.date_from} onChange={(e) => set({ date_from: e.target.value, urgent: e.target.value === today })} /></label>
          <label className={label}>Đến ngày<input type="date" className={`${FIELD} min-h-11`} min={f.date_from} value={f.date_to || f.date_from} onChange={(e) => set({ date_to: e.target.value })} /></label>
        </div>
        <label className={label}>Lý do<textarea rows={2} className={`${FIELD} py-2`} value={f.reason} onChange={(e) => set({ reason: e.target.value })} placeholder="Ví dụ: đi khám bệnh" /></label>
        <label className="flex min-h-11 items-center gap-2 text-[14px] font-medium text-ink"><input type="checkbox" className="size-4" checked={f.urgent} onChange={(e) => set({ urgent: e.target.checked })} />Nghỉ đột xuất, cần xử lý sớm</label>
        {error && <p role="alert" className="text-[14px] font-semibold text-danger">{error}</p>}
      </form>
    </Dialog>, document.body)
}

const STEPS = ['Nháp', 'Đã gửi', 'Đã duyệt', 'Đã có người dạy']
const STEP_OF: Record<string, number> = { draft: 0, changes_requested: 0, awaiting_approval: 1, returned: 1, awaiting_substitute: 2, exemption_requested: 2, substitute_assigned: 3, makeup_pending: 3, completed: 3 }

function Stepper({ state }: { state: string }) {
  const at = STEP_OF[state]
  if (at === undefined) return null
  return (
    <ol className="flex flex-wrap items-center gap-1" aria-label="Tiến trình đơn">
      {STEPS.map((l, i) => {
        const done = i < at || at === STEPS.length - 1
        return (
          <li key={l} className="flex items-center gap-1" aria-current={i === at ? 'step' : undefined}>
            <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[13px] font-bold ${done ? 'bg-ok-bg text-ok-fg' : i === at ? 'bg-btn-primary text-white' : 'bg-neutral-bg text-neutral-fg'}`}>{done ? <Icon n="check" size={13} /> : <span className="text-xs">{i + 1}</span>}{l}</span>
            {i < STEPS.length - 1 && <Icon n="right" size={14} className="text-ink-3" />}
          </li>
        )
      })}
    </ol>
  )
}

const badgeOf = (c: CaseOut): readonly [string, Tone] => (c.cancel_requested_at ? ['Chờ đồng ý hủy', 'pending'] : (STATE[c.state] ?? [c.state, 'neutral']))
const threadOf = (c: CaseOut) => `case:${c.id}`

function Periods({ c }: { c: CaseOut }) {
  const period = usePeriodLabel()
  const q = useApi('/api/v1/threads/{thread_id}', { path: { thread_id: threadOf(c) } })
  if (!q.data) return q.error ? null : <div className="space-y-2"><Skeleton className="h-4" /><Skeleton className="h-4 w-2/3" /></div>
  const rows = q.data.cards.find((x) => x.type === 'own_request')?.blocks.flatMap((b) => (b.type === 'period_rows' ? b.rows : [])) ?? []
  return (
    <ul className="space-y-2 text-[15px] text-ink-2" aria-label="Các tiết">
      {rows.slice(0, 5).map((r) => <li key={r.period_id} className="flex items-baseline gap-2"><span className="size-1.5 shrink-0 -translate-y-0.5 rounded-full bg-ink-2" aria-hidden="true" /><span>{[r.period && period(r.period), r.class_name && `Lớp ${r.class_name}`, r.current_teacher?.name].filter(Boolean).join(' · ')}</span></li>)}
      {rows.length > 5 && <li>và {rows.length - 5} tiết nữa</li>}
    </ul>
  )
}

function LeaveFace({ c, type, near }: { c: CaseOut; type: string; near: boolean }) {
  const [label, tone] = badgeOf(c)
  return (
    <span className="flex h-full flex-col gap-2 overflow-hidden rounded-2xl bg-white p-6 text-left ring-1 ring-line">
      <span><Badge tone={tone}>{label}</Badge></span>
      <span className="text-xs font-semibold uppercase tracking-wide text-ink-2">{type}</span>
      <span className="text-[26px] font-semibold leading-tight text-ink">{fmtRange(c.date_from, c.date_to)}</span>
      <span className="line-clamp-2 text-[15px] text-ink-2">Lý do: {c.reason}</span>
      <span className="mt-2 block min-h-0 flex-1 overflow-hidden">{near && <Periods c={c} />}</span>
      <span className="flex items-center gap-1 border-t border-divider pt-3 text-[15px] font-semibold text-ink">Xem chi tiết<Icon n="right" size={14} /></span>
    </span>
  )
}

const DRAFT = 'draft'
const factsOf = (card: Card) => Object.fromEntries(card.blocks.flatMap((b) => (b.type === 'facts' ? b.rows.map((r) => [r.label, r.value]) : [])))
const checksOf = (card: Card) => card.blocks.flatMap((b) => (b.type === 'checks' ? b.items : []))

function Checks({ card }: { card: Card }) {
  const items = checksOf(card)
  return items.length ? <ul className="space-y-1.5">{items.map((x) => <li key={x.result} className="flex items-start gap-2 text-[14px] text-ink"><Icon n="warn" size={16} className="mt-0.5 text-warn-fg" />{x.result}</li>)}</ul> : null
}

function DraftPeriods({ from, to }: { from: string; to: string }) {
  const me = useMe()
  const period = usePeriodLabel()
  const week = useApi('/api/v1/timetable', { query: { week_of: from, teacher_id: me.id } }).data
  if (!week || to > addDays(week.week_start, 6)) return null
  const slots = week.slots.filter((s) => s.date >= from && s.date <= to)
  if (!slots.length) return <p className="text-[15px] text-ink-2">Bạn không có tiết dạy nào trong thời gian này.</p>
  return (
    <ul className="space-y-2 text-[15px] text-ink-2" aria-label="Các tiết cần người dạy thay">
      {slots.slice(0, 5).map((s) => <li key={s.slot_id + s.date} className="flex items-baseline gap-2"><span className="size-1.5 shrink-0 -translate-y-0.5 rounded-full bg-ink-2" aria-hidden="true" /><span>{[from !== to && fmtRange(s.date, s.date), period(s.period), `Lớp ${s.class_id}`, s.subject].filter(Boolean).join(' · ')}</span></li>)}
      {slots.length > 5 && <li>và {slots.length - 5} tiết nữa</li>}
    </ul>
  )
}

function DraftFace({ card }: { card: Card }) {
  const f = factsOf(card)
  const { date_from: from, date_to: to } = initialValues(card.actions[0].inputs) as Record<string, string>
  return (
    <span className="flex h-full flex-col gap-2 overflow-hidden rounded-2xl bg-white p-6 text-left ring-[3px] ring-inset ring-ink">
      <span><Badge tone="neutral" icon="edit">Trợ lý vừa soạn, chưa lưu</Badge></span>
      <span className="text-xs font-semibold uppercase tracking-wide text-ink-2">{f['Loại nghỉ'] === 'Chưa rõ' ? 'Chưa chọn loại nghỉ' : f['Loại nghỉ']}</span>
      <span className="text-[26px] font-semibold leading-tight text-ink">{from && to >= from ? fmtRange(from, to) : 'Chưa chọn ngày'}</span>
      <span className="line-clamp-2 text-[15px] text-ink-2">Lý do: {f['Lý do'] === 'Chưa rõ' ? 'chưa ghi' : f['Lý do']}</span>
      <span className="mt-2 block min-h-0 flex-1 space-y-3 overflow-hidden">{from && to >= from && <DraftPeriods from={from} to={to} />}<Checks card={card} /></span>
      <span className="flex items-center gap-1 border-t border-divider pt-3 text-[15px] font-semibold text-ink">Xem, sửa và tạo đơn<Icon n="right" size={14} /></span>
    </span>
  )
}

function DraftDialog({ card }: { card: Card }) {
  const { settleDraft } = useChat()
  const { busy, write } = useWrite()
  const [error, setError] = useState('')
  const action = card.actions[0]
  const run = async (values: Values) => {
    setError('')
    const r = await write(() => api.json(action.method, action.path, { json: fillBody(action, values) }), 'Đã tạo đơn nháp. Xem lại rồi bấm Gửi duyệt.')
    if (!r.ok) return setError(r.error)
    const { id } = r.data as CaseOut
    settleDraft({ caseId: id })
    go('mine', id)
  }
  const drop = () => { settleDraft({ dropped: true }); go('mine') }
  return <ActionDialog action={action} busy={busy} error={error} onRun={(v) => void run(v)} onClose={() => go('mine')} extra={<Button v="ghost" disabled={busy} className="mr-auto" data-action="drop_draft" onClick={drop}>Bỏ bản nháp</Button>}><Checks card={card} /></ActionDialog>
}

type Item = { id: string; draft: Card } | { id: string; draft?: undefined; c: CaseOut }

function LeaveFlow({ cases, draft, openId, typeName, create }: { cases: CaseOut[]; draft: Card | null; openId: string | null; typeName: (c: CaseOut) => string; create: ReactNode }) {
  const items: Item[] = [...cases.map((c) => ({ id: c.id, c })), ...(draft ? [{ id: DRAFT, draft }] : [])]
  const [at, setAt] = useState(openId)
  useEffect(() => { if (openId) setAt(openId) }, [openId])
  const found = items.findIndex((c) => c.id === at)
  const idx = found < 0 ? items.length - 1 : found
  const cur = items[idx]
  const opened = cases.find((c) => c.id === openId)
  const name = (it: Item) => (it.draft ? 'Bản nháp Trợ lý vừa soạn' : `${typeName(it.c)} ${fmtRange(it.c.date_from, it.c.date_to)}`)
  useSetViewing(cur.draft ? null : threadOf(cur.c), cur.draft ? '' : `đơn nghỉ ${fmtRange(cur.c.date_from, cur.c.date_to)}`)
  const draftId = draft?.id
  useEffect(() => { if (draftId) setAt(DRAFT) }, [draftId])
  return (
    <section className="surface flex flex-1 flex-col p-3" aria-label="Các đơn nghỉ của bạn">
      <div className="flex flex-1 flex-col justify-center rounded-2xl bg-neutral-bg p-3">
        <CoverFlow items={items} idx={idx} setIdx={(n) => setAt(items[n].id)} keyOf={(it) => it.id} labelOf={name} label="Các đơn nghỉ của bạn" height="clamp(320px, calc(100dvh - 290px), 640px)" width={480}
          render={(it, i) => (
            <button type="button" data-mine={it.id} onClick={() => go('mine', it.id)} aria-label={it.draft ? `${name(it)}. Xem, sửa và tạo đơn` : `${name(it)}, ${badgeOf(it.c)[0]}. Mở chi tiết`} className="block h-full w-full rounded-2xl text-left">{it.draft ? <DraftFace card={it.draft} /> : <LeaveFace c={it.c} type={typeName(it.c)} near={Math.abs(i - idx) <= 1} />}</button>
          )} />
      </div>
      <div className="mt-3 flex justify-center">{create}</div>
      {opened && createPortal(
        <Dialog wide title={`${typeName(opened)} · ${fmtRange(opened.date_from, opened.date_to)}`} onClose={() => go('mine')} actions={<Button onClick={() => go('mine')}>Đóng</Button>}>
          <div className="space-y-3"><Stepper state={opened.state} /><ThreadCards key={opened.id} threadId={threadOf(opened)} /></div>
        </Dialog>, document.body)}
    </section>
  )
}

function MyCase({ c }: { c: CaseOut }) {
  useSetViewing(threadOf(c), `đơn nghỉ ${fmtRange(c.date_from, c.date_to)}`)
  return <div className="space-y-3"><Stepper state={c.state} /><ThreadCards threadId={threadOf(c)} /></div>
}

function LeaveList({ items, draft, typeName, create }: { items: CaseOut[]; draft: Card | null; typeName: (c: CaseOut) => string; create: ReactNode }) {
  return (
    <section className="surface space-y-2 p-3" aria-label="Các đơn nghỉ của bạn">
      {create}
      {draft && <button type="button" data-mine={DRAFT} onClick={() => go('mine', DRAFT)} className="block h-72 w-full rounded-2xl text-left"><DraftFace card={draft} /></button>}
      <ul className="space-y-1.5">
        {items.toReversed().map((c) => {
          const [label, tone] = badgeOf(c)
          return (
            <li key={c.id}>
              <button type="button" data-mine={c.id} onClick={() => go('mine', c.id)} className="w-full rounded-xl bg-white p-3 text-left ring-1 ring-line">
                <span className="block text-[13px] font-semibold text-ink-2">{typeName(c)}</span>
                <span className="block text-[18px] font-semibold leading-snug text-ink">{fmtRange(c.date_from, c.date_to)}</span>
                <span className="mb-1.5 block truncate text-[13.5px] text-ink-2">{c.reason}</span>
                <Badge tone={tone}>{label}</Badge>
              </button>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

export function MinePage({ id, mobile }: { id: string | null; mobile?: boolean }) {
  const me = useMe()
  const q = useApi('/api/v1/cases')
  const types = useSchool().data?.leave_types
  const typeName = (c: CaseOut) => types?.find((t) => t.code === c.leave_type)?.name ?? 'Đơn nghỉ'
  const [creating, setCreating] = useState(false)
  const { draft: made } = useChat()
  const draft = made && !made.caseId && !made.dropped ? made.card : null
  const create = <Button v="primary" icon="edit" data-action="new_leave" onClick={() => setCreating(true)}>Tạo đơn</Button>
  return (
    <div className="flex flex-col gap-3">
      <Loaded q={q} label="đơn của bạn" height="h-96">{(all) => {
        const items = all.filter((c) => c.requester_id === me.id).sort((a, b) => a.date_from.localeCompare(b.date_from) || a.created_at.localeCompare(b.created_at))
        if (!items.length && !draft) return <EmptyState icon="file" title="Bạn chưa có đơn nghỉ nào" text='Nói với Trợ lý một câu, ví dụ "Em xin nghỉ thứ Ba tuần sau vì đi khám bệnh", hoặc tạo đơn ở đây.' action={create} />
        if (!mobile) return <LeaveFlow cases={items} draft={draft} openId={id} typeName={typeName} create={create} />
        const sel = items.find((c) => c.id === id)
        if (sel) return <div className="space-y-3"><Button icon="left" onClick={() => go('mine')}>Về danh sách</Button><MyCase key={sel.id} c={sel} /></div>
        return <LeaveList items={items} draft={draft} typeName={typeName} create={create} />
      }}</Loaded>
      {draft && id === DRAFT && <DraftDialog card={draft} />}
      {creating && <NewLeave onClose={() => setCreating(false)} />}
    </div>
  )
}
