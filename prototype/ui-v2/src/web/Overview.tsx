import { isBGH } from '../data/types'
import { Icon } from '../ui/Icon'
import { Badge, EmptyState, Skeleton } from '../ui/kit'
import { Legend, Timetable } from '../ui/Timetable'
import { classes, teachers, tLabel } from '../data/school'
import { TODAY_ABSENT, TODAY_COMMITTED, TODAY_PKG } from '../data/scenario'
import { SUBJECTS } from '../data/subjects'
import { periodLabel, weekLabel } from '../data/dates'
import { todayOverlays } from '../state/derive'
import { useStore } from '../state/store'
import type { Role } from '../data/types'
import { TeacherOverview } from './Today'

export function Briefing({ role }: { role: Role }) {
  const { s } = useStore()
  const isDone = (k: string) => TODAY_COMMITTED.has(k) || !!s.picks[k]
  const open = TODAY_PKG.filter((p) => !isDone(p.key))
  const lines: Record<string, { head: string; sub: string }> = {
    teacher: { head: 'Hôm nay bạn có 3 tiết, không có tiết dạy thay', sub: 'Tuần sau bạn chưa nghỉ ngày nào. Cần xin nghỉ, bạn chỉ cần nói với trợ lý một câu.' },
    head: { head: `${TODAY_PKG.length} tiết hôm nay cần người, ${open.length} chưa chốt`, sub: `Trợ lý đã nhắc các giáo viên được bố trí. Còn ${open.length} tiết chờ bạn chọn người.` },
    vice: { head: 'Chưa có gói nào chờ bạn duyệt', sub: `Hôm nay có ${TODAY_PKG.length} tiết thay người, ${open.length} tiết chưa chốt do tổ trưởng xử lý.` },
    admin: { head: 'Thời khóa biểu đang dùng là Lần 5, tuần 13', sub: 'Có file mới? Vào "Nhập dữ liệu" và thả file vào, trợ lý sẽ đọc và hỏi bạn những chỗ chưa chắc.' },
  }
  const l = lines[role]
  return (
    <section className="surface p-4" aria-labelledby="brief-h">
      <div className="flex flex-wrap items-center gap-2"><Badge tone="info" icon="spark">Tóm tắt buổi sáng của trợ lý</Badge><span className="text-[13px] font-medium text-ink-2">Thứ Tư, 02/12/2026</span></div>
      <h2 id="brief-h" className="mt-2 text-2xl font-extrabold">{l.head}</h2>
      <p className="mt-1 text-ink-2">{l.sub}</p>
      {(role === 'head' || isBGH(role)) && (
        <ul className="mt-3 grid gap-2 md:grid-cols-3">
          {TODAY_PKG.map((p) => {
            const done = isDone(p.key)
            return (
              <li key={p.key} className={`rounded-xl border bg-white p-3 ${done ? 'border-committed' : 'border-pending border-2'}`}>
                <div className="flex items-center justify-between gap-2"><span className="font-bold">Lớp {p.cell.class} · {periodLabel(p.cell.period)}</span>{done ? <Badge tone="committed">Đã chốt</Badge> : <Badge tone="pending">Chưa có người</Badge>}</div>
                <p className="mt-1 text-[13.5px] text-ink-2">{p.cell.subject ? SUBJECTS[p.cell.subject].name : ''} · {tLabel(TODAY_ABSENT)} nghỉ ốm</p>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}

export function Overview() {
  const { s, d } = useStore()
  if (s.role === 'teacher') return <TeacherOverview />
  const teacherSelf = false // giáo viên có trang "Hôm nay" riêng (TeacherToday)
  const mode = s.tt.mode
  const id = s.tt.subject
  const overlays = todayOverlays(s)
  const loading = s.ui === 'loading'
  return (
    <div className="space-y-3">
      <section className="surface p-3" aria-label="Thời khóa biểu tuần này">
        <div className="mb-2 flex flex-wrap items-center gap-2 px-1">
          <h3 className="mr-auto text-[15px] font-bold">Thời khóa biểu tuần {weekLabel(0)}</h3>
          {!teacherSelf && <ModeSwitch />}
        </div>
        <div className="mb-2 px-1"><Legend /></div>
        {loading ? <Skeleton className="h-[600px]" /> : s.ui === 'empty' ? <EmptyState title="Chưa có thời khóa biểu" text="Quản trị viên chưa nạp thời khóa biểu cho tuần này." /> :
          <Timetable fill={620} mode={mode} id={id} week={0} overlays={overlays} caption={`Thời khóa biểu tuần này, ${mode === 'class' ? 'lớp ' + id : tLabel(id)}`} />}
      </section>
      <span className="hidden">{d.length}</span>
    </div>
  )
}

export function ModeSwitch() {
  const { s, d } = useStore()
  const m = s.tt.mode
  return (
    <div className="flex flex-wrap items-center gap-2">
      <div role="radiogroup" aria-label="Xem theo" className="flex rounded-xl bg-neutral-bg p-1">
        {([['class', 'Theo lớp', 'grid'], ['teacher', 'Theo giáo viên', 'user']] as const).map(([k, l, ic]) => (
          <button key={k} type="button" role="radio" aria-checked={m === k} onClick={() => d({ t: 'tt', v: { mode: k, subject: k === 'class' ? TODAY_PKG[0].cell.class : TODAY_ABSENT } })} className={`flex min-h-10 items-center gap-1.5 rounded-lg px-3 text-[13px] font-bold ${m === k ? 'bg-ink text-white' : 'text-ink-2'}`}><Icon n={ic} size={15} />{l}</button>
        ))}
      </div>
      <label className="sr-only" htmlFor="tt-sel">{m === 'class' ? 'Chọn lớp' : 'Chọn giáo viên'}</label>
      <select id="tt-sel" value={s.tt.subject} onChange={(e) => d({ t: 'tt', v: { subject: e.target.value } })} className="min-h-10 rounded-xl border border-line bg-white px-3 text-sm font-semibold">
        {m === 'class' ? classes.map((c) => <option key={c} value={c}>Lớp {c}</option>) : teachers.filter((t) => t.inTimetable).map((t) => <option key={t.id} value={t.id}>{tLabel(t.id)}{t.dept ? ` · ${t.dept}` : ''}</option>)}
      </select>
    </div>
  )
}
