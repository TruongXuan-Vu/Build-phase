import { useState } from 'react'
import { Icon } from '../ui/Icon'
import { Badge, Banner, Button, Dialog } from '../ui/kit'
import { TODAY_COMMITTED, TODAY_PKG, openSlots, type OpenSlot } from '../data/scenario'
import { BELL, DAY_NAMES, hhmm, periodLabel } from '../data/dates'
import { useNow } from '../ui/useNow'
import { SUBJECTS } from '../data/subjects'
import { SELF, tLabel } from '../data/school'
import { coverOpen, useStore } from '../state/store'

/** Trang "Đơn trong tổ" của tổ trưởng, nằm TRÊN CÙNG vì gấp nhất: tiết cần người.
 *  Quy tắc: tổ trưởng luôn PHÂN CÔNG. Tiết hôm nay (gấp): người được phân công nhận báo ngay. Tiết ngày khác: người được phân công có thể từ chối kèm lý do; không trả lời thì coi như nhận.
 *  Việc CHỌN người làm ở đây; Lịch sử chỉ xem lại và dẫn tới đây. */
function countdown(period: number, now: number) {
  const [a, b] = BELL[period]
  if (now >= b) return { text: 'Tiết đã qua', late: true }
  if (now >= a) return { text: `Đang diễn ra, còn ${b - now} phút`, late: true }
  const m = a - now
  return { text: m < 60 ? `Còn ${m} phút nữa vào tiết` : `Còn ${Math.floor(m / 60)} giờ ${m % 60} phút nữa vào tiết`, late: m <= 30 }
}
/** Tiết hôm nay đã có người: trạng thái theo giờ (sắp dạy, đang dạy, đã dạy). Hết tiết không ai báo gì thì tự ghi "đã dạy".
 *  Người thay không có mặt thì tổ trưởng báo vắng, tiết quay lại "Tiết cần người" để phân công gấp. */
export function TodayStatus() {
  const { s, d } = useStore()
  const now = useNow()
  const rows = TODAY_PKG.filter((p) => (TODAY_COMMITTED.has(p.key) || s.picks[p.key]) && !s.noshow[p.key])
  if (!rows.length || s.ui === 'empty') return null
  return (
    <section className="surface p-4" aria-labelledby="ts-h">
      <h2 id="ts-h" className="mb-2 text-lg font-semibold">Hôm nay đã bố trí</h2>
      <ul className="space-y-2">
        {rows.map((p) => {
          const plan = p.plans.find((x) => x.kind === p.recommended) ?? p.plans[0]
          const who = s.picks[p.key] === SELF ? '' : s.picks[p.key] ?? plan.who
          const [a, b] = BELL[p.cell.period]
          const st = now >= b ? { t: 'Đã dạy (tự ghi)', tone: 'committed' as const } : now >= a ? { t: 'Đang dạy', tone: 'info' as const } : { t: `Sắp dạy, vào lúc ${hhmm(a)}`, tone: 'neutral' as const }
          return (
            <li key={p.key} className="flex flex-wrap items-center gap-3 rounded-xl border border-line bg-white px-3 py-2.5">
              <p className="min-w-[220px] flex-1 text-[15px] text-ink"><b>Lớp {p.cell.class} · {periodLabel(p.cell.period)}</b><span className="block text-[13.5px] text-ink-2">{plan.kind === 'swap' ? 'Đổi tiết với' : plan.kind === 'makeup' ? 'Coi lớp:' : 'Dạy thay:'} {who ? tLabel(who) : 'tự học'}</span></p>
              <Badge tone={st.tone} icon={st.tone === 'committed' ? 'check' : 'clock'}>{st.t}</Badge>
              {now < b && <Button v="secondary" icon="warn" className="!min-h-11" onClick={() => d({ t: 'patch', v: { noshow: { ...s.noshow, [p.key]: true }, picks: Object.fromEntries(Object.entries(s.picks).filter(([k]) => k !== p.key)) } })}>Báo người thay vắng</Button>}
            </li>
          )
        })}
      </ul>
    </section>
  )
}

export function OpenSlots() {
  const { s, d } = useStore()
  const slots = s.ui === 'empty' ? [] : openSlots(coverOpen(s), s.noshow)
  const [open, setOpen] = useState<OpenSlot | null>(null)
  const [who, setWho] = useState('')
  if (!slots.length) return null
  const conflict = s.ui === 'conflict'
  const now = useNow()
  const done = (k: string) => !!s.picks[k] || !!s.asks[k]
  const left = slots.filter((x) => !done(x.key)).length
  const firstOpen = slots.find((x) => !done(x.key))?.key // chỉ MỘT nút đen trên màn
  return (
    <section className="surface p-4" aria-labelledby="os-h">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h2 id="os-h" className="mr-auto text-lg font-semibold">Tiết cần người</h2>
        <Badge tone={left ? 'pending' : 'committed'} icon={left ? 'warn' : 'check'}>{left ? `${left} tiết chưa có người` : 'Đã đủ người'}</Badge>
      </div>
      {conflict && <Banner tone="pending" title="Người khác đã xử lý trước bạn">Tổ trưởng khác đã chọn người cho tiết hôm nay lúc 07:20. Các nút đã khóa.</Banner>}
      <ul className="mt-2 space-y-2">
        {slots.map((x) => {
          const pk = s.picks[x.key], ask = s.asks[x.key]
          const cd = x.urgent ? countdown(x.cell.period, now) : null
          const subj = x.cell.subject ? SUBJECTS[x.cell.subject] : null
          return (
            <li key={x.key} className="flex flex-wrap items-center gap-3 rounded-xl border border-line bg-white px-3 py-2.5" style={{ borderLeft: `6px solid ${subj?.bg ?? '#c4c9c6'}` }}>
              <div className="min-w-[220px] flex-1">
                <p className="text-[15px] font-semibold text-ink">Lớp {x.cell.class} · {subj?.name} · {periodLabel(x.cell.period)} {x.date} ({DAY_NAMES[x.cell.day]})</p>
                <p className="text-[13.5px] text-ink-2">{x.key === 'coverReq' ? (s.cover.reply === 'exempt' ? `${tLabel(x.absent)} nghỉ; người đã nhận dạy thay xin miễn (${s.cover.reason || 'việc đột xuất'})` : `${tLabel(x.absent)} nghỉ; giáo viên được phân công đã từ chối (${s.cover.reason || 'có lý do'})`) : s.noshow[x.key] ? `${tLabel(x.absent)} nghỉ ốm; người được phân công không có mặt` : `${tLabel(x.absent)} nghỉ ốm`}</p>
                {cd && !pk && <p className={`mt-0.5 flex items-center gap-1 text-[13.5px] font-semibold ${cd.late ? 'text-danger' : 'text-pending'}`}><Icon n="clock" size={14} />{cd.text}</p>}
              </div>
              {pk === SELF ? <Badge tone="pending" icon="clock">Đã ghi nhận lớp tự học · cần hẹn dạy bù</Badge> : pk ? <Badge tone="committed" icon="check">Đã phân công: {tLabel(pk)}</Badge> : ask ? <Badge tone="pending" icon="clock">Đã phân công {tLabel(ask)}, chờ xác nhận</Badge> : null}
              {cd?.text === 'Tiết đã qua' && !pk
                ? <Button v={x.key === firstOpen ? 'primary' : 'secondary'} icon="check" className="!min-h-11" disabled={conflict} onClick={() => d({ t: 'patch', v: { picks: { ...s.picks, [x.key]: SELF } } })}>Ghi nhận lớp tự học</Button>
                : pk === SELF ? null : <Button v={!done(x.key) && x.key === firstOpen ? 'primary' : 'secondary'} icon="users" className="!min-h-11" disabled={conflict} onClick={() => { setOpen(x); setWho(pk ?? ask ?? x.candidates[0]?.id ?? '') }}>{pk || ask ? 'Đổi người' : x.urgent ? 'Phân công (gấp)' : 'Phân công'}</Button>}
            </li>
          )
        })}
      </ul>
      {open && (
        <Dialog wide title={`Phân công dạy thay · lớp ${open.cell.class} · ${periodLabel(open.cell.period)} ${open.date}`} onClose={() => setOpen(null)}
          actions={<><Button v="secondary" onClick={() => setOpen(null)}>Hủy</Button>{open.urgent
            ? <Button v="primary" icon="check" disabled={!who} onClick={() => { d({ t: 'patch', v: { picks: { ...s.picks, [open.key]: who } } }); setOpen(null) }}>Phân công và báo giáo viên</Button>
            : <Button v="primary" icon="send" disabled={!who} onClick={() => { d({ t: 'patch', v: { asks: { ...s.asks, [open.key]: who } } }); setOpen(null) }}>Phân công và báo giáo viên</Button>}</>}>
          <p className="mb-2 text-[14px] text-ink-2">{open.urgent
            ? 'Tiết hôm nay, không kịp chờ: người được chọn nhận thông báo ngay và tiết vào lịch của họ.'
            : 'Tiết chưa gấp: người được chọn nhận thông báo phân công. Họ có thể từ chối kèm lý do chậm nhất 24 giờ trước giờ vào tiết; từ chối thì tiết quay lại đây, không trả lời thì coi như nhận.'} Trợ lý xếp theo: trống tiết, đúng chuyên môn, còn dưới định mức 19 tiết, cùng cơ sở. Người đầu danh sách là gợi ý.</p>
          <fieldset><legend className="sr-only">Người dạy thay</legend>
            <div className="grid gap-1.5 md:grid-cols-2">{open.candidates.map((c, i) => (
              <label key={c.id} className={`flex cursor-pointer gap-3 rounded-xl border p-3 ${who === c.id ? 'border-ink bg-neutral-bg ring-2 ring-ink' : 'border-line bg-white'}`}>
                <input type="radio" name="os-who" className="mt-1" checked={who === c.id} onChange={() => setWho(c.id)} />
                <span className="min-w-0 flex-1">
                  <span className="flex flex-wrap items-center gap-1.5 font-semibold text-ink">{tLabel(c.id)}{i === 0 && <Badge tone="proposed" icon="spark">Gợi ý</Badge>}</span>
                  <span className="block text-[13px] text-ink-2">{c.reasons.slice(0, 3).join(' · ')}</span>
                  {c.warnings.map((w) => <span key={w} className="mt-0.5 flex gap-1 text-[13px] font-semibold text-warn-fg"><Icon n="warn" size={14} className="mt-0.5 shrink-0" />{w}</span>)}
                </span>
              </label>))}</div>
          </fieldset>
        </Dialog>
      )}
    </section>
  )
}
