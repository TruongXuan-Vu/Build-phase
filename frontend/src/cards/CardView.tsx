import { createContext, useContext, useState, type ReactNode } from 'react'
import type { Card, CardAction, CardBadge, CardBlock, PeriodRow } from '../api/types.ts'
import { fmtAt, fmtDate, fmtDay } from '../data/dates'
import { usePeriodLabel } from '../state/school'
import { Icon } from '../ui/Icon'
import { Badge, Button, type Tone } from '../ui/kit'
import { ActionBar } from './Actions'
import { HandoverFile } from './HandoverFile'
import { MakeupSlot } from './MakeupSlot'
import { pickKind, PickTeacher } from './PickTeacher'

const CardContext = createContext<Card | null>(null)

const TONE: Record<CardBadge['tone'], Tone> = { neutral: 'neutral', info: 'info', success: 'committed', warning: 'pending', danger: 'danger' }
export const CardBadgeView = ({ badge }: { badge: CardBadge }) => <Badge tone={TONE[badge.tone]}>{badge.label}</Badge>

const PERIOD_TONE: Record<string, Tone> = { open: 'pending', assigned: 'committed', exemption_requested: 'pending', makeup: 'info', done: 'committed' }
const PeriodStatus = ({ row }: { row: PeriodRow }) => (row.tag?.code === 'planned' && row.status.code === 'open' ? <Badge tone="proposed">Có người dự kiến</Badge> : <Badge tone={PERIOD_TONE[row.status.code] ?? 'neutral'}>{row.status.label}</Badge>)

const Section = ({ title, children }: { title?: string | null; children: ReactNode }) => (
  <section className="space-y-1.5">
    {title && <h4 className="text-sm font-semibold text-ink-2">{title}</h4>}
    {children}
  </section>
)

export function Citation({ source, quote, verified }: { source: string; quote: string; verified: boolean }) {
  return (
    <figure className="rounded-lg border border-line bg-neutral-bg p-2.5">
      <figcaption className="flex items-center gap-1.5 text-xs font-bold text-ink-2"><Icon n="book" size={14} />Căn cứ · {source}{verified ? '' : ' · chưa đối chiếu với văn bản gốc'}</figcaption>
      <blockquote className="mt-1 text-sm leading-snug text-ink-2">{quote}</blockquote>
    </figure>
  )
}

export function Timeline({ events }: { events: { text: string; at: string }[] }) {
  return (
    <ol className="space-y-1.5 text-sm">
      {events.map((e, i) => <li key={i} className="flex gap-3"><time dateTime={e.at} className="w-20 shrink-0 text-ink-2">{fmtAt(e.at)}</time><span>{e.text}</span></li>)}
    </ol>
  )
}

function RowView({ row }: { row: PeriodRow }) {
  const period = usePeriodLabel()
  const card = useContext(CardContext)
  const [open, setOpen] = useState<'pick' | 'makeup' | null>(null)
  const kind = card && pickKind(card, row)
  const planned = row.tag?.code === 'planned'
  const mayBookMakeup = card?.type === 'own_request' && row.status.code === 'makeup'
  const p = row.proposal
  const who = row.current_teacher?.name ?? (row.makeup_date ? `Dạy bù ${fmtDate(row.makeup_date)}` : null)
  return (
    <li className="space-y-1 py-2.5 first:pt-0 last:pb-0" data-period={row.period_id}>
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <span className="text-sm font-semibold text-ink">{fmtDay(row.date)}{row.period ? `, ${period(row.period).toLowerCase()}` : ''}</span>
        <span className="text-sm text-ink-2">{[row.class_name && `lớp ${row.class_name}`, row.subject].filter(Boolean).join(' · ')}</span>
        <span className="ml-auto"><PeriodStatus row={row} /></span>
      </div>
      {who && <p className="flex items-center gap-1.5 text-sm font-medium text-ink"><Icon n="user" size={15} className="text-ink-2" />{who}</p>}
      {!who && !planned && p && <p className="text-sm text-ink-2"><span className="font-semibold text-proposed">Hệ thống gợi ý: {p.teacher?.name ?? 'dạy bù'}</span>. {p.reason}</p>}
      {row.tag && !['check', 'makeup'].includes(row.tag.code) && <p className={`text-sm font-semibold ${planned ? 'text-proposed' : 'text-ink-2'}`}>{row.tag.label}</p>}
      {row.exemption_reason && <p className="text-sm text-warn-fg">Xin miễn: {row.exemption_reason}</p>}
      {kind && <Button icon="users" className="mt-1" data-action="pick" onClick={() => setOpen('pick')}>{planned ? 'Đổi người dự kiến' : kind === 'plan' ? 'Chọn người dự kiến' : 'Chọn người dạy'}</Button>}
      {mayBookMakeup && <Button icon="calendar" className="mt-1" data-action="makeup_slot" onClick={() => setOpen('makeup')}>Hẹn giờ dạy bù</Button>}
      {open === 'pick' && kind && <PickTeacher card={card} row={row} kind={kind} onClose={() => setOpen(null)} />}
      {open === 'makeup' && <MakeupSlot periodId={row.period_id} className={row.class_name ?? ''} onClose={() => setOpen(null)} />}
    </li>
  )
}

export function BlockView({ block }: { block: CardBlock }) {
  switch (block.type) {
    case 'facts':
      return (
        <Section title={block.title}>
          <dl className="facts-rows m-0 space-y-0 text-sm">
            {block.rows.map((r) => (
              <div key={r.label} className="facts-row grid grid-cols-[minmax(84px,auto)_minmax(0,1fr)] gap-x-4 border-b border-divider py-1.5 last:border-b-0">
                <dt className="text-ink-2">{r.label}</dt><dd className="m-0 font-medium text-ink">{r.value}</dd>
              </div>
            ))}
          </dl>
        </Section>
      )
    case 'period_rows':
      return <Section title={block.title}>{block.rows.some((r) => r.proposal) && <p className="text-sm text-ink-2">Hệ thống gợi ý theo thời khóa biểu và số tiết đã dạy thay. Tổ trưởng chọn, Ban Giám hiệu duyệt.</p>}<ul className="divide-y divide-divider">{block.rows.map((r) => <RowView key={r.period_id} row={r} />)}</ul></Section>
    case 'checks':
      return (
        <Section title={block.title}>
          <ul className="space-y-1.5 text-sm">
            {block.items.map((c, i) => (
              <li key={i} className="flex gap-2"><Icon n={c.level === 'warn' ? 'warn' : 'check'} size={16} className={`mt-0.5 ${c.level === 'warn' ? 'text-warn-fg' : 'text-ok-fg'}`} /><span><b className="font-semibold">{c.title}.</b> {c.result}</span></li>
            ))}
          </ul>
        </Section>
      )
    case 'citation':
      return <Citation {...block} />
    case 'impact_notes':
      return (
        <Section title={block.title}>
          <ul className="space-y-1 text-sm">
            {block.items.map((n, i) => <li key={i} className={`flex gap-2 ${n.tone === 'warning' || n.tone === 'danger' ? 'font-medium text-warn-fg' : 'text-ink-2'}`}><Icon n={n.tone === 'warning' || n.tone === 'danger' ? 'warn' : 'eye'} size={15} className="mt-0.5" />{n.text}</li>)}
          </ul>
        </Section>
      )
    case 'timeline':
      return block.events.length ? (
        <details><summary className="inline-flex min-h-11 cursor-pointer items-center gap-1.5 text-sm font-semibold text-ink-2"><Icon n="clock" size={15} />{block.title ?? 'Diễn biến'} ({block.events.length})</summary><Timeline events={block.events} /></details>
      ) : null
  }
}

export function CardView({ card, bare, skip = [], hideActions, onDone }: { card: Card; bare?: boolean; skip?: CardBlock['type'][]; hideActions?: boolean; onDone?: (data: unknown, action: CardAction) => void }) {
  return (
    <CardContext.Provider value={card}>
    <article data-card={card.type} data-case={card.case_id ?? undefined} aria-label={card.title} className={bare ? 'space-y-3 text-ink' : 'surface-solid space-y-3 p-4 text-ink'}>
      <header className="space-y-1">
        <div className="flex flex-wrap items-start gap-x-2 gap-y-1">
          {!bare && <h3 className="min-w-0 flex-1 text-base font-semibold leading-snug">{card.title}</h3>}
          <CardBadgeView badge={card.badge} />
        </div>
        {card.subtitle && <p className="text-sm text-ink-2">{card.subtitle}</p>}
      </header>
      {card.blocks.filter((b) => !skip.includes(b.type)).map((b, i) => <BlockView key={i} block={b} />)}
      {card.stamp && <p className="rounded-lg bg-neutral-bg px-3 py-2 text-sm text-ink-2">{card.stamp.text}.</p>}
      {!hideActions && <ActionBar card={card} onDone={onDone} className={card.type === 'assigned_to_me' && card.actions.length <= 2 ? 'max-md:sticky max-md:bottom-[calc(66px+max(10px,env(safe-area-inset-bottom)))] max-md:bg-white max-md:py-2' : ''} />}
      {!hideActions && card.type === 'own_request' && card.actions.some((a) => a.id === 'handover' && !a.disabled_reason) && <HandoverFile caseId={card.case_id!} />}
    </article>
    </CardContext.Provider>
  )
}
