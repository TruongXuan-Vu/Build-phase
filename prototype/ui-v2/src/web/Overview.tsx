import { useApi } from '../api/queries.ts'
import type { Thread } from '../api/types.ts'
import { mondayOf } from '../data/dates'
import { cellAt } from '../data/week'
import { go, navFor, type View } from '../state/nav'
import { useNow } from '../state/school'
import { useMe } from '../state/session'
import { Button } from '../ui/kit'
import { Loaded } from '../ui/Query'
import { ChangeNotices } from './DataChange'
import { ThreadButton } from './History'
import { WeekBoard } from './WeekBoard'

const SHOWN = 4

function MyDay() {
  const me = useMe()
  const { iso } = useNow()
  const q = useApi('/api/v1/timetable', { query: { week_of: mondayOf(iso), teacher_id: me.id } })
  if (!q.data || !q.data.days.some((d) => d.date === iso)) return null
  const cells = q.data.periods.flatMap((p) => cellAt(q.data, { mode: 'teacher', id: me.id }, iso, p.period) ?? [])
  const cover = cells.filter((c) => c.ghost).length, away = cells.filter((c) => !c.ghost && c.change).length
  return <p className="mt-1 text-ink-2">Hôm nay bạn có {cells.length - away} tiết{cover ? `, trong đó ${cover} tiết dạy thay hoặc dạy bù` : ''}{away ? `; ${away} tiết bạn nghỉ` : ''}.</p>
}

function Briefing() {
  const me = useMe()
  const q = useApi('/api/v1/threads')
  const cases = useApi('/api/v1/cases').data
  const views = navFor(me.role).map((x) => x.v)
  const viewOf = (t: Thread): View => {
    if (cases?.some((c) => c.id === t.case_id && c.requester_id === me.id) && views.includes('mine')) return 'mine'
    return views.includes('leave') ? 'leave' : 'todo'
  }
  const open = (t: Thread) => { const v = viewOf(t); go(v, v === 'mine' ? t.case_id! : v === 'leave' ? t.id : undefined) }
  return (
    <section className="surface p-4" aria-labelledby="brief-h">
      <Loaded q={q} label="việc chờ bạn" height="h-20">{(all) => {
        const mine = all.filter((t) => t.group === 'need_action')
        return (
          <>
            <h2 id="brief-h" className="text-2xl font-extrabold">{mine.length ? `${mine.length} việc đang chờ bạn` : 'Không có việc nào chờ bạn'}</h2>
            {(me.role === 'teacher' || me.role === 'dept_head') && <MyDay />}
            {mine.length > 0 && <ul className="mt-3 grid gap-2 md:grid-cols-2">{mine.slice(0, SHOWN).map((t) => <li key={t.id}><ThreadButton t={t} on={false} open={() => open(t)} /></li>)}</ul>}
            {mine.length > SHOWN && <Button className="mt-2" onClick={() => go('history')}>Xem cả {mine.length} việc</Button>}
          </>
        )
      }}</Loaded>
    </section>
  )
}

export function OverviewPage({ mobile }: { mobile?: boolean }) {
  return (
    <div className="flex flex-col gap-3">
      <Briefing />
      <ChangeNotices />
      <WeekBoard mobile={mobile} paging={false} fill={620} />
    </div>
  )
}
