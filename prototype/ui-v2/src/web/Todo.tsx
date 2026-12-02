import { useState } from 'react'
import { useQueries } from '@tanstack/react-query'
import { apiQuery, useApi } from '../api/queries.ts'
import type { Card, TodoItem } from '../api/types.ts'
import { CardView } from '../cards/CardView'
import { MakeupSlot } from '../cards/MakeupSlot'
import { fmtAt, fmtDay } from '../data/dates'
import { go } from '../state/nav'
import { usePeriodLabel } from '../state/school'
import { Icon } from '../ui/Icon'
import { Badge, Button, EmptyState } from '../ui/kit'
import { Loaded } from '../ui/Query'

const ANSWERS: Card['type'][] = ['assigned_to_me', 'makeup_pending']
const LEFT: Record<string, string> = { makeup_unscheduled: 'Chưa hẹn giờ dạy bù', handover_missing: 'Chưa có ghi chú bàn giao' }

function OwnTodo({ item }: { item: TodoItem }) {
  const period = usePeriodLabel()
  const [booking, setBooking] = useState(false)
  const p = item.period
  return (
    <li className="flex flex-wrap items-center gap-3 rounded-xl border border-line bg-white px-3 py-2.5">
      <p className="min-w-[200px] flex-1 text-[15px] font-semibold text-ink">{LEFT[item.kind] ?? item.kind}<span className="block text-[13.5px] font-medium text-ink-2">Lớp {p.class_id} · {p.subject} · {p.period ? period(p.period).toLowerCase() : ''} {fmtDay(p.date)}</span></p>
      {item.kind === 'makeup_unscheduled'
        ? <Button icon="calendar" data-action="makeup_slot" onClick={() => setBooking(true)}>Hẹn giờ dạy bù</Button>
        : <Button icon="edit" onClick={() => go('mine', item.case_id)}>Viết ghi chú</Button>}
      {booking && <MakeupSlot periodId={p.id} className={p.class_id ?? ''} onClose={() => setBooking(false)} />}
    </li>
  )
}

export function TodoPage() {
  const todo = useApi('/api/v1/cover/todo')
  const threads = useApi('/api/v1/threads')
  const active = (threads.data ?? []).filter((t) => t.case_id && t.group !== 'done')
  const details = useQueries({ queries: active.map((t) => apiQuery('/api/v1/threads/{thread_id}', { path: { thread_id: t.id } })) })
  const waiting = details.some((d) => d.isPending)
  return (
    <Loaded q={{ ...todo, error: todo.error ?? threads.error, data: threads.data && !waiting ? todo.data : undefined }} label="việc cần trả lời" height="h-96">{(items) => {
      const deadline = new Map(items.flatMap((i) => (i.assignment?.needs_reply ? [[i.case_id, i.assignment.respond_by]] : [])))
      const cards = active.flatMap((t, i) => (details[i].data?.cards ?? []).filter((c) => ANSWERS.includes(c.type)).map((c) => ({ c, t })))
      const answer = cards.filter((x) => x.t.group === 'need_action'), accepted = cards.filter((x) => x.t.group !== 'need_action')
      const own = items.filter((i) => i.kind in LEFT)
      if (!cards.length && !own.length) return <EmptyState icon="check" title="Không có việc nào chờ bạn" text="Khi bạn được phân công dạy thay hoặc còn tiết cần hẹn dạy bù, việc sẽ hiện ở đây." />
      return (
        <div className="flex flex-col gap-4">
          {answer.length > 0 && (
            <section className="space-y-2" aria-labelledby="td-a">
              <h2 id="td-a" className="on-bg text-lg font-semibold">Cần bạn trả lời</h2>
              {answer.map(({ c }) => (
                <div key={c.id} className="space-y-1.5">
                  {deadline.get(c.case_id!) && <Badge tone="pending" icon="clock">Trả lời trước {fmtAt(deadline.get(c.case_id!)!)}; không trả lời thì coi như nhận</Badge>}
                  <CardView card={c} />
                </div>
              ))}
            </section>
          )}
          {own.length > 0 && (
            <section className="surface p-4" aria-labelledby="td-o">
              <h2 id="td-o" className="mb-2 text-lg font-semibold">Còn thiếu cho đơn nghỉ của bạn</h2>
              <ul className="space-y-2">{own.map((i) => <OwnTodo key={i.kind + i.period.id} item={i} />)}</ul>
            </section>
          )}
          {accepted.length > 0 && (
            <section className="space-y-2" aria-labelledby="td-d">
              <h2 id="td-d" className="on-bg flex items-center gap-2 text-lg font-semibold"><Icon n="check" />Bạn đã nhận</h2>
              {accepted.map(({ c }) => <CardView key={c.id} card={c} />)}
            </section>
          )}
        </div>
      )
    }}</Loaded>
  )
}
