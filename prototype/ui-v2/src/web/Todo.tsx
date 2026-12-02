import { useEffect, useState } from 'react'
import { useQueries } from '@tanstack/react-query'
import { apiQuery, useApi } from '../api/queries.ts'
import type { Card, TodoItem } from '../api/types.ts'
import { CardView } from '../cards/CardView'
import { MakeupSlot } from '../cards/MakeupSlot'
import { fmtAt, fmtDay } from '../data/dates'
import { go } from '../state/nav'
import { usePeriodLabel } from '../state/school'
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

const replyOnHold = (c: Card) => c.actions.some((a) => a.id.startsWith('cover_confirm_') && a.disabled_reason)

function Item({ card, on, deadline }: { card: Card; on: boolean; deadline?: string | null }) {
  const [el, setEl] = useState<HTMLElement | null>(null)
  useEffect(() => { if (on) el?.scrollIntoView({ block: 'nearest' }) }, [on, el])
  return (
    <li ref={setEl} data-todo={card.case_id} aria-current={on || undefined} className={`space-y-1.5 rounded-[var(--radius-card)] p-1.5 ${on ? 'ring-[3px] ring-inset ring-ink' : ''}`}>
      {deadline && <Badge tone="pending" icon="clock">Trả lời trước {fmtAt(deadline)}; không trả lời thì coi như nhận</Badge>}
      <CardView card={card} />
    </li>
  )
}

export function TodoPage({ id }: { id?: string | null }) {
  const todo = useApi('/api/v1/cover/todo')
  const threads = useApi('/api/v1/threads')
  const active = (threads.data ?? []).filter((t) => t.case_id && t.group !== 'done')
  const details = useQueries({ queries: active.map((t) => apiQuery('/api/v1/threads/{thread_id}', { path: { thread_id: t.id } })) })
  const waiting = details.some((d) => d.isPending)
  return (
    <Loaded q={{ ...todo, error: todo.error ?? threads.error, data: threads.data && !waiting ? todo.data : undefined }} label="việc cần trả lời" height="h-96">{(items) => {
      const deadline = new Map(items.toReversed().flatMap((i) => (i.assignment?.needs_reply ? [[i.case_id, i.assignment.respond_by]] : [])))
      const cards = active.flatMap((t, i) => (details[i].data?.cards ?? []).filter((c) => ANSWERS.includes(c.type)).map((c) => ({ c, t })))
      const answer = cards.filter((x) => x.t.group === 'need_action'), rest = cards.filter((x) => x.t.group !== 'need_action')
      const dueOf = (c: Card) => deadline.get(c.case_id!) ?? ''
      const groups: [string, string, Card[]][] = [
        ['td-a', `Cần bạn trả lời (${answer.length})`, answer.map((x) => x.c).sort((a, b) => dueOf(a).localeCompare(dueOf(b)))],
        ['td-w', 'Chờ kết quả đơn nghỉ của bạn', rest.map((x) => x.c).filter(replyOnHold)],
        ['td-d', 'Bạn đã nhận', rest.map((x) => x.c).filter((c) => !replyOnHold(c))],
      ]
      const list = ([key, title, cs]: (typeof groups)[number]) => cs.length > 0 && (
        <section key={key} className="space-y-2" aria-labelledby={key}>
          <h2 id={key} className="on-bg text-lg font-semibold">{title}</h2>
          <ul className={`grid items-start gap-1.5 ${cs.length > 1 ? 'min-[1280px]:grid-cols-2' : ''}`}>{cs.map((c) => <Item key={c.id} card={c} on={c.case_id === id} deadline={deadline.get(c.case_id!)} />)}</ul>
        </section>
      )
      const own = items.filter((i) => i.kind in LEFT)
      if (!cards.length && !own.length) return <EmptyState icon="check" title="Không có việc nào chờ bạn" text="Khi bạn được phân công dạy thay hoặc còn tiết cần hẹn dạy bù, việc sẽ hiện ở đây." />
      return (
        <div className="flex flex-col gap-4">
          {list(groups[0])}
          {own.length > 0 && (
            <section className="surface p-4" aria-labelledby="td-o">
              <h2 id="td-o" className="mb-2 text-lg font-semibold">Còn thiếu cho đơn nghỉ của bạn</h2>
              <ul className="space-y-2">{own.map((i) => <OwnTodo key={i.kind + i.period.id} item={i} />)}</ul>
            </section>
          )}
          {groups.slice(1).map(list)}
        </div>
      )
    }}</Loaded>
  )
}
