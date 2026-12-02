import { useState } from 'react'
import { createPortal } from 'react-dom'
import { api } from '../api/client.ts'
import type { Card, PeriodRow } from '../api/types.ts'
import { fmtDay } from '../data/dates'
import { usePeriodLabel } from '../state/school'
import { Icon } from '../ui/Icon'
import { Badge, Button, Dialog } from '../ui/kit'
import { FIELD, TeacherPicker } from './Inputs'
import { useWrite } from './useWrite'

export type PickKind = 'plan' | 'assign'
const OTHER = 'other', MAKEUP = 'makeup'

export function pickKind(card: Card, row: PeriodRow): PickKind | null {
  const enabled = (id: string) => card.actions.find((a) => a.id === id && !a.disabled_reason)
  const planPeriods = enabled('plan_pick')?.inputs?.find((i) => i.name === 'period_ids')?.options
  if (planPeriods?.some((o) => o.value === row.period_id)) return 'plan'
  return row.editable && (enabled('assign_plan') || enabled('assign_one')) ? 'assign' : null
}

const DONE: Record<PickKind | 'makeup', string> = {
  plan: 'Đã ghi người dự kiến. Giáo viên chưa được báo cho tới khi đơn được duyệt.',
  assign: 'Đã phân công. Giáo viên thấy việc này trong mục Việc cần trả lời.',
  makeup: 'Đã chuyển tiết sang dạy bù.',
}

export function PickTeacher({ card, row, kind, onClose }: { card: Card; row: PeriodRow; kind: PickKind; onClose: () => void }) {
  const period = usePeriodLabel()
  const { busy, write } = useWrite()
  const p = row.proposal
  const people = p ? [...(p.teacher ? [{ teacher: p.teacher, reason: p.reason }] : []), ...(p.fallbacks ?? [])] : []
  const makeup = kind === 'assign' ? (p?.makeup_date ?? null) : null
  const [pick, setPick] = useState(people[0]?.teacher.id ?? (makeup ? MAKEUP : OTHER))
  const [other, setOther] = useState('')
  const [date, setDate] = useState(makeup ?? '')
  const [note, setNote] = useState('')
  const [error, setError] = useState('')
  const picker = card.actions.flatMap((a) => a.inputs ?? []).find((i) => i.kind === 'teacher_picker')
  const save = async () => {
    const teacher_id = pick === OTHER ? other : pick
    if (!teacher_id) return setError('Chọn một giáo viên.')
    const version = card.version ?? 0
    const extra = note.trim() ? { note: note.trim() } : {}
    const path = { case_id: card.case_id! }
    const item = pick === MAKEUP ? { period_id: row.period_id, makeup_date: date || null, ...extra } : { period_id: row.period_id, teacher_id, ...extra }
    const r = await write<unknown>(() => kind === 'plan'
      ? api.post('/api/v1/cases/{case_id}/plan', { path, json: { version, teacher_id, period_ids: [row.period_id], ...extra } })
      : api.post('/api/v1/cases/{case_id}/assignment', { path, json: { version, assignments: [item] } }), DONE[pick === MAKEUP ? 'makeup' : kind], card)
    if (r.ok || r.stale) onClose()
    else setError(r.error)
  }
  const option = (id: string, title: string, reason: string, suggested = false) => (
    <label key={id} data-candidate={id} className={`flex cursor-pointer gap-3 rounded-xl border p-3 ${pick === id ? 'border-ink bg-neutral-bg ring-2 ring-ink' : 'border-line bg-white'}`}>
      <input type="radio" name="pick" className="mt-1 size-4 shrink-0" checked={pick === id} onChange={() => setPick(id)} />
      <span className="min-w-0 flex-1"><span className="flex flex-wrap items-center gap-1.5 font-semibold text-ink">{title}{suggested && <Badge tone="proposed" icon="spark">Gợi ý</Badge>}</span>{reason && <span className="mt-0.5 block text-[13px] leading-snug text-ink-2">{reason}</span>}</span>
    </label>
  )
  const where = `${fmtDay(row.date)}, ${row.period ? `${period(row.period).toLowerCase()}, ` : ''}lớp ${row.class_name ?? ''}`
  const label = kind === 'plan' ? 'Ghi người dự kiến' : pick === MAKEUP ? 'Chuyển sang dạy bù' : 'Phân công và báo giáo viên'
  return createPortal(
    <Dialog wide title={`${kind === 'plan' ? 'Chọn người dự kiến' : 'Phân công dạy thay'}: ${where}`} onClose={onClose} actions={<>
      <Button onClick={onClose} disabled={busy}>Để sau</Button>
      <Button v="primary" icon="check" data-action="pick_save" disabled={busy} onClick={() => void save()}>{busy ? 'Đang lưu…' : label}</Button>
    </>}>
      <div className="space-y-3">
        <p>{row.subject}. {kind === 'plan' ? 'Người dự kiến chỉ được báo sau khi đơn được duyệt.' : 'Người được chọn nhận thông báo ngay.'}</p>
        {!people.length && p?.reason && <p className="flex gap-2 rounded-xl bg-warn-bg px-3 py-2 text-[14px] text-warn-fg"><Icon n="warn" size={16} className="mt-0.5" />{p.reason}</p>}
        <fieldset className="grid gap-1.5 md:grid-cols-2"><legend className="sr-only">Người dạy thay</legend>
          {people.map((c, i) => option(c.teacher.id, c.teacher.name, c.reason ?? '', i === 0 && !!p?.teacher))}
          {makeup && option(MAKEUP, 'Lớp tự học, dạy bù sau', p?.supervisor ? `${p.supervisor.name} trống tiết, có thể trông lớp` : '')}
          {option(OTHER, 'Người khác', 'Chọn trong danh sách giáo viên của trường')}
        </fieldset>
        {pick === OTHER && <TeacherPicker label="Giáo viên" required value={other} onChange={setOther} roles={picker?.substitute_roles} campusId={picker?.campus_id} />}
        {pick === MAKEUP && <label className="grid gap-1 text-[13px] font-semibold text-ink-2">Ngày dạy bù (bỏ trống nếu chưa chọn)<input type="date" min={row.date} value={date} onChange={(e) => setDate(e.target.value)} className={`${FIELD} min-h-11`} /></label>}
        <label className="grid gap-1 text-[13px] font-semibold text-ink-2">Lý do chọn (bắt buộc nếu khác gợi ý đứng đầu)<textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} className={`${FIELD} py-2`} /></label>
        {p?.ranking_note && people.length > 0 && <p className="text-[13px]">{p.ranking_note}.</p>}
        {error && <p role="alert" className="text-[14px] font-semibold text-danger">{error}</p>}
      </div>
    </Dialog>, document.body)
}
