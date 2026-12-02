import { useState } from 'react'
import { createPortal } from 'react-dom'
import { api } from '../api/client.ts'
import { useApi } from '../api/queries.ts'
import { fmtDay } from '../data/dates'
import { usePeriodLabel } from '../state/school'
import { Button, Dialog } from '../ui/kit'
import { Loaded } from '../ui/Query'
import { FIELD } from './Inputs'
import { useWrite } from './useWrite'

export function MakeupSlot({ periodId, className, onClose }: { periodId: string; className: string; onClose: () => void }) {
  const period = usePeriodLabel()
  const { busy, write } = useWrite()
  const path = { period_id: periodId }
  const q = useApi('/api/v1/cover/periods/{period_id}/makeup-options', { path })
  const [pick, setPick] = useState('')
  const [error, setError] = useState('')
  const label = (date: string, n: number) => `${fmtDay(date)}, ${period(n).toLowerCase()}`
  const save = async () => {
    const [date, n] = pick.split('|')
    const r = await write(() => api.put('/api/v1/cover/periods/{period_id}/makeup-slot', { path, json: { date, period: Number(n) } }), `Đã hẹn dạy bù lớp ${className}: ${label(date, Number(n))}.`)
    if (r.ok || r.stale) onClose()
    else setError(r.error)
  }
  return createPortal(
    <Dialog title={`Hẹn giờ dạy bù lớp ${className}`} onClose={onClose} actions={<>
      <Button onClick={onClose} disabled={busy}>Để sau</Button>
      <Button v="primary" data-action="makeup_save" disabled={busy || !pick} onClick={() => void save()}>{busy ? 'Đang lưu…' : 'Hẹn giờ này'}</Button>
    </>}>
      <Loaded q={q} label="giờ dạy bù" height="h-11">{(options) => options.length ? (
        <label className="grid gap-1 text-[13px] font-semibold text-ink-2">Giờ bạn và lớp cùng trống
          <select value={pick} onChange={(e) => setPick(e.target.value)} className={`${FIELD} min-h-11`}>
            <option value="">Chọn…</option>
            {options.map((o) => <option key={`${o.date}|${o.period}`} value={`${o.date}|${o.period}`}>{label(o.date, o.period)}</option>)}
          </select>
        </label>
      ) : <p>Không có giờ nào bạn và lớp cùng trống trong thời gian tới.</p>}</Loaded>
      {error && <p role="alert" className="mt-2 text-[14px] font-semibold text-danger">{error}</p>}
    </Dialog>, document.body)
}
