import { Legend, Timetable } from '../ui/Timetable'
import { EmptyState, Skeleton } from '../ui/kit'
import { ModeSwitch } from './Overview'
import { Icon } from '../ui/Icon'
import { weekLabel } from '../data/dates'
import { classes, tLabel } from '../data/school'
import { COVER_REQ } from '../data/scenario'
import { leaveOverlays, todayOverlays } from '../state/derive'
import { useStore } from '../state/store'
import { ABSENT } from '../data/scenario'

export function TimetablePage() {
  const { s, d } = useStore()
  const w = s.tt.week
  const ov = w === 0 ? todayOverlays(s) : w === 1 ? leaveOverlays(s) : undefined
  const teacher = s.role === 'teacher' // giáo viên: lịch của mình, hoặc xem lịch một lớp (trước khi nhận dạy thay)
  const mode = teacher ? (s.tt.peek ? 'class' : 'teacher') : s.tt.mode, id = teacher ? (s.tt.peek ?? ABSENT) : s.tt.subject
  return (
    <section className="surface space-y-2 p-3" aria-label="Thời khóa biểu">
      <div className="flex flex-wrap items-center gap-2 px-1">
        <h2 className="mr-auto text-lg font-bold">Thời khóa biểu</h2>
        {teacher ? <PeekSwitch /> : <ModeSwitch />}
        <div className="flex items-center gap-1" role="group" aria-label="Chuyển tuần">
          <button type="button" aria-label="Tuần trước" disabled={w <= 0} onClick={() => d({ t: 'tt', v: { week: w - 1 } })} className="grid size-10 place-items-center rounded-xl border border-line bg-white disabled:opacity-40"><Icon n="left" /></button>
          <span className="min-w-36 text-center text-[13px] font-bold">{w === 0 ? 'Tuần này' : 'Tuần sau'}<br /><span className="font-medium text-ink-2">{weekLabel(w)}</span></span>
          <button type="button" aria-label="Tuần sau" disabled={w >= 1} onClick={() => d({ t: 'tt', v: { week: w + 1 } })} className="grid size-10 place-items-center rounded-xl border border-line bg-white disabled:opacity-40"><Icon n="right" /></button>
        </div>
      </div>
      <div className="px-1"><Legend /></div>
      {s.ui === 'loading' ? <Skeleton className="h-[600px]" /> : s.ui === 'empty' ? <EmptyState title="Chưa có thời khóa biểu" text="Quản trị viên chưa nạp thời khóa biểu." /> :
        <Timetable fill={330} mode={mode} id={id} week={w} overlays={ov} caption={`Thời khóa biểu ${mode === 'class' ? 'lớp ' + id : tLabel(id)}`} />}
      <p className="px-1 text-[13px] text-ink-2">{teacher ? 'Tổng quan chỉ hiện tuần này của bạn; ở đây bạn xem tuần sau và lịch từng lớp.' : 'Chuyển tuần bằng nút mũi tên.'}</p>
    </section>
  )
}

/** Giáo viên: "Lịch của tôi" hoặc "Theo lớp" (ví dụ xem lớp được phân công dạy thay học gì hôm đó). */
function PeekSwitch() {
  const { s, d } = useStore()
  const p = s.tt.peek
  return (
    <div className="flex flex-wrap items-center gap-2">
      <div role="radiogroup" aria-label="Xem lịch" className="flex rounded-xl bg-neutral-bg p-1">
        {([[null, 'Lịch của tôi', 'user'], [p ?? COVER_REQ.cell.class, 'Theo lớp', 'grid']] as const).map(([v, l, ic]) => (
          <button key={l} type="button" role="radio" aria-checked={(p === null) === (v === null)} onClick={() => d({ t: 'tt', v: { peek: v } })} className={`flex min-h-11 items-center gap-1.5 rounded-lg px-3 text-[13px] font-bold ${(p === null) === (v === null) ? 'bg-ink text-white' : 'text-ink-2'}`}><Icon n={ic} size={15} />{l}</button>
        ))}
      </div>
      {p && <><label className="sr-only" htmlFor="tt-peek">Chọn lớp</label>
        <select id="tt-peek" value={p} onChange={(e) => d({ t: 'tt', v: { peek: e.target.value } })} className="min-h-11 rounded-xl border border-line bg-white px-3 text-sm font-semibold">{classes.map((c) => <option key={c} value={c}>Lớp {c}</option>)}</select></>}
    </div>
  )
}
