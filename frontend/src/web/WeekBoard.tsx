import { useState } from 'react'
import { createPortal } from 'react-dom'
import { useApi } from '../api/queries.ts'
import type { Change, School } from '../api/types.ts'
import { addDays, fmtDay, fmtShort, mondayOf, DAY_SHORT, weekdayOf, weekLabel } from '../data/dates'
import type { Who } from '../data/week'
import { go, navFor } from '../state/nav'
import { useNow, usePeriodLabel, useSchool } from '../state/school'
import { useMe } from '../state/session'
import { Icon } from '../ui/Icon'
import { Badge, Button, Dialog, EmptyState } from '../ui/kit'
import { Loaded } from '../ui/Query'
import { DayList, Legend, Timetable } from '../ui/Timetable'

const SELECT = 'min-h-11 rounded-xl border border-line bg-white px-3 text-sm font-semibold'
const KIND = { leave: 'Chờ người dạy', substitute: 'Dạy thay', makeup: 'Dạy bù', self_study: 'Lớp tự học' } as const
const TONE = { pending: 'pending', proposed: 'proposed', committed: 'committed' } as const

export function ChangeDialog({ change: c, onClose }: { change: Change; onClose: () => void }) {
  const me = useMe()
  const period = usePeriodLabel()
  const threads = useApi('/api/v1/threads').data
  const mayOpen = threads?.some((t) => t.case_id === c.case_id) && navFor(me.role).some((x) => x.v === 'history')
  return createPortal(
    <Dialog title={`${fmtDay(c.date)}, ${period(c.period).toLowerCase()}: lớp ${c.class_id}`} onClose={onClose}
      actions={<>{mayOpen && <Button onClick={() => { onClose(); go('history', `case:${c.case_id}`) }}>Mở đơn nghỉ</Button>}<Button v="primary" onClick={onClose}>Đóng</Button></>}>
      <div className="mb-3"><Badge tone={TONE[c.status]}>{c.label}</Badge></div>
      <dl className="grid grid-cols-[110px_minmax(0,1fr)] gap-y-1.5">
        <dt>Môn</dt><dd className="m-0 font-medium text-ink">{c.subject}</dd>
        <dt>Loại</dt><dd className="m-0 font-medium text-ink">{KIND[c.kind]}</dd>
        <dt>Người nghỉ</dt><dd className="m-0 font-medium text-ink">{c.absent_teacher_name}</dd>
        {c.teacher_name && <><dt>{c.status === 'proposed' ? 'Dự kiến dạy' : 'Người dạy'}</dt><dd className="m-0 font-medium text-ink">{c.teacher_name}</dd></>}
      </dl>
    </Dialog>, document.body)
}

function Segments<T extends string>({ label, value, options, onChange }: { label: string; value: T; options: [T, string, string][]; onChange: (v: T) => void }) {
  return (
    <div role="radiogroup" aria-label={label} className="flex rounded-xl bg-neutral-bg p-1">
      {options.map(([v, l, icon]) => <button key={v} type="button" role="radio" aria-checked={value === v} onClick={() => onChange(v)} className={`flex min-h-11 flex-1 items-center justify-center gap-1.5 whitespace-nowrap rounded-lg px-3 text-[13px] font-bold md:min-h-10 ${value === v ? 'bg-ink text-white' : 'text-ink-2'}`}><Icon n={icon} size={15} />{l}</button>)}
    </div>
  )
}

function TeacherSelect({ value, onChange }: { value: string; onChange: (id: string) => void }) {
  const q = useApi('/api/v1/users', { query: { limit: 200 } })
  const teachers = (q.data ?? []).filter((u) => u.roles.some((r) => r === 'teacher' || r === 'dept_head'))
  return (
    <select aria-label="Chọn giáo viên" value={value} onChange={(e) => onChange(e.target.value)} className={SELECT}>
      {!teachers.some((t) => t.id === value) && <option value="">{q.isPending ? 'Đang tải…' : 'Chọn giáo viên'}</option>}
      {teachers.map((t) => <option key={t.id} value={t.id}>{t.name}{t.department ? ` · ${t.department}` : ''}</option>)}
    </select>
  )
}

type Pick = 'me' | 'class' | 'teacher'
export function WeekBoard({ mobile, paging = true }: { mobile?: boolean; paging?: boolean }) {
  const school = useSchool()
  return <Loaded q={school} label="thời khóa biểu" height="h-[600px]">{(s) => s.classes.length ? <Board school={s} mobile={mobile} paging={paging} /> : <EmptyState title="Chưa có thời khóa biểu" text="Trường chưa nạp thời khóa biểu nào còn hiệu lực." />}</Loaded>
}

function Board({ school, mobile, paging }: { school: School; mobile?: boolean; paging: boolean }) {
  const me = useMe()
  const { iso: today } = useNow()
  const teaches = me.role === 'teacher' || me.role === 'dept_head'
  const [pick, setPick] = useState<Pick>(teaches ? 'me' : 'class')
  const [classId, setClassId] = useState(school.classes[0])
  const [teacherId, setTeacherId] = useState('')
  const [monday, setMonday] = useState(() => mondayOf(today))
  const [day, setDay] = useState(today)
  const [byDay, setByDay] = useState(false)
  const [open, setOpen] = useState<Change | null>(null)
  const who: Who = pick === 'class' ? { mode: 'class', id: classId } : { mode: 'teacher', id: pick === 'me' ? me.id : teacherId }
  const q = useApi('/api/v1/timetable', { query: { week_of: monday, ...(who.mode === 'class' ? { class_id: who.id } : { teacher_id: who.id }) } })
  const lastDay = Math.max(...school.days)
  const move = (n: number) => { setMonday(addDays(monday, n)); setDay(addDays(monday, n)) }
  const thisWeek = mondayOf(today)
  const weekName = monday === thisWeek ? 'Tuần này' : monday === addDays(thisWeek, 7) ? 'Tuần sau' : monday === addDays(thisWeek, -7) ? 'Tuần trước' : 'Tuần'
  const options: [Pick, string, string][] = [...(teaches ? [['me', 'Lịch của tôi', 'user'] as [Pick, string, string]] : []), ['class', 'Theo lớp', 'grid'], ...(me.role === 'teacher' ? [] : [['teacher', 'Theo giáo viên', 'users'] as [Pick, string, string]])]
  const caption = `Thời khóa biểu ${who.mode === 'class' ? `lớp ${who.id}` : pick === 'me' ? 'của bạn' : 'của giáo viên'}, tuần ${weekLabel(monday, lastDay)}`
  return (
    <section className={`${mobile ? 'surface-solid space-y-3 p-3' : 'surface flex flex-auto flex-col gap-1.5 px-3 py-2'}`} aria-label="Thời khóa biểu">
      <div className="flex flex-wrap items-center gap-2 px-1">
        {!paging && !mobile && <h2 className="text-[15px] font-bold">Tuần {weekLabel(monday, lastDay)}</h2>}
        {!paging && !mobile && <div className="mr-auto"><Legend /></div>}
        <div className={mobile ? 'w-full' : ''}><Segments label="Xem lịch" value={pick} options={options} onChange={setPick} /></div>
        {pick === 'class' && <select aria-label="Chọn lớp" value={classId} onChange={(e) => setClassId(e.target.value)} className={`${SELECT} ${mobile ? 'flex-1' : ''}`}>{school.classes.map((c) => <option key={c} value={c}>Lớp {c}</option>)}</select>}
        {pick === 'teacher' && <TeacherSelect value={teacherId} onChange={setTeacherId} />}
        {paging && !mobile && <div className="mx-auto"><Legend /></div>}
        {paging && (
          <div className={`flex items-center gap-1 ${mobile ? 'w-full justify-between' : ''}`} role="group" aria-label="Chuyển tuần">
            <button type="button" aria-label="Tuần trước" onClick={() => move(-7)} className="grid size-11 place-items-center rounded-xl border border-line bg-white"><Icon n="left" /></button>
            <button type="button" onClick={() => { setMonday(thisWeek); setDay(today) }} aria-label={`${weekName} ${weekLabel(monday, lastDay)}. Về tuần này`} className="min-h-11 min-w-36 rounded-xl text-center text-[13px] font-bold">{weekName}<br /><span className="font-medium text-ink-2">{weekLabel(monday, lastDay)}</span></button>
            <button type="button" aria-label="Tuần sau" onClick={() => move(7)} className="grid size-11 place-items-center rounded-xl border border-line bg-white"><Icon n="right" /></button>
          </div>
        )}
        {mobile && <div className="w-full"><Segments label="Kiểu xem" value={byDay ? 'day' : 'week'} options={[['week', 'Cả tuần', 'grid'], ['day', 'Từng ngày', 'calendar']]} onChange={(v) => setByDay(v === 'day')} /></div>}
      </div>
      {mobile && <div className="px-1"><Legend /></div>}
      {who.id === '' ? <EmptyState icon="user" title="Chọn một giáo viên" text="Thời khóa biểu tuần của giáo viên đó sẽ hiện ở đây." /> : (
        <Loaded q={q} label="thời khóa biểu" height="h-[560px]">{(week) => mobile && byDay ? (
          <>
            <div role="tablist" aria-label="Chọn ngày" className="flex gap-1.5">
              {week.days.map((d) => <button key={d.date} role="tab" type="button" aria-selected={day === d.date} onClick={() => setDay(d.date)} className={`min-h-12 flex-1 rounded-xl text-[13px] font-bold ${day === d.date ? 'bg-btn-primary text-white' : 'bg-white ring-1 ring-line'}`}>{DAY_SHORT[weekdayOf(d.date)]}<span className="block text-[11px] font-semibold">{fmtShort(d.date)}</span></button>)}
            </div>
            <DayList week={week} who={who} date={week.days.some((d) => d.date === day) ? day : week.days[0].date} onSelect={setOpen} />
          </>
        ) : <Timetable week={week} who={who} caption={caption} compact={mobile} fill={!mobile} onSelect={setOpen} />}</Loaded>
      )}
      {open && <ChangeDialog change={open} onClose={() => setOpen(null)} />}
    </section>
  )
}
