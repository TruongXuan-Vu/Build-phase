import { useEffect, useRef, type KeyboardEvent, type ReactNode } from 'react'
import { Icon } from './Icon'

export function CoverFlow<T>({ items, idx, setIdx, render, keyOf, labelOf, label, height = 345, width = 300 }: {
  items: T[]; idx: number; setIdx: (n: number) => void; render: (it: T, i: number) => ReactNode
  keyOf: (it: T) => string; labelOf: (it: T) => string; label: string; height?: number | string; width?: number
}) {
  const group = useRef<HTMLDivElement>(null)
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
  const step = (n: number) => { setIdx(n); group.current?.focus() }
  const onKey = (e: KeyboardEvent) => {
    if (e.key === 'ArrowRight') { e.preventDefault(); setIdx(Math.min(items.length - 1, idx + 1)) }
    if (e.key === 'ArrowLeft') { e.preventDefault(); setIdx(Math.max(0, idx - 1)) }
  }
  return (
    <div ref={group} tabIndex={-1} role="group" aria-roledescription="băng chuyền" aria-label={`${label}: ${idx + 1} trên ${items.length}`} onKeyDown={onKey}>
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
        {idx > 0 && <button type="button" aria-label="Thẻ trước" onClick={() => step(idx - 1)} className="absolute left-0 top-1/2 z-20 grid size-11 -translate-y-1/2 place-items-center rounded-full bg-white shadow-lg"><Icon n="left" /></button>}
        {idx < items.length - 1 && <button type="button" aria-label="Thẻ sau" onClick={() => step(idx + 1)} className="absolute right-0 top-1/2 z-20 grid size-11 -translate-y-1/2 place-items-center rounded-full bg-white shadow-lg"><Icon n="right" /></button>}
      </div>
      {items.length > 1 && <div className="mt-3 flex flex-wrap justify-center gap-2" role="tablist" aria-label={label}>
        {items.map((it, i) => (<button key={keyOf(it)} role="tab" type="button" aria-selected={i === idx} aria-label={labelOf(it)} onClick={() => setIdx(i)} className={`h-3 rounded-full transition-all ${i === idx ? 'w-8 bg-ink' : 'w-3 bg-white ring-1 ring-ink'}`} />))}
      </div>}
    </div>
  )
}
