import { useRef, useState, type KeyboardEvent } from 'react'
import type { Change, Week } from '../api/types.ts'
import { DAY_NAMES, DAY_SHORT, fmtDay, fmtShort, weekdayOf } from '../data/dates'
import { subjectLook } from '../data/subjects'
import { badgeText, cellAt, nowPos, type Cell, type Who } from '../data/week'
import { useNow, useSchool } from '../state/school'
import { Icon } from './Icon'

const STATUS_TEXT = { pending: 'Cần người', proposed: 'Đề xuất', committed: 'Đã chốt' } as const
const STATUS_ICON = { pending: 'warn', proposed: 'spark', committed: 'check' } as const
const STATUS_LOOK = { pending: 'bg-warn-bg text-warn-fg', proposed: 'bg-proposed-bg text-proposed-fg', committed: 'bg-ok-bg text-ok-fg' } as const

interface Props {
  week: Week
  who: Who
  caption: string
  selected?: string | null
  onSelect?: (c: Change) => void
  compact?: boolean
  fill?: boolean
}

function useLive(week: Week) {
  const now = useNow()
  const periods = useSchool().data?.periods ?? week.periods
  const today = week.days.find((d) => d.date === now.iso && !d.holiday)
  return { now, today: today?.date ?? null, pos: nowPos(periods, now.minutes) }
}

function NowBar({ week }: { week: Week }) {
  const { now, today, pos } = useLive(week)
  if (!today) return null
  const period = (n: number) => week.periods.find((p) => p.period === n)?.label ?? `Tiết ${n}`
  const text = pos.kind === 'in' ? `${period(pos.period)} đang diễn ra, còn ${pos.left} phút` : pos.kind === 'break' ? `Giải lao, ${pos.next.label.toLowerCase()} vào sau ${pos.left} phút` : pos.text
  return (
    <p className="mb-1.5 flex flex-wrap items-center gap-2 px-1 text-sm text-ink-2" data-testid="now-bar">
      <span className="inline-flex items-center gap-1.5 rounded-full bg-now px-2.5 py-0.5 font-semibold text-white"><span className="size-2 rounded-full bg-white" aria-hidden="true" />Bây giờ {now.hhmm}</span>
      <span className="font-medium text-ink">{fmtDay(today)}: {text}</span>
    </p>
  )
}

const ariaOf = (cell: Cell | null, holiday: string | null) =>
  !cell ? (holiday ? `nghỉ lễ ${holiday}` : 'trống') : `${cell.subject} ${cell.detail}`.trim() + (cell.change ? `. ${STATUS_TEXT[cell.change.status]}: ${cell.change.label}` : '')

function MobileTimetable({ week, who, caption, selected, onSelect }: Omit<Props, 'compact' | 'fill'>) {
  const { today, pos: np } = useLive(week)
  const sessions = (
    [
      ['morning', 'Buổi sáng', week.periods.filter((p) => p.session === 'morning')],
      ['afternoon', 'Buổi chiều', week.periods.filter((p) => p.session === 'afternoon')],
    ] as const
  ).filter(([, , ps]) => ps.length > 0)

  return (
    <div className="space-y-4">
      <NowBar week={week} />
      {sessions.map(([key, title, ps]) => (
        <section key={key} className="space-y-1.5" aria-label={`${title}, ${caption}`}>
          <h3 className="px-1 text-sm font-semibold text-ink">{title}</h3>
          <div className="scroll-thin -mx-1 overflow-x-auto px-1 pb-1">
            <table className="w-full border-separate border-spacing-1" aria-label={`${caption}, ${title}`}>
              <thead>
                <tr>
                  <th scope="col" className="sticky left-0 z-20 min-w-[64px] rounded-lg bg-neutral-bg px-1.5 py-1.5 text-center text-xs font-semibold text-ink-2">
                    Ngày \ Tiết
                  </th>
                  {ps.map((p) => (
                    <th key={p.period} scope="col" className="min-w-[82px] rounded-lg bg-neutral-bg px-1.5 py-1.5 text-center align-middle">
                      <div className="text-xs font-semibold leading-tight text-ink">{p.label.replace('Chiều · ', '')}</div>
                      <div className="text-xs font-medium leading-tight text-ink-2">{p.starts_at}</div>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {week.days.map((d) => {
                  const isToday = d.date === today
                  return (
                    <tr key={d.date}>
                      <th scope="row" className={`sticky left-0 z-10 min-w-[64px] rounded-lg px-1.5 py-1.5 text-center align-middle ${isToday ? 'bg-btn-primary text-white' : 'bg-neutral-bg text-ink'}`}>
                        <div className="text-sm font-semibold leading-tight">{DAY_SHORT[weekdayOf(d.date)]}</div>
                        <div className={`text-xs font-medium leading-tight ${isToday ? 'text-white' : 'text-ink-2'}`}>{fmtShort(d.date)}</div>
                      </th>
                      {ps.map((p) => {
                        const cell = cellAt(week, who, d.date, p.period)
                        const ch = cell?.change ?? null
                        const look = cell && subjectLook(cell.subject)
                        const line = d.date !== today ? null : np.kind === 'in' && np.period === p.period ? np.frac : np.kind === 'break' && np.after === p.period ? 1 : null
                        const isNow = line !== null && np.kind === 'in'
                        const isSel = !!ch && selected === ch.period_id
                        const pick = !!(ch && onSelect)
                        const cls = `relative flex min-h-[56px] w-full flex-col justify-between overflow-hidden rounded-[var(--radius-cell)] px-1.5 py-1 text-left text-ink ${ch ? `cell-${ch.status}` : ''} ${pick ? 'cursor-pointer' : ''} ${cell ? 'border border-cell-edge bg-white' : d.holiday ? 'bg-neutral-bg' : 'bg-white/40'} ${isNow ? 'ring-2 ring-inset ring-now' : ''}`
                        const content = cell && look ? (
                          <>
                            <div className="flex items-center gap-1 text-xs font-semibold leading-snug">
                              <span className="inline-block size-2 shrink-0 rounded-full" style={{ background: look.dot, boxShadow: 'inset 0 0 0 1px rgba(0,0,0,0.3)' }} aria-hidden="true" />
                              <span className="truncate">{look.short}</span>
                            </div>
                            <div className="truncate text-xs font-medium leading-snug text-ink-2">{cell.detail}</div>
                            {ch && (
                              <div className={`mt-0.5 inline-flex min-w-0 items-center gap-1 rounded px-1 py-px text-xs font-semibold leading-snug ${STATUS_LOOK[ch.status]}`}>
                                <Icon n={STATUS_ICON[ch.status]} size={11} />
                                <span className="truncate">{badgeText(ch, who)}</span>
                              </div>
                            )}
                          </>
                        ) : (
                          <span className="m-auto text-xs font-medium text-ink-3" aria-hidden="true">{d.holiday ? 'Nghỉ' : ''}</span>
                        )
                        return (
                          <td key={p.period} className="p-0 align-top">
                            {pick ? (
                              <button type="button" data-date={d.date} data-period={ch.period_id} data-status={ch.status}
                                aria-label={`${fmtDay(d.date)}, ${p.label}${who.mode === 'class' ? `, lớp ${who.id}` : ''}: ${ariaOf(cell, d.holiday)}${isNow ? '. Đang diễn ra' : ''}. Nhấn để mở`}
                                aria-pressed={isSel || undefined} title={ch.label}
                                onClick={() => onSelect(ch)}
                                className={cls}
                                style={{ boxShadow: isSel ? '0 0 0 3px var(--color-ink), 0 0 0 5px var(--card-bg)' : undefined }}>
                                {content}
                              </button>
                            ) : (
                              <div data-date={d.date} data-period={ch?.period_id} data-status={ch?.status ?? ''} className={cls}>
                                {content}
                              </div>
                            )}
                          </td>
                        )
                      })}
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </section>
      ))}
    </div>
  )
}

export function Timetable({ week, who, caption, selected, onSelect, compact, fill }: Props) {
  const { today, pos: np } = useLive(week)
  const [pos, setPos] = useState({ r: 0, c: Math.max(0, week.days.findIndex((d) => d.date === today)) })
  const ref = useRef<HTMLDivElement>(null)
  const { days, periods } = week
  if (compact) return <MobileTimetable week={week} who={who} caption={caption} selected={selected} onSelect={onSelect} />
  const focusCell = (r: number, c: number) => {
    const rr = Math.max(0, Math.min(periods.length - 1, r)), cc = Math.max(0, Math.min(days.length - 1, c))
    setPos({ r: rr, c: cc })
    ref.current?.querySelector<HTMLElement>(`[data-rc="${rr}-${cc}"]`)?.focus()
  }
  const onKey = (e: KeyboardEvent, r: number, c: number, change: Change | null) => {
    const move: Record<string, [number, number]> = { ArrowRight: [r, c + 1], ArrowLeft: [r, c - 1], ArrowDown: [r + 1, c], ArrowUp: [r - 1, c], Home: [r, 0], End: [r, days.length - 1] }
    if (move[e.key]) focusCell(...move[e.key])
    else if ((e.key === 'Enter' || e.key === ' ') && change) onSelect?.(change)
    else return
    e.preventDefault()
  }
  return (
    <div className="flex flex-auto flex-col">
      <NowBar week={week} />
      <div ref={ref} role="grid" aria-label={caption} aria-rowcount={periods.length + 1} className={`grid flex-auto ${compact ? '' : `tt ${fill ? 'tt-fill' : ''}`}`} style={{ gridTemplateColumns: `${compact ? 38 : 64}px repeat(${days.length}, minmax(0, 1fr))`, gridTemplateRows: `auto repeat(${periods.length}, minmax(${compact ? '58px' : 'var(--row-min)'}, 1fr))`, gap: compact ? 3 : 4 }}>
        <div role="row" className="contents">
          <div role="columnheader" className="sr-only">Tiết</div>
          <div aria-hidden="true" />
          {days.map((d) => {
            const isToday = d.date === today
            return (
              <div key={d.date} role="columnheader" className={`rounded-lg px-1 py-1 text-center ${isToday ? 'bg-btn-primary text-white' : 'bg-neutral-bg text-ink'}`}>
                <div className="text-sm font-semibold leading-tight">{(compact ? DAY_SHORT : DAY_NAMES)[weekdayOf(d.date)]}</div>
                <div className={`text-xs leading-tight ${isToday ? 'text-white' : 'text-ink-2'}`}>{fmtShort(d.date)}{!compact && (d.holiday ? ` · ${d.holiday}` : isToday ? ' · Hôm nay' : '')}</div>
              </div>
            )
          })}
        </div>
        {periods.map((p, r) => {
          const afternoon = p.session === 'afternoon' && periods[r - 1]?.session === 'morning'
          return (
            <div key={p.period} role="row" className="contents">
              <div role="rowheader" className={`flex flex-col items-center justify-center overflow-hidden rounded-lg bg-neutral-bg px-1 text-center leading-tight ${afternoon ? 'mt-1.5' : ''}`}>
                <span className="text-sm font-semibold leading-tight">{compact ? p.short : p.label.replace('Chiều · Tiết ', 'Chiều ')}</span>
                {!compact && <span className="tt-time text-xs font-medium leading-tight text-ink-2">{p.starts_at}</span>}
              </div>
              {days.map((d, c) => {
                const cell = cellAt(week, who, d.date, p.period)
                const ch = cell?.change ?? null
                const look = cell && subjectLook(cell.subject)
                const line = d.date !== today ? null : np.kind === 'in' && np.period === p.period ? np.frac : np.kind === 'break' && np.after === p.period ? 1 : null
                const isNow = line !== null && np.kind === 'in'
                const isSel = !!ch && selected === ch.period_id
                const pick = ch && onSelect
                return (
                  <div key={d.date} role="gridcell" data-rc={`${r}-${c}`} data-date={d.date} data-period={ch?.period_id} data-status={ch?.status ?? ''} tabIndex={pos.r === r && pos.c === c ? 0 : -1}
                    aria-label={`${fmtDay(d.date)}, ${p.label}${who.mode === 'class' ? `, lớp ${who.id}` : ''}: ${ariaOf(cell, d.holiday)}${isNow ? '. Đang diễn ra' : ''}${pick ? '. Nhấn Enter để mở' : ''}`}
                    aria-selected={onSelect ? isSel : undefined} title={ch?.label}
                    onFocus={() => setPos({ r, c })} onClick={() => pick && onSelect(ch)} onKeyDown={(e) => onKey(e, r, c, ch)}
                    className={`tt-cell relative flex scroll-mb-40 flex-col overflow-hidden rounded-[var(--radius-cell)] px-1.5 py-1 text-left text-ink ${afternoon ? 'mt-1.5' : ''} ${ch ? `cell-${ch.status}` : ''} ${pick ? 'cursor-pointer' : ''} ${cell ? 'border border-cell-edge bg-white' : d.holiday ? 'bg-neutral-bg' : ''} ${isNow ? 'ring-2 ring-inset ring-now' : ''}`}
                    style={{ boxShadow: isSel ? '0 0 0 3px var(--color-ink), 0 0 0 5px var(--card-bg)' : undefined }}>
                    {line !== null && <span className="pointer-events-none absolute inset-x-0 z-0 h-0.5 bg-now" style={{ top: `calc(${(line * 100).toFixed(1)}% - 1px)` }} aria-hidden="true"><span className="absolute -top-[3px] left-0 size-2 rounded-full bg-now" /></span>}
                    {cell && look ? (
                      <div className={`tt-body relative z-[1] flex min-w-0 flex-auto flex-col justify-between ${ch ? 'tt-changed' : ''}`}>
                        <div className="tt-what min-w-0">
                          <div className={`flex items-center gap-1 font-semibold leading-snug ${compact ? 'text-xs' : 'text-sm'}`}><span className="inline-block size-2.5 shrink-0 rounded-full" style={{ background: look.dot, boxShadow: 'inset 0 0 0 1px rgba(0,0,0,0.3)' }} aria-hidden="true" /><span className="truncate">{look.short}</span></div>
                          <div className={`font-medium leading-snug ${compact ? 'line-clamp-2 text-xs' : 'truncate text-sm'}`}>{cell.detail}</div>
                        </div>
                        {ch && <div className={`flex min-w-0 items-center gap-1 rounded-md px-1 py-px text-xs font-bold leading-snug ${STATUS_LOOK[ch.status]}`}><Icon n={STATUS_ICON[ch.status]} size={12} />{!compact && <span className="truncate">{badgeText(ch, who)}</span>}</div>}
                      </div>
                    ) : <span className="m-auto text-xs font-medium text-ink-3" aria-hidden="true">{d.holiday ? 'Nghỉ' : compact ? '' : 'Trống'}</span>}
                  </div>
                )
              })}
            </div>
          )
        })}
      </div>
    </div>
  )
}

export function DayList({ week, who, date, onSelect }: { week: Week; who: Who; date: string; onSelect?: (c: Change) => void }) {
  const { today, pos } = useLive(week)
  const now = date === today && pos.kind === 'in' ? pos.period : null
  const holiday = week.days.find((d) => d.date === date)?.holiday
  const rows = week.periods.map((p) => ({ p, cell: cellAt(week, who, date, p.period) })).filter((x) => x.cell)
  if (!rows.length) return <p className="rounded-xl bg-neutral-bg px-4 py-6 text-center text-ink-2">{holiday ? `Nghỉ: ${holiday}` : 'Không có tiết nào.'}</p>
  return (
    <ol className="space-y-2" aria-label={`Các tiết ${fmtDay(date)}`}>
      {rows.map(({ p, cell }) => {
        const ch = cell!.change
        const body = (
          <>
            {now === p.period && <span className="mb-0.5 inline-flex items-center gap-1 rounded-full bg-now px-2 py-px text-xs font-bold text-white"><span className="size-1.5 rounded-full bg-white" aria-hidden="true" />Đang diễn ra</span>}
            <span className="block text-base font-bold leading-snug">{cell!.subject}</span>
            <span className="block text-sm font-medium leading-snug">{who.mode === 'teacher' ? `Lớp ${cell!.detail}` : cell!.detail}</span>
            {ch && <span className={`mt-1 inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-xs font-semibold ${STATUS_LOOK[ch.status]}`}><Icon n={STATUS_ICON[ch.status]} size={12} />{ch.label}</span>}
          </>
        )
        const cls = `min-h-14 flex-1 rounded-xl border border-line bg-white px-3 py-2 text-left text-ink ${ch ? `cell-${ch.status}` : ''} ${now === p.period ? 'ring-2 ring-now' : ''}`
        const style = { borderLeft: `8px solid ${subjectLook(cell!.subject).dot}` }
        return (
          <li key={p.period} className="flex gap-2">
            <span className="grid w-14 shrink-0 place-content-center rounded-xl bg-neutral-bg text-center text-sm font-bold leading-tight">{p.label.replace('Chiều · ', 'Chiều ').replace('Tiết ', 'T')}<span className="text-xs font-medium text-ink-2">{p.starts_at}</span></span>
            {ch && onSelect ? <button type="button" data-period={ch.period_id} onClick={() => onSelect(ch)} className={cls} style={style}>{body}</button> : <div className={cls} style={style}>{body}</div>}
          </li>
        )
      })}
    </ol>
  )
}

export function Legend() {
  return (
    <ul className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm font-medium text-ink-2" aria-label="Chú thích trạng thái ô">
      {(['pending', 'proposed', 'committed'] as const).map((s) => <li key={s} className="flex items-center gap-1.5"><span className={`cell-${s} inline-grid size-5 place-items-center rounded bg-white`}><Icon n={STATUS_ICON[s]} size={11} /></span>{STATUS_TEXT[s]}</li>)}
    </ul>
  )
}
