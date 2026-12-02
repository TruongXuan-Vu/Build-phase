import { Icon } from '../ui/Icon'
import { Badge, Button } from '../ui/kit'
import { HANDOVER_SAMPLE, pkg, useStore } from '../state/store'
import { makeupRows } from '../state/derive'
import { makeupOptions } from '../data/scenario'
import { periodLabel, weekLabel } from '../data/dates'
import { SUBJECTS } from '../data/subjects'
import { slotLabel } from './PlanPanel'

/** Ghi chú bàn giao người nghỉ viết cho từng tiết. Trợ lý tách bản nháp từ giáo án; người nghỉ xem lại rồi mới lưu.
 *  Người dạy thay chỉ thấy ghi chú sau khi đơn được duyệt. */
export function HandoverSection() {
  const { s, d } = useStore()
  const L = s.leave
  const P = pkg(s)
  if (!P.length) return null
  const filled = P.filter((p) => L.handover[p.key]?.trim()).length
  const set = (k: string, v: string) => d({ t: 'leave', v: { handover: { ...L.handover, [k]: v } } })
  return (
    <section aria-labelledby="ho-h" className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <h3 id="ho-h" className="mr-auto text-[15px] font-semibold text-ink">Ghi chú bàn giao cho người dạy thay · {filled}/{P.length} tiết</h3>
        <label className="inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-xl border border-btn-glass bg-white px-3 text-[13.5px] font-semibold text-ink focus-within:ring-2 focus-within:ring-ink">
          <Icon n="spark" size={16} />Trợ lý soạn từ giáo án
          <input type="file" accept=".doc,.docx,.pdf,image/*" className="sr-only" onChange={(e) => { if (e.target.files?.[0]) d({ t: 'leave', v: { handoverDraft: true, handover: Object.fromEntries(P.map((p) => [p.key, L.handover[p.key]?.trim() || HANDOVER_SAMPLE(p.cell.class)])) } }) }} />
        </label>
      </div>
      {L.handoverDraft && (
        <p className="flex flex-wrap items-center gap-2 rounded-lg bg-proposed-bg px-3 py-2 text-[13.5px] text-proposed-fg">
          <Icon n="spark" size={15} /><span className="flex-1"><b>Bản nháp trợ lý tách từ giáo án.</b> Bạn đọc lại, sửa nếu cần rồi bấm Lưu; chưa lưu thì người dạy thay chưa thấy.</span>
          <Button v="secondary" className="!min-h-11" icon="check" onClick={() => d({ t: 'leave', v: { handoverDraft: false } })}>Lưu ghi chú</Button>
        </p>
      )}
      <ul className="space-y-2">
        {P.map((p) => (
          <li key={p.key}>
            <label className="grid gap-1 text-[13px] font-semibold text-ink-2">{periodLabel(p.cell.period)} · Lớp {p.cell.class} · {p.cell.subject ? SUBJECTS[p.cell.subject].short : ''}
              <textarea rows={2} value={L.handover[p.key] ?? ''} onChange={(e) => set(p.key, e.target.value)} placeholder="Ví dụ: tiếp bài 12, cho làm bài tập 3 trang 45" className="rounded-xl border border-input-edge bg-white px-3 py-2 text-[14px] font-normal text-ink" />
            </label>
          </li>
        ))}
      </ul>
      <p className="text-[13px] text-ink-2">{L.phase === 'committed' ? 'Người dạy thay đã thấy ghi chú đã lưu; bạn sửa thì họ thấy bản mới.' : 'Người dạy thay thấy ghi chú khi đơn được duyệt.'}</p>
    </section>
  )
}

/** Theo dõi dạy bù sau khi duyệt: hẹn giờ nếu chưa có, đổi giờ, xem đã dạy bù chưa. */
export function MakeupSection() {
  const { s, d } = useStore()
  const rows = makeupRows(s)
  if (!rows.length) return null
  return (
    <section aria-labelledby="mk-h" className="space-y-2">
      <h3 id="mk-h" className="text-[15px] font-semibold text-ink">Dạy bù</h3>
      <ul className="divide-y divide-divider rounded-xl border border-line bg-white">
        {rows.map(({ pp, slot, done }) => (
          <li key={pp.key} className="flex flex-wrap items-center gap-x-3 gap-y-1.5 px-3 py-2.5">
            <span className="min-w-[180px] flex-1 text-[14px] font-semibold text-ink">{periodLabel(pp.cell.period)} · Lớp {pp.cell.class}</span>
            {done ? <Badge tone="committed" icon="check">Đã dạy bù {slot ? slotLabel(slot) : ''}</Badge>
              : slot ? <Badge tone="info" icon="calendar">Hẹn dạy bù {slotLabel(slot)}</Badge>
              : <Badge tone="pending" icon="clock">Chưa hẹn giờ</Badge>}
            {!done && (
              <label className="flex w-full items-center gap-2 text-[13px] text-ink-2 sm:w-auto">{slot ? 'Đổi giờ' : 'Hẹn giờ'}
                <select value="" onChange={(e) => e.target.value && d({ t: 'makeupAt', key: pp.key, slot: e.target.value })} className="min-h-11 flex-1 rounded-xl border border-input-edge bg-white px-2 text-[14px] text-ink sm:flex-none">
                  <option value="">Chọn giờ bạn và lớp cùng trống</option>
                  {[1, 2].map((w) => { const g = makeupOptions(pp).filter((o) => o.startsWith(`${w}|`)); return g.length ? <optgroup key={w} label={w === 1 ? `Tuần nghỉ (${weekLabel(1)})` : `Tuần sau (${weekLabel(2)})`}>{g.map((o) => <option key={o} value={o}>{slotLabel(o)}</option>)}</optgroup> : null })}
                </select>
              </label>
            )}
          </li>
        ))}
      </ul>
      <p className="text-[13px] text-ink-2">Giờ dạy bù báo cho lớp và tổ trưởng. Hết giờ dạy bù, nếu bạn không báo gì, tiết tự ghi là đã dạy bù.</p>
    </section>
  )
}
