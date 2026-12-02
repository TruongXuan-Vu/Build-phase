import { Icon } from '../ui/Icon'
import { Badge, Button, Dialog, EmptyState, Skeleton } from '../ui/kit'
import { Legend, Timetable } from '../ui/Timetable'
import { ABSENT, COVER_REQ } from '../data/scenario'
import { DAY_NAMES, dateOf, fmt, periodLabel, weekLabel } from '../data/dates'
import { SUBJECTS } from '../data/subjects'
import { tLabel } from '../data/school'
import { todayOverlays } from '../state/derive'
import { useStore } from '../state/store'
import { useState } from 'react'

export const COVER_REASONS = ['Tôi bị ốm', 'Việc gia đình đột xuất', 'Trùng với việc khác của trường', 'Lý do khác']
const NOTES = ['Lớp đang học tiếp phần bài trong sách giáo khoa; cho học sinh làm bài tập cuối bài.', 'Thu vở bài tập cuối tiết nếu có, để lại trên bàn giáo viên.', 'Báo tổ trưởng nếu lớp có học sinh vắng bất thường.']

/** Yêu cầu dạy thay gửi tới giáo viên: nhận hoặc không nhận (kèm lý do). Là việc phụ của vai Giáo viên. */
export function CoverRequest({ mobile = false }: { mobile?: boolean }) {
  const { s, d } = useStore()
  const c = s.cover
  const { cell, day, from, load } = COVER_REQ
  const subj = cell.subject ? SUBJECTS[cell.subject] : null
  const when = `${DAY_NAMES[day]} ${fmt(dateOf(0, day))}, ${periodLabel(cell.period).toLowerCase()}`
  const [reason, setReason] = useState(c.reason)
  const conflict = s.ui === 'conflict'
  const badge = c.reply === 'accepted' ? <Badge tone="committed" icon="check">Bạn đã nhận</Badge> : c.reply === 'declined' ? <Badge tone="neutral">Bạn đã báo không nhận</Badge> : <Badge tone="pending" icon="clock">Chờ bạn trả lời</Badge>
  const blocked = conflict && c.reply === 'pending'
  const note = blocked ? 'Người khác đã xử lý trước bạn: tổ trưởng đã nhờ người khác cho tiết này lúc 07:20. Bạn không cần trả lời.'
    : c.reply === 'pending' ? `Tổ trưởng nhờ vì bạn trống tiết này và dạy cùng môn. Bạn đang ở ${load}/19 tiết tuần này; tiết dạy thay tính là tiết dạy thêm. Trả lời trước 17:00 hôm nay.`
    : c.reply === 'accepted' ? 'Tiết đã vào thời khóa biểu của bạn. Hết tiết, nếu bạn không báo gì, tiết sẽ tự ghi là đã dạy.'
    : `Bạn đã báo không nhận (${c.reason || COVER_REASONS[1]}). Tổ trưởng đang tìm người khác; bạn không cần làm gì thêm.`
  const peek = <Button className="!min-h-11" v="secondary" icon="grid" onClick={() => { d({ t: 'tt', v: { peek: cell.class, week: 0 } }); d({ t: 'patch', v: { view: 'timetable' } }) }}>Xem lịch lớp {cell.class}</Button>
  const actions = blocked ? null : c.reply === 'declined' ? peek : c.reply === 'pending' ? (
    <>
      {peek}
      <Button v="primary" big icon="check" onClick={() => d({ t: 'cover', v: { reply: 'accepted' } })}>Nhận dạy thay</Button>
      <Button v="secondary" big icon="hand" onClick={() => d({ t: 'cover', v: { asking: true } })}>Không nhận được</Button>
    </>
  ) : <Button className="!min-h-11" v="secondary" icon="hand" onClick={() => d({ t: 'cover', v: { asking: true } })}>Có việc đột xuất, không dạy được</Button>
  const handover = c.reply === 'accepted' && (
    <details open={mobile} className="w-full">
      <summary className="flex min-h-11 cursor-pointer items-center gap-1.5 text-[14px] font-semibold"><Icon n="book" size={16} />Ghi chú bàn giao từ {tLabel(from)}</summary>
      <ul className="mt-1 space-y-1.5 text-[14px] leading-snug text-ink-2">{NOTES.map((n) => <li key={n} className="flex gap-2"><Icon n="check" size={16} className="mt-0.5 shrink-0 text-committed" />{n}</li>)}</ul>
    </details>
  )
  return (
    <section className="surface-solid overflow-hidden" aria-labelledby="cv-h" style={{ borderTop: `6px solid ${subj?.bg ?? '#c4c9c6'}` }}>
      <div className={mobile ? 'space-y-3 p-4' : 'flex flex-wrap items-center gap-x-5 gap-y-2 px-4 py-3'}>
        <div className={mobile ? '' : 'min-w-[260px] flex-1'}>
          <div className="flex flex-wrap items-center gap-2"><p className="text-xs font-bold uppercase tracking-wide text-ink-2">Được nhờ dạy thay</p>{badge}</div>
          <h2 id="cv-h" className="mt-0.5 text-lg font-semibold leading-snug">Lớp {cell.class} · {subj?.name} · {when}</h2>
          <p className={`text-[13.5px] ${blocked ? 'font-semibold text-pending' : 'text-ink-2'}`}>Thay cho {tLabel(from)}. {note}</p>
        </div>
        {actions && <div className={`flex flex-wrap gap-2 ${mobile ? '' : 'shrink-0'}`}>{actions}</div>}
        {handover}
      </div>
      {c.asking && (
        <Dialog title="Báo không nhận dạy thay" onClose={() => d({ t: 'cover', v: { asking: false } })}
          actions={<><Button className="!min-h-11" v="secondary" onClick={() => d({ t: 'cover', v: { asking: false } })}>Quay lại</Button><Button className="!min-h-11" v="primary" disabled={!reason} onClick={() => d({ t: 'cover', v: { reply: 'declined', reason, asking: false } })}>Gửi cho tổ trưởng</Button></>}>
          <p className="mb-2 text-[14px] text-ink-2">Chọn lý do. Tổ trưởng sẽ thấy lý do này; giáo viên nhờ dạy thay thì không.</p>
          <fieldset><legend className="sr-only">Lý do</legend><div className="grid gap-1.5">{COVER_REASONS.map((r) => (
            <label key={r} className={`flex min-h-12 items-center gap-3 rounded-xl border px-3 font-semibold ${reason === r ? 'border-ink bg-neutral-bg ring-2 ring-ink' : 'border-line bg-white'}`}><input type="radio" name="cv-rs" checked={reason === r} onChange={() => setReason(r)} />{r}</label>))}</div></fieldset>
        </Dialog>
      )}
    </section>
  )
}

/** Tổng quan chỉ HIỂN THỊ và ĐIỀU HƯỚNG: báo có yêu cầu đang chờ trả lời, nút mở trang "Việc cần trả lời" (không nhận/từ chối ở đây). */
export function CoverNotice({ mobile = false }: { mobile?: boolean }) {
  const { s, d } = useStore()
  if (s.cover.reply !== 'pending' || s.ui === 'conflict') return null
  const { cell, day, from } = COVER_REQ
  return (
    <section className={`${mobile ? 'surface-solid' : 'surface'} flex flex-wrap items-center gap-3 px-4 py-3`} aria-label="Việc chờ bạn">
      <span className="grid size-10 shrink-0 place-items-center rounded-full bg-pending-bg text-pending"><Icon n="clock" size={20} /></span>
      <p className="min-w-[200px] flex-1 text-[14px] text-ink"><b>1 yêu cầu dạy thay chờ bạn trả lời</b><span className="block text-ink-2">Lớp {cell.class}, {DAY_NAMES[day]} {fmt(dateOf(0, day))} {periodLabel(cell.period).toLowerCase()} · thay cho {tLabel(from)}</span></p>
      <Button v="secondary" className="!min-h-11" onClick={() => d({ t: 'patch', v: { view: 'approve' } })}>Mở Việc cần trả lời<Icon n="right" size={16} /></Button>
    </section>
  )
}

/** Trang "Việc cần trả lời" của giáo viên: các yêu cầu gửi tới bạn cần trả lời (hiện là yêu cầu dạy thay). */
export function ApprovePage({ mobile = false }: { mobile?: boolean }) {
  const { s } = useStore()
  if (s.ui === 'loading') return <Skeleton className="h-48" />
  const n = s.cover.reply === 'pending' && s.ui !== 'conflict' ? 1 : 0
  return (
    <section className={`${mobile ? 'space-y-3' : 'surface flex flex-col gap-3 p-4'}`} aria-labelledby="ap-h">
      <h2 id="ap-h" className={`${mobile ? 'on-bg' : ''} text-lg font-semibold`}>{n ? `${n} yêu cầu chờ bạn trả lời` : 'Không còn yêu cầu nào chờ bạn'}</h2>
      <CoverRequest mobile={mobile} />
      <p className={`${mobile ? '' : 'mt-auto'} px-1 text-[13px] text-ink-2`}>Yêu cầu đã trả lời được ghi lại ở trang Lịch sử.</p>
    </section>
  )
}

/** Tổng quan của giáo viên: lịch cả tuần của chính mình là phần chính; yêu cầu dạy thay (nếu có) nằm gọn phía trên.
 *  Trạng thái đơn nghỉ KHÔNG lặp lại ở đây: đã có trang "Đơn của tôi". */
export function TeacherOverview() {
  const { s } = useStore()
  return (
    <div className="flex flex-1 flex-col gap-4">
      <CoverNotice />
      <section className="surface flex-1 p-3" aria-label="Thời khóa biểu tuần này của bạn">
        <div className="mb-2 flex flex-wrap items-center gap-2 px-1">
          <h3 className="mr-auto text-[15px] font-bold">Thời khóa biểu của bạn · tuần {weekLabel(0)}</h3>
          <Legend />
        </div>
        {s.ui === 'loading' ? <Skeleton className="h-[600px]" /> : s.ui === 'empty' ? <EmptyState title="Chưa có thời khóa biểu" text="Quản trị viên chưa nạp thời khóa biểu cho tuần này." /> :
          <Timetable fill={s.cover.reply === 'declined' || s.ui === 'conflict' ? 520 : 560} mode="teacher" id={ABSENT} week={0} overlays={todayOverlays(s)} caption={`Thời khóa biểu tuần này của ${tLabel(ABSENT)}`} />}
      </section>
    </div>
  )
}
