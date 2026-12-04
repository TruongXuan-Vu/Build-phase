import { useState } from 'react'
import { useApi } from '../api/queries.ts'
import type { CaseOut, Card, Change, PeriodRow, Thread } from '../api/types.ts'
import { ActionBar } from '../cards/Actions'
import { BlockView, CardView } from '../cards/CardView'
import { pickKind, PickTeacher, type PickKind } from '../cards/PickTeacher'
import { addDays, mondayOf, weekLabel } from '../data/dates'
import { go } from '../state/nav'
import { useSchool } from '../state/school'
import { useMe } from '../state/session'
import { useSetViewing } from '../state/viewing'
import { Icon } from '../ui/Icon'
import { Button, EmptyState } from '../ui/kit'
import { Loaded } from '../ui/Query'
import { Legend, Timetable } from '../ui/Timetable'
import { ThreadButton } from './History'
import { OpenPeriods, TodayStatus } from './OpenPeriods'
import { ChangeDialog } from './WeekBoard'

const MINE = 'Đang chờ bạn'
const rowsOf = (c: Card) => c.blocks.flatMap((b) => (b.type === 'period_rows' ? b.rows : []))

function RequesterWeek({ request, cards, mobile }: { request: CaseOut; cards: Card[]; mobile?: boolean }) {
  const first = mondayOf(request.date_from), last = mondayOf(request.date_to)
  const [monday, setMonday] = useState(first)
  const [open, setOpen] = useState<Change | null>(null)
  const [picking, setPicking] = useState<{ card: Card; row: PeriodRow; kind: PickKind } | null>(null)
  const school = useSchool().data
  const q = useApi('/api/v1/timetable', { query: { week_of: monday, teacher_id: request.requester_id } })
  const label = weekLabel(monday, school ? Math.max(...school.days) : 6)
  const select = (c: Change) => {
    for (const card of cards) {
      const row = rowsOf(card).find((r) => r.period_id === c.period_id)
      const kind = row && pickKind(card, row)
      if (row && kind) return setPicking({ card, row, kind })
    }
    setOpen(c)
  }
  return (
    <section className="surface p-3" aria-label="Thời khóa biểu của người xin nghỉ">
      <div className="mb-2 flex flex-wrap items-center gap-2 px-1">
        <h3 className="mr-auto text-base font-bold">Tuần {label} của người xin nghỉ</h3>
        {last > first && <><Button icon="left" disabled={monday === first} onClick={() => setMonday(addDays(monday, -7))}>Tuần trước</Button><Button disabled={monday === last} onClick={() => setMonday(addDays(monday, 7))}>Tuần sau<Icon n="right" /></Button></>}
        <Legend />
      </div>
      <Loaded q={q} label="thời khóa biểu" height="h-[460px]">{(week) => <Timetable week={week} who={{ mode: 'teacher', id: request.requester_id }} caption={`Thời khóa biểu tuần ${label} của người xin nghỉ`} compact={mobile} onSelect={select} />}</Loaded>
      {open && <ChangeDialog change={open} onClose={() => setOpen(null)} />}
      {picking && <PickTeacher {...picking} onClose={() => setPicking(null)} />}
    </section>
  )
}

function DecisionBar({ card, mobile }: { card: Card; mobile?: boolean }) {
  const rows = rowsOf(card)
  const ready = rows.filter((r) => r.tag?.code === 'planned' || r.current_teacher).length
  const main = card.actions.filter((a) => a.kind === 'primary'), rest = card.actions.filter((a) => a.kind !== 'primary')
  return (
    <div className={`glass-float sticky z-20 rounded-[var(--radius-card)] p-3 ${mobile ? 'bottom-24' : 'bottom-4'}`} role="region" aria-label="Quyết định về đơn">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <p className="min-w-[200px] flex-1 font-bold">{card.title}{rows.length > 0 && <span className="block text-sm font-medium text-ink-2">{rows.length} tiết, {ready} tiết đã có người dự kiến{ready < rows.length ? `, ${rows.length - ready} tiết chưa có` : ''}</span>}</p>
        {mobile ? (
          <><ActionBar card={card} actions={main} /><details className="w-full"><summary className="flex min-h-11 cursor-pointer items-center gap-1.5 text-sm font-semibold"><Icon n="down" size={16} />Cách xử lý khác</summary><ActionBar card={card} actions={rest} /></details></>
        ) : <ActionBar card={card} actions={[...rest, ...main]} />}
      </div>
    </div>
  )
}

function RequestView({ threadId, mobile }: { threadId: string; mobile?: boolean }) {
  const q = useApi('/api/v1/threads/{thread_id}', { path: { thread_id: threadId } })
  const request = useApi('/api/v1/cases/{case_id}', { path: { case_id: threadId.replace(/^case:/, '') } })
  useSetViewing(q.data ? threadId : null, q.data?.thread.title ?? '')
  return (
    <Loaded q={q} label="đơn" height="h-[600px]">{({ cards }) => {
      const head = cards.find((c) => c.type === 'pending_approval')
      const others = cards.filter((c) => c !== head)
      const planElsewhere = others.some((c) => c.type === 'period_plan')
      const proposed = planElsewhere ? [] : (head?.blocks ?? []).filter((b) => b.type === 'period_rows')
      const side = proposed.length > 0 || others.length > 0
      const citations = (head?.blocks ?? []).filter((b) => b.type === 'citation')
      const week = request.data && (mobile
        ? <details className="surface-solid p-3"><summary className="flex min-h-11 cursor-pointer items-center gap-2 font-bold"><Icon n="calendar" />Xem trên thời khóa biểu</summary><div className="mt-2"><RequesterWeek request={request.data} cards={cards} mobile /></div></details>
        : <RequesterWeek request={request.data} cards={cards} />)
      return (
        <div className="space-y-3" data-request={threadId}>
          <div className={`grid items-start gap-3 ${head && side ? 'min-[1280px]:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]' : ''}`}>
            {head && <CardView card={head} hideActions skip={['period_rows', 'citation']} />}
            {side && <div className="min-w-0 space-y-3">
              {proposed.length > 0 && <section className="surface-solid space-y-2 p-4 text-ink" aria-label="Người dạy thay đề xuất">{proposed.map((x, i) => <BlockView key={i} block={x} />)}</section>}
              {others.map((c) => <CardView key={c.id} card={c} />)}
            </div>}
          </div>
          {week}
          {citations.length > 0 && <section className="surface-solid space-y-3 p-4 text-ink" aria-label="Căn cứ">{citations.map((b, i) => <BlockView key={i} block={b} />)}</section>}
          {head?.actions.some((a) => !a.disabled_reason) && <DecisionBar card={head} mobile={mobile} />}
        </div>
      )
    }}</Loaded>
  )
}

export function RequestsPage({ id, mobile }: { id: string | null; mobile?: boolean }) {
  const me = useMe()
  const head = me.role === 'dept_head'
  const threads = useApi('/api/v1/threads')
  const cases = useApi('/api/v1/cases')
  const own = new Set((cases.data ?? []).filter((c) => c.requester_id === me.id).map((c) => c.id))
  const isOther = (t: Thread) => t.group !== 'done' && !!t.case_id && !own.has(t.case_id)
  return (
    <div className="flex flex-col gap-3">
      {head && <OpenPeriods />}
      {head && <TodayStatus mayReport />}
      <Loaded q={{ ...threads, data: cases.data && threads.data }} label="các đơn" height="h-96">{(all) => {
        const items = all.filter(isOther)
        const mine = items.filter((t) => t.group === 'need_action'), waiting = items.filter((t) => t.group !== 'need_action')
        const picked = id ?? (mobile ? null : (mine[0]?.id ?? null))
        if (!items.length && !picked) return <EmptyState icon="inbox" title={head ? 'Chưa có đơn nào trong tổ' : 'Chưa có đơn nào chờ bạn duyệt'} text="Khi giáo viên gửi đơn, cả gói phương án dạy thay sẽ hiện ở đây." />
        const list = (label: string, ts: Thread[]) => ts.length > 0 && (
          <details className={label === MINE ? 'min-w-[60%] flex-1 max-md:basis-full' : 'open:basis-full max-md:basis-full'} open={label === MINE || ts.some((t) => t.id === picked)}><summary className="flex min-h-11 cursor-pointer items-center gap-1 px-1 text-sm font-bold text-ink-2"><Icon n="down" size={14} />{label} · {ts.length}</summary>
            <ul className="mt-1 grid gap-2 p-1 md:grid-cols-2 min-[1280px]:grid-cols-3">{ts.map((t) => <li key={t.id}><ThreadButton t={t} on={t.id === picked} open={() => go('leave', t.id)} /></li>)}</ul></details>
        )
        if (mobile && picked) return <div className="space-y-3"><Button icon="left" onClick={() => go('leave')}>Về danh sách</Button><RequestView key={picked} threadId={picked} mobile /></div>
        return (
          <>
            {items.length > 0 && <section className="surface flex flex-wrap items-start gap-x-2 p-2" aria-label="Các đơn">
              {mine.length ? list(MINE, mine) : <p className="flex min-h-11 flex-1 items-center px-1 text-sm text-ink-2">Không có đơn nào đang chờ bạn{head ? '' : ' duyệt'}.</p>}
              {list('Đang chờ người khác', waiting)}
            </section>}
            {picked && <RequestView key={picked} threadId={picked} />}
          </>
        )
      }}</Loaded>
    </div>
  )
}
