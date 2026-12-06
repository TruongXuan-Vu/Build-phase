import { useState } from 'react'
import { api } from '../api/client.ts'
import { useApi } from '../api/queries.ts'
import type { DataChangeRow } from '../api/types.ts'
import { ActionBar } from '../cards/Actions'
import { FIELD } from '../cards/Inputs'
import { useWrite } from '../cards/useWrite'
import { addDays, DAY_NAMES, fmtAt, fmtDate, mondayOf, weekdayOf } from '../data/dates'
import { useNow, usePeriodLabel, useSchool } from '../state/school'
import { Icon } from '../ui/Icon'
import { Badge, Banner, Button, EmptyState, type Tone } from '../ui/kit'
import { Loaded } from '../ui/Query'
import { useNames } from './OpenPeriods'

interface Checks { can_apply?: boolean; problems?: string[]; warnings?: string[] }
type Kind = 'text' | 'move_period' | 'add_teacher'
type Body = NonNullable<Parameters<typeof api.post<'/api/v1/data-changes'>>[1]>['json']

const STATUS: Record<string, [string, Tone]> = { proposed: ['Chờ bạn xem', 'proposed'], applied: ['Đã áp dụng', 'committed'], reverted: ['Đã hoàn tác', 'neutral'], discarded: ['Đã bỏ', 'neutral'] }
const label = 'grid gap-1 text-sm font-semibold text-ink-2'
const input = `${FIELD} min-h-11`

function Diff({ c }: { c: DataChangeRow }) {
  return (
    <ul className="space-y-2">
      {c.diff.map((d, i) => (
        <li key={i} className="grid gap-2 md:grid-cols-[1fr_auto_1fr] md:items-center">
          <p className="rounded-lg bg-neutral-bg p-2.5 text-sm"><span className="block text-xs font-semibold text-ink-2">Trước</span>{d.before || 'Chưa có'}</p>
          <Icon n="right" className="hidden text-ink-3 md:block" />
          <p className="rounded-lg bg-ok-bg p-2.5 text-sm text-ok-fg"><span className="block text-xs font-semibold">Sau</span>{d.after}</p>
        </li>
      ))}
    </ul>
  )
}

function ChangeCard({ c, appliedBy }: { c: DataChangeRow; appliedBy: string }) {
  const checks = c.checks as Checks
  const act = (id: 'apply' | 'discard' | 'revert', text: string, kind: 'primary' | 'secondary', confirm: [string, string] | null, disabled?: string) => ({
    id, label: text, kind, method: 'POST' as const, path: `/api/v1/data-changes/${c.id}/${id}`, body_template: { version: c.version }, inputs: [],
    confirm: confirm && { title: confirm[0], consequence: confirm[1], irreversible: false }, disabled_reason: disabled,
  })
  const [text, tone] = STATUS[c.status] ?? [c.status, 'neutral']
  const actions = c.status === 'proposed'
    ? [act('apply', 'Áp dụng thay đổi', 'primary', ['Áp dụng thay đổi này?', `Thời khóa biểu đổi từ ${fmtDate(c.effective_from)}. Các giáo viên liên quan được báo. Hoàn tác được tới trước ngày đó.`], checks.can_apply === false ? 'Còn chỗ trùng hoặc sai ở trên' : undefined), act('discard', 'Bỏ', 'secondary', null)]
    : c.can_revert ? [act('revert', 'Hoàn tác', 'secondary', ['Hoàn tác thay đổi này?', 'Thời khóa biểu trở lại như trước và các giáo viên liên quan được báo.'])] : []
  return (
    <article data-change={c.status} className={`space-y-3 rounded-xl border bg-white p-3 ${c.status === 'proposed' ? 'border-2 border-ink' : 'border-line'}`}>
      <p className="flex flex-wrap items-center gap-2 text-sm font-semibold text-ink"><Badge tone={tone}>{text}</Badge>Hiệu lực từ {DAY_NAMES[weekdayOf(c.effective_from)]} {fmtDate(c.effective_from)}</p>
      <Diff c={c} />
      {c.reason && <p className="whitespace-pre-wrap break-words text-sm"><strong>Lý do thay đổi</strong><br />{c.reason}</p>}
      {c.applied_at && <p className="text-sm text-ink-2">Đã áp dụng lúc {fmtAt(c.applied_at)}{appliedBy && ` · ${appliedBy}`}</p>}
      {c.status === 'proposed' && (
        <ul className="space-y-1 text-sm text-ink">
          {(checks.problems ?? []).map((x) => <li key={x} className="flex gap-1.5 text-danger"><Icon n="x" size={16} className="mt-0.5" />{x}</li>)}
          {(checks.warnings ?? []).map((x) => <li key={x} className="flex gap-1.5 text-warn-fg"><Icon n="warn" size={16} className="mt-0.5" />{x}</li>)}
          {!checks.problems?.length && !checks.warnings?.length && <li className="flex gap-1.5 text-ok-fg"><Icon n="check" size={16} className="mt-0.5" />Không trùng giờ, không vượt định mức</li>}
        </ul>
      )}
      <ActionBar actions={actions} />
    </article>
  )
}

function SlotSelect({ classId, weekOf, value, onChange }: { classId: string; weekOf: string; value: string; onChange: (v: string) => void }) {
  const period = usePeriodLabel()
  const { data, error } = useApi('/api/v1/timetable', { query: { week_of: mondayOf(weekOf), class_id: classId } })
  const slots = [...new Map((data?.slots ?? []).map((s) => [`${weekdayOf(s.date)}|${s.period}|${s.subject}`, s]))].sort()
  return (
    <select className={input} value={value} disabled={!data} onChange={(e) => onChange(e.target.value)}>
      <option value="">{data ? 'Chọn…' : error ? 'Chưa tải được lịch lớp' : 'Đang tải…'}</option>
      {slots.map(([k, s]) => <option key={k} value={k}>{DAY_NAMES[weekdayOf(s.date)]}, {period(s.period).toLowerCase()}: {s.subject}</option>)}
    </select>
  )
}

function Compose() {
  const school = useSchool().data
  const { iso: today } = useNow()
  const { busy, write } = useWrite()
  const tomorrow = addDays(today, 1)
  const [kind, setKind] = useState<Kind>('text')
  const [error, setError] = useState('')
  const [text, setText] = useState('')
  const [reason, setReason] = useState('')
  const [from, setFrom] = useState(tomorrow)
  const [classId, setClassId] = useState('')
  const [slot, setSlot] = useState('')
  const [to, setTo] = useState('')
  const [person, setPerson] = useState({ name: '', department: '', email: '' })
  const body = (): Body | string => {
    if (kind === 'text') return text.trim() ? { text: text.trim() } : 'Viết thay đổi bạn muốn.'
    if (!from) return 'Chọn ngày hiệu lực.'
    if (kind === 'add_teacher') return person.name.trim() && person.department.trim() ? { kind, effective_from: from, name: person.name.trim(), department: person.department.trim(), ...(person.email.trim() ? { email: person.email.trim() } : {}) } : 'Ghi tên và tổ của giáo viên mới.'
    if (!classId || !slot || !to) return 'Chọn lớp, tiết đang có và giờ mới.'
    const [weekday, n, subject] = slot.split('|'), [newDay, newN] = to.split('|')
    return { kind, effective_from: from, class_id: classId, subject, weekday: Number(weekday), period: Number(n), new_weekday: Number(newDay), new_period: Number(newN) }
  }
  const preview = async () => {
    setError('')
    const json = body()
    if (typeof json === 'string') return setError(json)
    const payload = { ...json, reason: reason.trim() || undefined }
    const r = await write(() => api.post('/api/v1/data-changes', { json: payload }), 'Đã soạn thay đổi. Xem trước rồi mới áp dụng.')
    if (r.ok) {
      setText('')
      setReason('')
    } else setError(r.error)
  }
  const pick = (k: Kind) => { setKind(k); setError('') }
  return (
    <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); void preview() }}>
      <div role="radiogroup" aria-label="Loại thay đổi" className="flex flex-wrap gap-1 rounded-xl bg-neutral-bg p-1">
        {([['text', 'Đổi giáo viên dạy'], ['move_period', 'Đổi giờ một tiết'], ['add_teacher', 'Thêm giáo viên']] as const).map(([k, l]) => <button key={k} type="button" role="radio" aria-checked={kind === k} onClick={() => pick(k)} className={`min-h-11 flex-1 whitespace-nowrap rounded-lg px-3 text-sm font-bold ${kind === k ? 'bg-btn-primary text-white' : 'text-ink-2'}`}>{l}</button>)}
      </div>
      {kind === 'text' ? (
        <label className={label}>Viết một câu<input className={input} value={text} data-field="change_text" onChange={(e) => setText(e.target.value)} placeholder="Từ 14/12, Toán lớp 6A chuyển cho Nguyễn Văn A" /></label>
      ) : (
        <div className="grid gap-3 md:grid-cols-2">
          <label className={label}>Hiệu lực từ<input type="date" className={input} min={tomorrow} value={from} onChange={(e) => setFrom(e.target.value)} /></label>
          {kind === 'move_period' ? (
            <>
              <label className={label}>Lớp<select className={input} value={classId} onChange={(e) => { setClassId(e.target.value); setSlot('') }}><option value="">Chọn…</option>{school?.classes.map((c) => <option key={c} value={c}>Lớp {c}</option>)}</select></label>
              <label className={label}>Tiết đang có{classId ? <SlotSelect classId={classId} weekOf={from || tomorrow} value={slot} onChange={setSlot} /> : <select className={input} disabled><option>Chọn lớp trước</option></select>}</label>
              <label className={label}>Chuyển sang<select className={input} value={to} onChange={(e) => setTo(e.target.value)}><option value="">Chọn…</option>{school?.days.map((d) => <optgroup key={d} label={DAY_NAMES[d]}>{school.periods.map((p) => <option key={p.period} value={`${d}|${p.period}`}>{DAY_NAMES[d]}, {p.label.toLowerCase()}</option>)}</optgroup>)}</select></label>
            </>
          ) : (
            <>
              <label className={label}>Họ tên<input className={input} value={person.name} onChange={(e) => setPerson({ ...person, name: e.target.value })} /></label>
              <label className={label}>Tổ<input className={input} value={person.department} onChange={(e) => setPerson({ ...person, department: e.target.value })} /></label>
              <label className={label}>Email đăng nhập (không bắt buộc)<input type="email" className={input} value={person.email} onChange={(e) => setPerson({ ...person, email: e.target.value })} /></label>
            </>
          )}
        </div>
      )}
      <label className={label}>Lý do thay đổi (không bắt buộc)
        <textarea className={input} rows={2} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Ví dụ: Cập nhật phân công chuyên môn theo kế hoạch mới" />
        <span className="font-normal">Chỉ người có quyền xem hồ sơ thay đổi mới thấy lý do này.</span>
      </label>
      {error && <p role="alert" className="text-sm font-semibold text-danger">{error}</p>}
      <Button v="primary" icon="eye" type="submit" data-action="change_preview" disabled={busy}>{busy ? 'Đang kiểm tra…' : 'Xem trước'}</Button>
    </form>
  )
}

export function DataPage() {
  const q = useApi('/api/v1/data-changes')
  const nameOf = useNames()
  return (
    <div className="flex flex-col gap-3">
      <section className="surface space-y-3 p-4" aria-labelledby="dc-h">
        <h2 id="dc-h" className="text-xl font-semibold">Sửa thời khóa biểu và giáo viên</h2>
        <p className="text-sm text-ink-2">Hệ thống soạn thay đổi và kiểm tra trùng giờ, định mức. Chỉ áp dụng khi bạn đồng ý, và hoàn tác được tới trước ngày hiệu lực.</p>
        <Compose />
      </section>
      <Loaded q={q} label="các thay đổi" height="h-60">{(all) => {
        const open = all.filter((c) => c.status === 'proposed'), past = all.filter((c) => c.status !== 'proposed')
        if (!all.length) return <EmptyState icon="file" title="Chưa có thay đổi nào" text="Thay đổi bạn soạn sẽ hiện ở đây để xem trước." />
        return (
          <section className="surface space-y-3 p-4" aria-label="Các thay đổi">
            {open.map((c) => <ChangeCard key={c.id} c={c} appliedBy={nameOf(c.applied_by)} />)}
            {past.length > 0 && <h3 className="pt-1 text-sm font-bold text-ink-3">Đã xử lý</h3>}
            {past.map((c) => <ChangeCard key={c.id} c={c} appliedBy={nameOf(c.applied_by)} />)}
          </section>
        )
      }}</Loaded>
    </div>
  )
}

export function ChangeNotices() {
  const { data } = useApi('/api/v1/data-changes/notices')
  return data?.map((c) => <Banner key={c.id} tone="info" title={`Thời khóa biểu đổi từ ${fmtDate(c.effective_from)}`}>{c.diff.map((d) => d.after).join('; ')}</Banner>)
}
