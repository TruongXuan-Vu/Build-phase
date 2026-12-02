import { useEffect, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { api } from '../api/client.ts'
import { useApi } from '../api/queries.ts'
import type { CaseOut } from '../api/types.ts'
import { FIELD } from '../cards/Inputs'
import { useWrite } from '../cards/useWrite'
import { fmtRange } from '../data/dates'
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

function LeaveFlow({ items, openId, typeName, create }: { items: CaseOut[]; openId: string | null; typeName: (c: CaseOut) => string; create: ReactNode }) {
  const [at, setAt] = useState(openId)
  useEffect(() => { if (openId) setAt(openId) }, [openId])
  const found = items.findIndex((c) => c.id === at)
  const idx = found < 0 ? items.length - 1 : found
  const cur = items[idx]
  const opened = items.find((c) => c.id === openId)
  useSetViewing(threadOf(cur), `đơn nghỉ ${fmtRange(cur.date_from, cur.date_to)}`)
  return (
    <section className="surface flex flex-1 flex-col p-3" aria-label="Các đơn nghỉ của bạn">
      <div className="flex flex-1 flex-col justify-center rounded-2xl bg-neutral-bg p-3">
        <CoverFlow items={items} idx={idx} setIdx={(n) => setAt(items[n].id)} keyOf={(c) => c.id} labelOf={(c) => `${typeName(c)} ${fmtRange(c.date_from, c.date_to)}`} label="Các đơn nghỉ của bạn" height="clamp(400px, calc(100dvh - 400px), 640px)" width={480}
          render={(c, i) => (
            <button type="button" data-mine={c.id} onClick={() => go('mine', c.id)} aria-label={`${typeName(c)} ${fmtRange(c.date_from, c.date_to)}, ${badgeOf(c)[0]}. Mở chi tiết`} className="block h-full w-full rounded-2xl text-left"><LeaveFace c={c} type={typeName(c)} near={Math.abs(i - idx) <= 1} /></button>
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

function LeaveList({ items, typeName, create }: { items: CaseOut[]; typeName: (c: CaseOut) => string; create: ReactNode }) {
  return (
    <section className="surface space-y-2 p-3" aria-label="Các đơn nghỉ của bạn">
      {create}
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
  const create = <Button v="primary" icon="edit" data-action="new_leave" onClick={() => setCreating(true)}>Tạo đơn</Button>
  return (
    <div className="flex flex-col gap-3">
      <Loaded q={q} label="đơn của bạn" height="h-96">{(all) => {
        const items = all.filter((c) => c.requester_id === me.id).sort((a, b) => a.date_from.localeCompare(b.date_from) || a.created_at.localeCompare(b.created_at))
        if (!items.length) return <EmptyState icon="file" title="Bạn chưa có đơn nghỉ nào" text='Nói với Trợ lý một câu, ví dụ "Em xin nghỉ thứ Ba tuần sau vì đi khám bệnh", hoặc tạo đơn ở đây.' action={create} />
        if (!mobile) return <LeaveFlow items={items} openId={id} typeName={typeName} create={create} />
        const sel = items.find((c) => c.id === id)
        if (sel) return <div className="space-y-3"><Button icon="left" onClick={() => go('mine')}>Về danh sách</Button><MyCase key={sel.id} c={sel} /></div>
        return <LeaveList items={items} typeName={typeName} create={create} />
      }}</Loaded>
      {creating && <NewLeave onClose={() => setCreating(false)} />}
    </div>
  )
}
