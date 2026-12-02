import { useState } from 'react'
import { createPortal } from 'react-dom'
import { api } from '../api/client.ts'
import { useApi } from '../api/queries.ts'
import type { CaseOut } from '../api/types.ts'
import { FIELD } from '../cards/Inputs'
import { useWrite } from '../cards/useWrite'
import { fmtRange } from '../data/dates'
import { go } from '../state/nav'
import { useNow, useSchool } from '../state/school'
import { useMe } from '../state/session'
import { useSetViewing } from '../state/viewing'
import { Badge, Button, Dialog, EmptyState, type Tone } from '../ui/kit'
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

function MyCase({ c }: { c: CaseOut }) {
  useSetViewing(`case:${c.id}`, `đơn nghỉ ${fmtRange(c.date_from, c.date_to)}`)
  return <ThreadCards threadId={`case:${c.id}`} />
}

export function MinePage({ id, mobile }: { id: string | null; mobile?: boolean }) {
  const me = useMe()
  const q = useApi('/api/v1/cases')
  const types = useSchool().data?.leave_types
  const [creating, setCreating] = useState(false)
  const create = <Button v="primary" icon="edit" data-action="new_leave" onClick={() => setCreating(true)}>Tạo đơn</Button>
  return (
    <div className="flex flex-col gap-3">
      <Loaded q={q} label="đơn của bạn" height="h-96">{(all) => {
        const items = all.filter((c) => c.requester_id === me.id).sort((a, b) => b.date_from.localeCompare(a.date_from) || b.created_at.localeCompare(a.created_at))
        if (!items.length) return <EmptyState icon="file" title="Bạn chưa có đơn nghỉ nào" text='Nói với Trợ lý một câu, ví dụ "Em xin nghỉ thứ Ba tuần sau vì đi khám bệnh", hoặc tạo đơn ở đây.' action={create} />
        const sel = items.find((c) => c.id === id) ?? (mobile ? undefined : items[0])
        if (mobile && sel) return <div className="space-y-3"><Button icon="left" onClick={() => go('mine')}>Về danh sách</Button><MyCase key={sel.id} c={sel} /></div>
        return (
          <div className="grid items-start gap-3 min-[1280px]:grid-cols-[340px_minmax(0,1fr)]">
            <section className="surface space-y-2 p-3" aria-label="Các đơn nghỉ của bạn">
              {create}
              <ul className="space-y-1.5">
                {items.map((c) => {
                  const [label, tone] = c.cancel_requested_at ? (['Chờ đồng ý hủy', 'pending'] as const) : (STATE[c.state] ?? [c.state, 'neutral'])
                  return (
                    <li key={c.id}>
                      <button type="button" data-mine={c.id} aria-current={c === sel || undefined} onClick={() => go('mine', c.id)} className={`w-full rounded-xl p-3 text-left ${c === sel ? 'bg-neutral-bg ring-[3px] ring-ink' : 'bg-white ring-1 ring-line'}`}>
                        <span className="block text-[13px] font-semibold text-ink-2">{types?.find((t) => t.code === c.leave_type)?.name ?? 'Đơn nghỉ'}</span>
                        <span className="block text-[18px] font-semibold leading-snug text-ink">{fmtRange(c.date_from, c.date_to)}</span>
                        <span className="mb-1.5 block truncate text-[13.5px] text-ink-2">{c.reason}</span>
                        <Badge tone={tone}>{label}</Badge>
                      </button>
                    </li>
                  )
                })}
              </ul>
            </section>
            {sel && <MyCase key={sel.id} c={sel} />}
          </div>
        )
      }}</Loaded>
      {creating && <NewLeave onClose={() => setCreating(false)} />}
    </div>
  )
}
