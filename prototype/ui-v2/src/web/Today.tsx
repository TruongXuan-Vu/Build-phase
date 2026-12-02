import { Icon } from '../ui/Icon'
import { Badge, Button, Dialog, EmptyState, Skeleton } from '../ui/kit'
import { Legend, Timetable } from '../ui/Timetable'
import { ABSENT, COVER_REQ } from '../data/scenario'
import { BELL, DAY_NAMES, dateOf, fmt, hhmm, periodLabel, weekLabel } from '../data/dates'
import { SUBJECTS } from '../data/subjects'
import { tLabel } from '../data/school'
import { handoverMissing, makeupTodo, todayOverlays } from '../state/derive'
import { useStore } from '../state/store'
import { useState } from 'react'

export const COVER_REASONS = ['Tôi bị ốm', 'Việc gia đình đột xuất', 'Trùng với việc khác của trường', 'Lý do khác']
const NOTES = ['Lớp đang học tiếp phần bài trong sách giáo khoa; cho học sinh làm bài tập cuối bài.', 'Thu vở bài tập cuối tiết nếu có, để lại trên bàn giáo viên.', 'Báo tổ trưởng nếu lớp có học sinh vắng bất thường.']

/** Tổ trưởng PHÂN CÔNG dạy thay: giáo viên xác nhận, hoặc từ chối kèm lý do (không trả lời thì coi như nhận). Là việc phụ của vai Giáo viên. */
export function CoverRequest({ mobile = false }: { mobile?: boolean }) {
  const { s, d } = useStore()
  const c = s.cover
  const { cell, day, from, load } = COVER_REQ
  const subj = cell.subject ? SUBJECTS[cell.subject] : null
  const when = `${DAY_NAMES[day]} ${fmt(dateOf(0, day))}, ${periodLabel(cell.period).toLowerCase()}`
  const [reason, setReason] = useState(c.reason)
  const conflict = s.ui === 'conflict'
  const badge = c.reply === 'accepted' ? <Badge tone="committed" icon="check">Bạn đã xác nhận</Badge> : c.reply === 'declined' ? <Badge tone="neutral">Bạn đã từ chối</Badge> : c.reply === 'exempt' ? <Badge tone="pending" icon="clock">Đã xin miễn, chờ tổ trưởng</Badge> : <Badge tone="pending" icon="clock">Chờ bạn xác nhận</Badge>
  const blocked = conflict && c.reply === 'pending'
  const note = blocked ? 'Người khác đã xử lý trước bạn: tổ trưởng đã phân công người khác cho tiết này lúc 07:20. Bạn không cần làm gì.'
    : c.reply === 'pending' ? `Tổ trưởng phân công vì bạn trống tiết này và dạy cùng môn. Bạn đang ở ${load}/19 tiết tuần này; tiết dạy thay tính là tiết dạy thêm. Không dạy được thì từ chối kèm lý do trước ${hhmm(BELL[cell.period][0])} hôm nay (24 giờ trước giờ vào tiết); không trả lời thì coi như bạn nhận.`
    : c.reply === 'accepted' ? 'Tiết đã vào thời khóa biểu của bạn. Hết tiết, nếu bạn không báo gì, tiết tự ghi là đã dạy; có sự cố thì bấm "Có việc đột xuất".'
    : c.reply === 'exempt' ? `Bạn đã xin miễn (${c.reason || COVER_REASONS[1]}). Tổ trưởng đang tìm người khác; tới khi có người, tiết vẫn ghi tên bạn. Có người thay, bạn sẽ được báo.`
    : `Bạn đã từ chối (${c.reason || COVER_REASONS[1]}). Tổ trưởng đang tìm người khác; bạn không cần làm gì thêm.`
  const peek = <Button className="!min-h-11" v="secondary" icon="grid" onClick={() => { d({ t: 'tt', v: { peek: cell.class, week: 0 } }); d({ t: 'patch', v: { view: 'timetable' } }) }}>Xem lịch lớp {cell.class}</Button>
  const actions = blocked ? null : c.reply === 'declined' || c.reply === 'exempt' ? peek : c.reply === 'pending' ? (
    <>
      {peek}
      <Button v="primary" big icon="check" onClick={() => d({ t: 'cover', v: { reply: 'accepted' } })}>Xác nhận dạy thay</Button>
      <Button v="secondary" big icon="hand" onClick={() => d({ t: 'cover', v: { asking: true } })}>Từ chối, kèm lý do</Button>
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
          <div className="flex flex-wrap items-center gap-2"><p className="text-xs font-bold uppercase tracking-wide text-ink-2">Được phân công dạy thay</p>{badge}</div>
          <h2 id="cv-h" className="mt-0.5 text-lg font-semibold leading-snug">Lớp {cell.class} · {subj?.name} · {when}</h2>
          <p className={`text-[13.5px] ${blocked ? 'font-semibold text-pending' : 'text-ink-2'}`}>Thay cho {tLabel(from)}. {note}</p>
        </div>
        {actions && <div className={`flex flex-wrap gap-2 ${mobile ? '' : 'shrink-0'}`}>{actions}</div>}
        {handover}
      </div>
      {c.asking && (
        <Dialog title={c.reply === 'accepted' ? 'Xin miễn tiết đã nhận' : 'Từ chối phân công dạy thay'} onClose={() => d({ t: 'cover', v: { asking: false } })}
          actions={<><Button className="!min-h-11" v="secondary" onClick={() => d({ t: 'cover', v: { asking: false } })}>Quay lại</Button><Button className="!min-h-11" v="primary" disabled={!reason} onClick={() => d({ t: 'cover', v: { reply: c.reply === 'accepted' ? 'exempt' : 'declined', reason, asking: false } })}>{c.reply === 'accepted' ? 'Gửi xin miễn' : 'Gửi lý do cho tổ trưởng'}</Button></>}>
          <p className="mb-2 text-[14px] text-ink-2">{c.reply === 'accepted' ? 'Bạn đã xác nhận tiết này nên tổ trưởng cần phân công người khác gấp. Chọn lý do; tổ trưởng thấy lý do, giáo viên nghỉ thì không.' : 'Chọn lý do. Tổ trưởng thấy lý do này và phân công người khác; giáo viên nghỉ thì không thấy.'}</p>
          <fieldset><legend className="sr-only">Lý do</legend><div className="grid gap-1.5">{COVER_REASONS.map((r) => (
            <label key={r} className={`flex min-h-12 items-center gap-3 rounded-xl border px-3 font-semibold ${reason === r ? 'border-ink bg-neutral-bg ring-2 ring-ink' : 'border-line bg-white'}`}><input type="radio" name="cv-rs" checked={reason === r} onChange={() => setReason(r)} />{r}</label>))}</div></fieldset>
        </Dialog>
      )}
    </section>
  )
}

/** Tổng quan chỉ HIỂN THỊ và ĐIỀU HƯỚNG: báo có tiết được phân công chờ xác nhận, nút mở trang "Việc cần trả lời" (không xác nhận/từ chối ở đây). */
export function CoverNotice({ mobile = false }: { mobile?: boolean }) {
  const { s, d } = useStore()
  if (s.cover.reply !== 'pending' || s.ui === 'conflict') return null
  const { cell, day, from } = COVER_REQ
  return (
    <section className={`${mobile ? 'surface-solid' : 'surface'} flex flex-wrap items-center gap-3 px-4 py-3`} aria-label="Việc chờ bạn">
      <span className="grid size-10 shrink-0 place-items-center rounded-full bg-pending-bg text-pending"><Icon n="clock" size={20} /></span>
      <p className="min-w-[200px] flex-1 text-[14px] text-ink"><b>1 tiết dạy thay được phân công, chờ bạn xác nhận</b><span className="block text-ink-2">Lớp {cell.class}, {DAY_NAMES[day]} {fmt(dateOf(0, day))} {periodLabel(cell.period).toLowerCase()} · thay cho {tLabel(from)}</span></p>
      <Button v="secondary" className="!min-h-11" onClick={() => d({ t: 'patch', v: { view: 'approve' } })}>Mở Việc cần trả lời<Icon n="right" size={16} /></Button>
    </section>
  )
}

/** Trang "Việc cần trả lời" của giáo viên: các yêu cầu gửi tới bạn cần trả lời (hiện là yêu cầu dạy thay). */
export function ApprovePage({ mobile = false }: { mobile?: boolean }) {
  const { s, d } = useStore()
  if (s.ui === 'loading') return <Skeleton className="h-48" />
  const mk = makeupTodo(s), ho = s.leave.phase === 'committed' ? handoverMissing(s) : 0
  const n = (s.cover.reply === 'pending' && s.ui !== 'conflict' ? 1 : 0) + (mk ? 1 : 0) + (ho ? 1 : 0)
  const openLeave = () => { d({ t: 'patch', v: { view: 'leave', chatOpen: false } }); d({ t: 'leave', v: { detail: 'current' } }) }
  const todo = (icon: string, title: string, text: string) => (
    <div className={`${mobile ? 'surface-solid' : 'rounded-xl border border-line bg-white'} flex flex-wrap items-center gap-3 px-4 py-3`}>
      <span className="grid size-10 shrink-0 place-items-center rounded-full bg-pending-bg text-pending"><Icon n={icon} size={20} /></span>
      <p className="min-w-[200px] flex-1 text-[14px] text-ink"><b>{title}</b><span className="block text-ink-2">{text}</span></p>
      <Button v="secondary" className="!min-h-11" onClick={openLeave}>Mở đơn<Icon n="right" size={16} /></Button>
    </div>
  )
  return (
    <section className={`${mobile ? 'space-y-3' : 'surface flex flex-col gap-3 p-4'}`} aria-labelledby="ap-h">
      <h2 id="ap-h" className={`${mobile ? 'on-bg' : ''} text-lg font-semibold`}>{n ? `${n} việc chờ bạn` : 'Không còn việc nào chờ bạn'}</h2>
      <CoverRequest mobile={mobile} />
      {mk > 0 && todo('calendar', `Hẹn giờ dạy bù cho ${mk} tiết`, 'Đơn nghỉ đã duyệt, tiết này để dạy bù nhưng chưa có giờ.')}
      {ho > 0 && todo('book', `Viết ghi chú bàn giao cho ${ho} tiết`, 'Người dạy thay cần biết dạy tiếp phần nào. Trợ lý soạn được từ giáo án.')}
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
          <Timetable fill={s.cover.reply === 'declined' || s.cover.reply === 'exempt' || s.ui === 'conflict' ? 520 : 560} mode="teacher" id={ABSENT} week={0} overlays={todayOverlays(s)} caption={`Thời khóa biểu tuần này của ${tLabel(ABSENT)}`} />}
      </section>
    </div>
  )
}
