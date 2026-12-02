import { useEffect, useRef, useState } from 'react'
import { Icon } from '../ui/Icon'
import { Badge, Button } from '../ui/kit'
import { ABSENT, parseSlot } from '../data/scenario'
import { DAY_NAMES, fmt, dateOf, periodLabel } from '../data/dates'
import { tLabel } from '../data/school'
import type { Plan } from '../data/planner'
import { effectivePlan, useStore, pkg } from '../state/store'
import { isException, prefOutcome } from '../state/derive'

/** Nhãn giờ dạy bù "tuần|ngày|tiết": Thứ Tư 09/12/2026, chiều · tiết 3 */
export const slotLabel = (slot: string) => { const { week, day, period } = parseSlot(slot); return `${DAY_NAMES[day]} ${fmt(dateOf(week, day))}, ${periodLabel(period).toLowerCase()}` }

const KIND = { sub: { label: 'Dạy thay', icon: 'user' }, swap: { label: 'Đổi tiết', icon: 'swap' }, makeup: { label: 'Tự học · dạy bù', icon: 'book' } } as const

export function PlanCard({ plan, recommended, chosen, onChoose, canEdit, compact }: { plan: Plan; recommended: boolean; chosen: boolean; onChoose: () => void; canEdit: boolean; compact?: boolean }) {
  const k = KIND[plan.kind]
  return (
    <article aria-label={`${k.label}: ${plan.title}`} className={`flex h-full flex-col gap-2 rounded-2xl bg-white p-3.5 ${chosen ? 'ring-[3px] ring-ink' : 'ring-1 ring-line'}`}>
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="inline-flex items-center gap-1 rounded-full bg-info-bg px-2 py-0.5 text-xs font-semibold text-info-fg"><Icon n={k.icon} size={13} />{k.label}</span>
        {recommended && <Badge tone="proposed">Đề xuất</Badge>}
        {chosen && <Badge tone="committed" icon="check">Đang chọn</Badge>}
      </div>
      <h3 className="text-[15px] font-bold leading-snug">{plan.title}</h3>
      <ul className="space-y-1 text-[13px] leading-snug text-ink-2">
        {plan.reasons.slice(0, compact ? 3 : 4).map((r) => (<li key={r} className="flex gap-1.5"><Icon n="check" size={14} className="mt-0.5 text-committed" />{r}</li>))}
        {plan.warnings.map((w) => (<li key={w} className="flex gap-1.5 font-semibold text-pending"><Icon n="warn" size={14} className="mt-0.5" />{w}</li>))}
      </ul>
      <p className="mt-auto border-t border-line pt-2 text-[13px] font-semibold text-ink">{plan.effect}</p>
      {canEdit && <Button big v="secondary" onClick={onChoose} disabled={chosen} aria-pressed={chosen}>{chosen ? 'Đang chọn' : 'Chọn phương án này'}</Button>}
    </article>
  )
}

/** Cover flow 3D dùng chung: thẻ giữa rõ, hai bên nghiêng mờ; ← → hoặc chấm bên dưới để lật. */
export function CoverFlow<T>({ items, idx, setIdx, render, keyOf, labelOf, label, height = 345, width = 300 }: {
  items: T[]; idx: number; setIdx: (n: number) => void; render: (it: T, i: number) => React.ReactNode
  keyOf: (it: T) => string; labelOf: (it: T) => string; label: string; height?: number | string; width?: number
}) {
  // Lăn chuột (dọc hoặc ngang) trên băng chuyền để chuyển thẻ. Ở thẻ đầu/cuối thì trả lại cho trang cuộn tiếp.
  const stage = useRef<HTMLDivElement>(null)
  const cur = useRef({ idx, n: items.length, setIdx })
  cur.current = { idx, n: items.length, setIdx }
  useEffect(() => {
    const el = stage.current
    if (!el) return
    let acc = 0, last = 0
    const onWheel = (e: WheelEvent) => {
      const { idx: i, n, setIdx: set } = cur.current
      const dl = Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY
      const dir = Math.sign(dl)
      if (!dir || (dir < 0 && i === 0) || (dir > 0 && i === n - 1)) { acc = 0; return }
      e.preventDefault()
      acc += dl
      const now = performance.now()
      if (Math.abs(acc) >= 40 && now - last > 260) { set(i + dir); last = now; acc = 0 }
    }
    el.addEventListener('wheel', onWheel, { passive: false })
    return () => el.removeEventListener('wheel', onWheel)
  }, [])
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === 'ArrowRight') { e.preventDefault(); setIdx(Math.min(items.length - 1, idx + 1)) }
    if (e.key === 'ArrowLeft') { e.preventDefault(); setIdx(Math.max(0, idx - 1)) }
  }
  return (
    <div role="group" aria-roledescription="băng chuyền" aria-label={`${label}: ${idx + 1} trên ${items.length}`} onKeyDown={onKey}>
      <div ref={stage} className="cf-stage relative mx-auto w-full overflow-hidden" style={{ height }} data-testid="coverflow">
        {items.map((it, i) => {
          const o = i - idx
          const style = { width, marginLeft: -width / 2, transform: `translateX(${o * 72}%) translateZ(${-Math.abs(o) * 140}px) rotateY(${-o * 42}deg) scale(${o === 0 ? 1 : 0.88})`, opacity: o === 0 ? 1 : 0.7, zIndex: 10 - Math.abs(o), filter: o === 0 ? 'none' : 'saturate(0.8)' }
          return (
            <div key={keyOf(it)} className="cf-card absolute left-1/2 top-0 h-full" style={style} inert={o !== 0 ? true : undefined} aria-hidden={o !== 0}>
              {render(it, i)}
            </div>
          )
        })}
        {idx > 0 && <button type="button" aria-label="Thẻ trước" onClick={() => setIdx(idx - 1)} className="absolute left-0 top-1/2 z-20 grid size-11 -translate-y-1/2 place-items-center rounded-full bg-white shadow-lg"><Icon n="left" /></button>}
        {idx < items.length - 1 && <button type="button" aria-label="Thẻ sau" onClick={() => setIdx(idx + 1)} className="absolute right-0 top-1/2 z-20 grid size-11 -translate-y-1/2 place-items-center rounded-full bg-white shadow-lg"><Icon n="right" /></button>}
      </div>
      <div className="mt-1 flex justify-center gap-2" role="tablist" aria-label={label}>
        {items.map((it, i) => (<button key={keyOf(it)} role="tab" type="button" aria-selected={i === idx} aria-label={labelOf(it)} onClick={() => setIdx(i)} className={`h-3 rounded-full transition-all ${i === idx ? 'w-8 bg-ink' : 'w-3 bg-white ring-1 ring-ink'}`} />))}
      </div>
    </div>
  )
}

function useSel() {
  const { s } = useStore()
  const P = pkg(s)
  const key = P.some((p) => p.key === s.leave.selected) ? s.leave.selected! : P[0].key
  return { key, pp: P.find((p) => p.key === key)!, eff: effectivePlan(s, key)! }
}

/** Phương án của tiết đang chọn: cover flow 3D hoặc bảng phẳng (cùng nội dung, cùng thao tác). */
export function Alternatives({ canEdit, mobile = false, bare = false }: { canEdit: boolean; mobile?: boolean; bare?: boolean }) {
  const { s, d } = useStore()
  const { key, pp, eff } = useSel()
  const [idx, setIdx] = useState(0)
  const [showCand, setShowCand] = useState(false)
  const order = pp.plans
  useEffect(() => { setIdx(Math.max(0, order.findIndex((p) => p.kind === eff.kind))); setShowCand(false) }, [key]) // eslint-disable-line react-hooks/exhaustive-deps
  const choose = (p: Plan) => d({ t: 'choose', key, plan: p.id })
  const renderCard = (p: Plan) => {
    const shown = p.kind === eff.kind ? eff : p
    return <PlanCard plan={shown} recommended={pp.recommended === p.kind} chosen={p.kind === eff.kind} onChoose={() => choose(p)} canEdit={canEdit} compact />
  }
  const exc = isException(eff) && !s.leave.edited[key]
  const n = pkg(s).findIndex((p) => p.key === key) + 1
  const pref = s.leave.pref[key]
  const usingPref = !!pref && s.leave.makeupAt[key] === pref && eff.kind === 'makeup'
  return (
    <section aria-label="Phương án cho tiết đang chọn" className={bare ? '' : 'surface p-3'}>
      {!bare && (
        <div className="mb-2 flex flex-wrap items-center gap-2 px-1">
          <h3 className="mr-auto text-[15px] font-bold">Tiết {n}: {DAY_NAMES[pp.cell.day]} {fmt(dateOf(1, pp.cell.day))}, lớp {pp.cell.class}, {periodLabel(pp.cell.period).toLowerCase()}</h3>
          <span className="text-[13px] font-medium text-ink-2">{s.plans === 'cover' && !mobile ? 'Kiểu xem: cover flow 3D' : 'Kiểu xem: phẳng'}</span>
        </div>
      )}
      {pref && (
        <div className="mx-1 mb-2 flex flex-wrap items-center gap-2 rounded-lg bg-info-bg px-3 py-2 text-[13.5px] text-info-fg">
          <Icon n="clock" size={16} /><span className="min-w-0 flex-1"><b>{tLabel(ABSENT)} gợi ý dạy bù {slotLabel(pref)}</b>{!usingPref && <span className="block text-[12.5px]">Nếu bạn chọn cách khác, giáo viên sẽ được báo lý do khi gói được duyệt.</span>}</span>
          {canEdit && (usingPref ? <Badge tone="committed" icon="check">Đang dùng giờ này</Badge> : <Button v="secondary" className="!min-h-10" onClick={() => d({ t: 'makeupAt', key, slot: pref })}>Dùng giờ này</Button>)}
          {canEdit && !usingPref && (() => { const o = prefOutcome(s, key); return (
            <div className="w-full rounded-lg bg-white p-2.5 text-ink">
              <p className="text-[12.5px] font-semibold text-ink-2">Lý do giáo viên sẽ thấy (hệ thống tự viết)</p>
              <p className="text-[13.5px]">{o?.reason}</p>
              <label className="mt-2 block text-[12.5px] font-semibold text-ink-2" htmlFor={`pn-${key}`}>Chú thích thêm (không bắt buộc)</label>
              <input id={`pn-${key}`} value={s.leave.prefNote[key] ?? ''} onChange={(e) => d({ t: 'leave', v: { prefNote: { ...s.leave.prefNote, [key]: e.target.value } } })} placeholder="Ví dụ: chiều thứ Tư lớp đi trải nghiệm" className="mt-1 min-h-11 w-full rounded-xl border border-input-edge bg-white px-3 text-[14px] text-ink placeholder:text-ink-3" />
            </div>) })()}
        </div>
      )}
      {exc && <p className="mx-1 mb-2 flex gap-1.5 rounded-lg bg-pending-bg px-2 py-1.5 text-[13px] font-semibold text-pending"><Icon n="warn" size={15} className="mt-0.5" />Người dạy thay chưa đúng chuyên môn: cần tổ trưởng xem.</p>}
      {s.plans === 'cover' && !mobile ? (
        <div className="rounded-2xl bg-neutral-bg p-2"><CoverFlow items={order} idx={idx} setIdx={setIdx} render={(p) => renderCard(p)} keyOf={(p) => p.id} labelOf={(p) => KIND[p.kind].label} label="Phương án của tiết này" /></div>
      ) : (
        <div className={mobile ? 'space-y-2' : 'grid gap-3 md:grid-cols-3'} role="group" aria-label="Các phương án của tiết này">{order.map((p) => <div key={p.id}>{renderCard(p)}</div>)}</div>
      )}
      {eff.kind === 'sub' && canEdit && pp.candidates.length > 1 && (
        <div className="mt-3">
          <Button v="secondary" icon="users" className="w-full md:w-auto" aria-expanded={showCand} onClick={() => setShowCand((v) => !v)}>Đổi người dạy thay</Button>
          {showCand && (
            <ul className="surface-solid mt-2 divide-y divide-line overflow-hidden" aria-label="Người trống tiết này">
              {pp.candidates.slice(0, 5).map((c) => (
                <li key={c.id}>
                  <button type="button" onClick={() => { d({ t: 'override', key, who: c.id }); setShowCand(false) }} aria-pressed={eff.who === c.id} className={`flex min-h-12 w-full items-start gap-2 px-3 py-2 text-left hover:bg-neutral-bg ${eff.who === c.id ? 'bg-neutral-bg' : ''}`}>
                    <span className="mt-0.5 grid size-5 shrink-0 place-items-center rounded-full border-2 border-ink">{eff.who === c.id && <span className="size-2.5 rounded-full bg-ink" />}</span>
                    <span className="min-w-0 flex-1"><span className="block text-[14px] font-bold">{tLabel(c.id)}</span><span className="block text-[13px] leading-snug text-ink-2">{[...c.reasons.slice(0, 3), ...c.warnings].join(' · ')}</span></span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      
    </section>
  )
}
