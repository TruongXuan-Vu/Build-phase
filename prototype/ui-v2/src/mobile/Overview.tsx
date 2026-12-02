import { useState } from 'react'
import { Badge, EmptyState, Skeleton } from '../ui/kit'
import { Timetable, Legend } from '../ui/Timetable'
import { Briefing } from '../web/Overview'
import { ABSENT, COVER_REQ, TODAY_ABSENT, TODAY_PKG } from '../data/scenario'
import { DAYS, PERIODS, cellOfClass, cellOfTeacher, classes, tLabel, T, teachers } from '../data/school'
import { DAY_NAMES, DAY_SHORT, TODAY_DAY, dateOf, fmt, nowPos, periodLabel, weekLabel } from '../data/dates'
import { useNow } from '../ui/useNow'
import { NONLESSON, SUBJECTS } from '../data/subjects'
import { leaveOverlays, ovKey, todayOverlays } from '../state/derive'
import { useStore } from '../state/store'
import type { Day } from '../data/types'
import { CoverNotice } from '../web/Today'

export function MDayList({ mode, id, day, week, overlays }: { mode: 'class' | 'teacher'; id: string; day: Day; week: number; overlays?: Map<string, import('../state/derive').Overlay> }) {
  const np = nowPos(useNow())
  const cur = week === 0 && day === TODAY_DAY && np.kind === 'in' ? np.period : null
  return (
    <ol className="space-y-2" aria-label={`Các tiết ${DAY_NAMES[day]} ${fmt(dateOf(week, day))}`}>
      {PERIODS.map((p) => {
        const c = mode === 'class' ? cellOfClass(id, day, p) : cellOfTeacher(id, day, p)
        const ov = overlays?.get(ovKey(mode, id, day, p))
        const ghost = ov?.ghost
        const subj = ghost ? ghost.subject : c?.subject ?? null
        const nl = c && c.kind !== 'lesson' && !ghost ? NONLESSON[c.kind] : null
        if (!c && !ghost) return null
        const bar = subj ? SUBJECTS[subj].bg : '#c4c9c6'
        const name = nl ? nl.label : subj ? SUBJECTS[subj].name : 'Tự học'
        const who = ghost ? ghost.text : c && c.kind === 'lesson' ? (mode === 'class' ? c.teachers.map((t) => tLabel(t)).join(' · ') : `Lớp ${c.class}`) : ''
        return (
          <li key={p} className="flex gap-2">
            <span className="grid w-14 shrink-0 place-items-center rounded-xl bg-neutral-bg text-center text-[13px] font-bold leading-tight">{periodLabel(p).replace('Chiều · ', 'Chiều ').replace('Tiết ', 'T')}</span>
            <div className={`min-h-14 flex-1 rounded-xl border border-line bg-white px-3 py-2 text-ink ${ov ? `cell-${ov.status}` : ''} ${cur === p ? 'ring-2 ring-now' : ''}`} style={{ borderLeft: `8px solid ${bar}` }}>
              {cur === p && <p className="mb-0.5 inline-flex items-center gap-1 rounded-full bg-now px-2 py-px text-[11px] font-bold text-white"><span className="size-1.5 rounded-full bg-white" aria-hidden="true" />Đang diễn ra</p>}
              <p className="text-[15px] font-bold leading-snug">{name}{mode === 'class' && c?.kind === 'lesson' ? '' : ''}</p>
              <p className="text-[14px] font-medium leading-snug">{who}</p>
              {ov && <p className="mt-1 inline-flex items-center gap-1 rounded-md bg-neutral-bg px-1.5 py-0.5 text-xs font-semibold text-ink">{ov.status === 'pending' ? 'Cần người' : ov.status === 'proposed' ? 'Đề xuất' : 'Đã chốt'} · {ov.label}</p>}
            </div>
          </li>
        )
      })}
    </ol>
  )
}

export function MOverview() {
  const { s } = useStore()
  const [day, setDay] = useState<Day>(TODAY_DAY)
  const self = s.role === 'teacher'
  const [week, setWeek] = useState(self) // giáo viên: Tổng quan mở sẵn lịch cả tuần
  const [cls, setCls] = useState(TODAY_PKG[0].cell.class)
  const ov = todayOverlays(s)
  if (s.ui === 'loading') return <div className="space-y-3"><Skeleton className="h-40" /><Skeleton className="h-80" /></div>
  return (
    <div className="space-y-3">
      {self ? <CoverNotice mobile /> : <Briefing role={s.role} />}
      <section className="surface-solid space-y-3 p-3" aria-label="Thời khóa biểu">
        <div className="flex items-center gap-2">
          <h3 className="mr-auto text-[15px] font-bold">{self ? 'Lịch của bạn' : 'Lịch lớp'}</h3>
          <div role="radiogroup" aria-label="Kiểu xem" className="flex rounded-xl bg-neutral-bg p-1">
            {([[false, 'Ngày'], [true, 'Tuần']] as const).map(([k, l]) => <button key={l} type="button" role="radio" aria-checked={week === k} onClick={() => setWeek(k)} className={`min-h-11 min-w-16 rounded-lg px-3 text-sm font-bold ${week === k ? 'bg-btn-primary text-white' : 'text-ink-2'}`}>{l}</button>)}
          </div>
        </div>
        {!self && (<><label className="sr-only" htmlFor="m-cls">Chọn lớp</label><select id="m-cls" value={cls} onChange={(e) => setCls(e.target.value)} className="min-h-11 w-full rounded-xl border border-line bg-white px-3 text-[15px] font-semibold">{classes.map((c) => <option key={c} value={c}>Lớp {c}</option>)}</select></>)}
        {!week && (
          <div role="tablist" aria-label="Chọn ngày" className="flex gap-1.5">
            {DAYS.map((d) => <button key={d} role="tab" type="button" aria-selected={day === d} onClick={() => setDay(d)} className={`min-h-12 flex-1 rounded-xl text-[13px] font-bold ${day === d ? 'bg-btn-primary text-white' : 'bg-white ring-1 ring-line'}`}>{DAY_SHORT[d]}<span className="block text-[11px] font-semibold">{fmt(dateOf(0, d)).slice(0, 5)}</span></button>)}
          </div>
        )}
        {s.ui === 'empty' ? <EmptyState title="Chưa có thời khóa biểu" text="Quản trị viên chưa nạp thời khóa biểu." /> : week ? (<><Legend /><Timetable compact mode={self ? 'teacher' : 'class'} id={self ? ABSENT : cls} week={0} overlays={ov} caption="Thời khóa biểu tuần này" /></>) :
          <MDayList mode={self ? 'teacher' : 'class'} id={self ? ABSENT : cls} day={day} week={0} overlays={ov} />}
      </section>
      <span className="hidden">{TODAY_ABSENT}{T.size}{teachers.length}<Badge>x</Badge></span>
    </div>
  )
}

export function MTimetable() {
  const { s, d } = useStore()
  const [w, setW] = useState(s.tt.week)
  const teacher = s.role === 'teacher'
  const [own, setCls] = useState('9B')
  const cls = teacher ? (s.tt.peek ?? own) : own
  const pick = (c: string) => (teacher ? d({ t: 'tt', v: { peek: c } }) : setCls(c))
  const ov = w === 1 ? leaveOverlays(s) : todayOverlays(s)
  const self = teacher && !s.tt.peek // giáo viên: lịch của mình, hoặc xem một lớp
  return (
    <section className="surface-solid space-y-3 p-3" aria-label="Thời khóa biểu">
      <div className="flex items-center gap-2">
        <h2 className="mr-auto text-base font-bold">{self ? 'Lịch của bạn' : `Lớp ${cls}`}</h2>
        <button type="button" onClick={() => setW(0)} aria-pressed={w === 0} className={`min-h-11 rounded-xl px-3 text-sm font-bold ${w === 0 ? 'bg-btn-primary text-white' : 'bg-white ring-1 ring-line'}`}>Tuần này</button>
        <button type="button" onClick={() => setW(1)} aria-pressed={w === 1} className={`min-h-11 rounded-xl px-3 text-sm font-bold ${w === 1 ? 'bg-btn-primary text-white' : 'bg-white ring-1 ring-line'}`}>Tuần sau</button>
      </div>
      <p className="text-[13px] text-ink-2">{weekLabel(w)}</p>
      {teacher && <div role="radiogroup" aria-label="Xem lịch" className="flex rounded-xl bg-neutral-bg p-1">{([[null, 'Lịch của tôi'], [s.tt.peek ?? COVER_REQ.cell.class, 'Theo lớp']] as const).map(([v, l]) => <button key={l} type="button" role="radio" aria-checked={(s.tt.peek === null) === (v === null)} onClick={() => d({ t: 'tt', v: { peek: v } })} className={`min-h-11 flex-1 rounded-lg text-[14px] font-bold ${(s.tt.peek === null) === (v === null) ? 'bg-ink text-white' : 'text-ink-2'}`}>{l}</button>)}</div>}
      {!self && <><label className="sr-only" htmlFor="m-cls2">Chọn lớp</label>
      <select id="m-cls2" value={cls} onChange={(e) => pick(e.target.value)} className="min-h-11 w-full rounded-xl border border-line bg-white px-3 text-[15px] font-semibold">{classes.map((c) => <option key={c} value={c}>Lớp {c}</option>)}</select></>}
      <Legend />
      <Timetable compact mode={self ? 'teacher' : 'class'} id={self ? ABSENT : cls} week={w} overlays={ov} caption={self ? 'Thời khóa biểu của bạn' : `Thời khóa biểu lớp ${cls}`} />
    </section>
  )
}
