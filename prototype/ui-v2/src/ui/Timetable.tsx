import { useRef, useState, type KeyboardEvent } from 'react'
import { DAYS, PERIODS, cellOfClass, cellOfTeacher, tLabel, T } from '../data/school'
import { BELL, DAY_NAMES, DAY_SHORT, TODAY_DAY, dateOf, fmtShort, hhmm, nowPos, periodLabel, periodShort } from '../data/dates'
import { useNow } from './useNow'
import { NONLESSON, SUBJECTS } from '../data/subjects'
import type { Cell } from '../data/types'
import { Icon } from './Icon'
import { ovKey, type Overlay } from '../state/derive'

interface Props {
  mode: 'class' | 'teacher'
  id: string
  week: number
  overlays?: Map<string, Overlay>
  selected?: string | null // `${day}|${period}`
  onSelect?: (slot: string) => void
  compact?: boolean // điện thoại: ô thấp hơn, chữ gọn
  caption: string
  highlightToday?: boolean
  /** Giãn hàng theo chiều cao còn lại: số px phía trên và dưới bảng cần trừ đi */
  fill?: number
}

const STATUS_TEXT = { pending: 'Cần người', proposed: 'Đề xuất', committed: 'Đã chốt' } as const
const STATUS_ICON = { pending: 'warn', proposed: 'spark', committed: 'check' } as const

function baseText(c: Cell | undefined, mode: 'class' | 'teacher') {
  if (!c) return { top: '', bottom: '' }
  if (c.kind !== 'lesson') return { top: NONLESSON[c.kind].label, bottom: '' }
  const top = c.subject ? SUBJECTS[c.subject].short : ''
  const bottom = mode === 'class' ? c.teachers.map((t) => T.get(t)?.alias ?? t).join(' · ') : c.class
  return { top, bottom }
}

/** Lưới thời khóa biểu: role="grid", một điểm dừng Tab, di chuyển bằng phím mũi tên (roving tabindex). Không blur bên trong. */
export function Timetable({ mode, id, week, overlays, selected, onSelect, compact, caption, highlightToday = true, fill }: Props) {
  const [pos, setPos] = useState({ r: 0, c: TODAY_DAY - 1 })
  const ref = useRef<HTMLDivElement>(null)
  const rows = PERIODS
  const focusCell = (r: number, c: number) => {
    const rr = Math.max(0, Math.min(rows.length - 1, r)), cc = Math.max(0, Math.min(DAYS.length - 1, c))
    setPos({ r: rr, c: cc })
    ref.current?.querySelector<HTMLElement>(`[data-rc="${rr}-${cc}"]`)?.focus() // dời ngay, để phím bấm nhanh không bị mất bước
  }
  const onKey = (e: KeyboardEvent, r: number, c: number, slot: string) => {
    const k = e.key
    if (k === 'ArrowRight') { e.preventDefault(); focusCell(r, c + 1) }
    else if (k === 'ArrowLeft') { e.preventDefault(); focusCell(r, c - 1) }
    else if (k === 'ArrowDown') { e.preventDefault(); focusCell(r + 1, c) }
    else if (k === 'ArrowUp') { e.preventDefault(); focusCell(r - 1, c) }
    else if (k === 'Home') { e.preventDefault(); focusCell(r, 0) }
    else if (k === 'End') { e.preventDefault(); focusCell(r, DAYS.length - 1) }
    else if (k === 'Enter' || k === ' ') { e.preventDefault(); onSelect?.(slot) }
  }
  const rowH = compact ? 'min-h-[58px]' : 'min-h-[66px]'
  // "Bây giờ": chỉ ở tuần hiện tại, cột hôm nay
  const nowM = useNow()
  const live = highlightToday && week === 0
  const np = nowPos(nowM)
  const nowText = np.kind === 'in' ? `${periodLabel(np.period)} đang diễn ra, còn ${np.left} phút` : np.kind === 'break' ? `Giải lao, ${periodLabel(np.next).toLowerCase()} vào sau ${np.left} phút` : np.text
  const lineAt = (p: number) => (!live ? null : np.kind === 'in' && np.period === p ? np.frac : np.kind === 'break' && np.after === p ? 1 : null)
  return (
    <div className="overflow-hidden rounded-[var(--radius-card)]">
      {live && (
        <p className="mb-2 flex flex-wrap items-center gap-2 px-1 text-[13px] text-ink-2" data-testid="now-bar">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-now px-2.5 py-0.5 font-semibold text-white"><span className="size-2 rounded-full bg-white" aria-hidden="true" />Bây giờ {hhmm(nowM)}</span>
          <span className="font-medium text-ink">{DAY_NAMES[TODAY_DAY]} {fmtShort(dateOf(0, TODAY_DAY))}: {nowText}</span>
          <span className="rounded-full bg-neutral-bg px-2 py-0.5 text-[12px] font-semibold text-ink-2" title="Bản thử cố định ngày; giờ lấy theo đồng hồ máy (hoặc ?now=HH:MM trên địa chỉ)">Bản thử: ngày cố định, giờ theo máy</span>
        </p>
      )}
      <div ref={ref} role="grid" aria-label={caption} aria-rowcount={rows.length + 1} className="grid" style={{ gridTemplateColumns: `${compact ? 38 : 64}px repeat(5, minmax(0, 1fr))`, gap: compact ? 3 : 5 }}>
        <div role="row" className="contents">
          <div role="columnheader" className="sr-only">Tiết</div>
          <div aria-hidden="true" />
          {DAYS.map((d) => {
            const isToday = highlightToday && week === 0 && d === TODAY_DAY
            return (
              <div key={d} role="columnheader" className={`rounded-lg px-1 py-1.5 text-center ${isToday ? 'bg-btn-primary text-white' : 'bg-neutral-bg text-ink'}`}>
                <div className="text-[13px] font-semibold leading-tight">{compact ? DAY_SHORT[d] : DAY_NAMES[d]}</div>
                <div className={`text-xs leading-tight ${isToday ? 'text-white' : 'text-ink-2'}`}>{fmtShort(dateOf(week, d))}{isToday && !compact ? ' · Hôm nay' : ''}</div>
              </div>
            )
          })}
        </div>
        {rows.map((p, r) => (
          <div key={p} role="row" className="contents">
            <div role="rowheader" className={`flex flex-col items-center justify-center rounded-lg bg-neutral-bg px-1 text-center ${p === 6 ? 'mt-2' : ''}`}>
              <span className="text-[13px] font-semibold leading-tight">{compact ? periodShort(p) : periodLabel(p).replace('Chiều · ', 'Chiều ')}</span>
              {!compact && <span className="text-[11px] font-medium text-ink-2">{hhmm(BELL[p][0])}</span>}
              {!compact && p === 6 && <span className="text-[11px] font-semibold text-ink-2">buổi chiều</span>}
            </div>
            {DAYS.map((d, c) => {
              const slot = `${d}|${p}`
              const base = mode === 'class' ? cellOfClass(id, d, p) : cellOfTeacher(id, d, p)
              const ov = overlays?.get(ovKey(mode, id, d, p))
              const showGhost = ov?.ghost && (ov.status !== 'committed' || true)
              const subj = showGhost ? ov!.ghost!.subject : base?.subject ?? null
              const nl = !showGhost && base && base.kind !== 'lesson' ? NONLESSON[base.kind] : null
              const hasContent = !!base || !!showGhost
              const bg = nl ? '#F0F0F0' : hasContent ? '#FFFFFF' : 'transparent'
              const fg = '#1A1F1C'
              const dot = subj ? SUBJECTS[subj].bg : null
              const t = baseText(base, mode)
              const top = showGhost ? (ov!.ghost!.subject ? SUBJECTS[ov!.ghost!.subject!].short : 'Tự học') : t.top
              const bottom = showGhost ? ov!.ghost!.text : t.bottom
              const cls = ov ? `cell-${ov.status}` : ''
              const isSel = selected === slot
              const line = d === TODAY_DAY ? lineAt(p) : null
              const isNow = line !== null && np.kind === 'in'
              const aria = `${DAY_NAMES[d]}, ${periodLabel(p)}${mode === 'class' ? `, lớp ${id}` : ''}: ${hasContent ? `${top} ${bottom}`.trim() : 'trống'}${ov ? `. ${STATUS_TEXT[ov.status]}: ${ov.label}${ov.edited ? ', đã chỉnh' : ''}` : ''}${isNow ? '. Đang diễn ra' : ''}`
              return (
                <div
                  key={d}
                  role="gridcell"
                  data-rc={`${r}-${c}`}
                  data-slot={slot}
                  data-status={ov?.status ?? ''}
                  tabIndex={pos.r === r && pos.c === c ? 0 : -1}
                  aria-label={aria}
                  aria-selected={onSelect ? isSel : undefined}
                  onFocus={() => setPos({ r, c })}
                  onClick={() => onSelect?.(slot)}
                  onKeyDown={(e) => onKey(e, r, c, slot)}
                  className={`relative flex ${rowH} scroll-mb-40 flex-col justify-between overflow-hidden rounded-[var(--radius-cell)] px-1.5 py-1 text-left ${p === 6 ? 'mt-2' : ''} ${cls} ${onSelect ? 'cursor-pointer' : ''} ${hasContent ? 'border border-cell-edge' : ''} ${isNow ? 'ring-2 ring-now ring-inset' : ''}`}
                  style={{ minHeight: fill ? `clamp(${compact ? 58 : 66}px, calc((100dvh - ${fill}px) / ${rows.length}), 104px)` : undefined, background: bg, color: fg, boxShadow: isSel ? '0 0 0 3px #1a1f1c, 0 0 0 5px #fff' : undefined }}
                >
                  {line !== null && (
                    <span className="pointer-events-none absolute inset-x-0 z-0 h-0.5 bg-now" style={{ top: `calc(${(line * 100).toFixed(1)}% - 1px)` }} aria-hidden="true">
                      <span className="absolute left-0 -top-[3px] size-2 rounded-full bg-now" />
                    </span>
                  )}
                  {hasContent ? (
                    <>
                      <div className="relative z-[1] min-w-0">
                        <div className={`${compact ? 'text-[13px]' : 'text-sm'} flex items-center gap-1 font-semibold leading-snug`}>{dot && <span className="inline-block size-2.5 shrink-0 rounded-full" style={{ background: dot, boxShadow: 'inset 0 0 0 1px rgba(0,0,0,0.3)' }} aria-hidden="true" />}{top}</div>
                        <div className={`${compact ? 'text-[12px]' : 'text-[13px]'} font-medium leading-snug`}>{bottom}</div>
                      </div>
                      {ov && (
                        <div className={`relative z-[1] mt-0.5 flex items-center gap-1 rounded-md px-1 py-px text-[11px] font-bold leading-snug text-ink ${ov.status === 'pending' ? 'bg-warn-bg text-warn-fg' : ov.status === 'proposed' ? 'bg-proposed-bg text-proposed-fg' : 'bg-ok-bg text-ok-fg'}`}>
                          <Icon n={STATUS_ICON[ov.status]} size={12} />
                          <span className="truncate">{compact ? (ov.short ?? STATUS_TEXT[ov.status]) : `${ov.short ?? STATUS_TEXT[ov.status]}${ov.edited ? ' · đã chỉnh' : ''}`}</span>
                        </div>
                      )}
                    </>
                  ) : (
                    <span className="m-auto text-xs font-medium text-ink-3" aria-hidden="true">Trống</span>
                  )}
                </div>
              )
            })}
          </div>
        ))}
      </div>
    </div>
  )
}

export function Legend() {
  return (
    <ul className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[13px] font-medium text-ink-2" aria-label="Chú thích trạng thái ô">
      <li className="flex items-center gap-1.5"><span className="cell-pending inline-grid size-5 place-items-center rounded bg-white text-pending"><Icon n="warn" size={11} /></span>Cần người</li>
      <li className="flex items-center gap-1.5"><span className="cell-proposed inline-grid size-5 place-items-center rounded bg-white text-proposed"><Icon n="spark" size={11} /></span>Đề xuất của trợ lý</li>
      <li className="flex items-center gap-1.5"><span className="cell-committed inline-grid size-5 place-items-center rounded bg-white text-committed"><Icon n="check" size={11} /></span>Đã chốt</li>
    </ul>
  )
}
export { tLabel }
