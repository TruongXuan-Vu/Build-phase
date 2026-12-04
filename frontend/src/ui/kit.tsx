import { useEffect, useRef, type ButtonHTMLAttributes, type ReactNode } from 'react'
import { Icon } from './Icon'

export const Logo = () => <span className="relative inline-block h-6 w-8 shrink-0" aria-hidden="true"><span className="absolute left-0 top-0 size-5 rounded-full bg-brand" /><span className="absolute left-2.5 top-1 size-5 rounded-full bg-brand-2 opacity-90" /></span>

type BtnProps = ButtonHTMLAttributes<HTMLButtonElement> & { v?: 'primary' | 'secondary' | 'ghost' | 'danger'; icon?: string; big?: boolean }
export function Button({ v = 'secondary', icon, big, className = '', children, ...p }: BtnProps) {
  const base = 'inline-flex items-center justify-center gap-2 rounded-xl font-semibold transition-[transform,background-color,box-shadow] duration-150 active:scale-[0.97] disabled:opacity-50 disabled:cursor-not-allowed disabled:active:scale-100'
  const size = big ? 'min-h-12 px-5 text-base' : 'min-h-11 px-4 text-sm'
  const look = {
    primary: 'bg-btn-primary text-white shadow-[0_8px_20px_rgba(0,0,0,0.28)] hover:bg-black',
    secondary: 'bg-white text-ink border border-input-edge hover:bg-neutral-bg',
    ghost: 'bg-transparent text-ink hover:bg-white/50',
    danger: 'bg-white text-danger border border-danger hover:bg-danger-bg',
  }[v]
  return (
    <button type="button" className={`${base} ${size} ${look} ${className}`} {...p}>
      {icon && <Icon n={icon} size={big ? 20 : 18} />}
      {children}
    </button>
  )
}

export type Tone = 'pending' | 'proposed' | 'committed' | 'danger' | 'neutral' | 'info'
const TONE: Record<Tone, string> = {
  pending: 'bg-warn-bg text-warn-fg border-warn-fg',
  proposed: 'bg-proposed-bg text-proposed-fg border-proposed-fg border-dashed',
  committed: 'bg-ok-bg text-ok-fg border-ok-fg',
  danger: 'bg-bad-bg text-bad-fg border-bad-fg',
  neutral: 'bg-neutral-bg text-neutral-fg border-line',
  info: 'bg-info-bg text-info-fg border-info-fg',
}
const TONE_ICON: Record<Tone, string> = { pending: 'warn', proposed: 'spark', committed: 'check', danger: 'warn', neutral: 'clock', info: 'eye' }
export function Badge({ tone = 'neutral', children, icon }: { tone?: Tone; children: ReactNode; icon?: string }) {
  return (
    <span className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-semibold ${TONE[tone]}`}>
      <Icon n={icon ?? TONE_ICON[tone]} size={13} />
      {children}
    </span>
  )
}

export function Dialog({ title, onClose, children, actions, sheet, wide, aside }: { title: string; onClose: () => void; children: ReactNode; actions?: ReactNode; sheet?: boolean; wide?: boolean; aside?: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const root = document.getElementById('root')!
    const outermost = !root.hasAttribute('data-dialog-open')
    root.setAttribute('data-dialog-open', 'true')
    const prev = document.activeElement as HTMLElement | null
    ref.current?.focus()
    return () => {
      if (outermost) root.removeAttribute('data-dialog-open')
      prev?.focus()
    }
  }, [])
  useEffect(() => {
    const onLostFocus = (e: KeyboardEvent) => {
      if (document.activeElement !== document.body || [...document.querySelectorAll('[role=dialog]')].at(-1) !== ref.current) return
      if (e.key === 'Escape') onClose()
      else if (e.key === 'Tab') { e.preventDefault(); ref.current?.focus() }
    }
    document.addEventListener('keydown', onLostFocus)
    return () => document.removeEventListener('keydown', onLostFocus)
  }, [onClose])
  const onKey = (e: React.KeyboardEvent) => {
    e.stopPropagation()
    if (e.key === 'Escape') onClose()
    if (e.key === 'Tab') {
      const f = ref.current!.querySelectorAll<HTMLElement>('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])')
      if (!f.length) return
      const first = f[0], last = f[f.length - 1]
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus() }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus() }
    }
  }
  return (
    <div className={`fixed inset-0 z-50 flex justify-center ${sheet ? 'items-end' : 'items-center p-4'}`} style={{ background: 'rgba(15,23,42,0.62)' }} onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div ref={ref} role="dialog" aria-modal="true" aria-labelledby="dlg-t" tabIndex={-1} onKeyDown={onKey} className={`glass-dialog rise w-full overflow-y-auto p-5 ${wide ? 'max-w-3xl' : 'max-w-md'} ${sheet ? 'max-h-[92dvh] rounded-t-[24px] rounded-b-none pb-8' : 'max-h-[calc(100dvh-32px)] rounded-[var(--radius-frame)]'}`}>
        <div className="flex items-start gap-3"><h2 id="dlg-t" className="min-w-0 flex-1 text-xl font-bold text-ink">{title}</h2>{aside}<button type="button" aria-label="Đóng" onClick={onClose} className="-mr-1 -mt-1 grid size-11 shrink-0 place-items-center rounded-full hover:bg-neutral-bg"><Icon n="x" /></button></div>
        <div className="mt-3 text-base text-ink-2">{children}</div>
        <div className="mt-5 flex flex-wrap justify-end gap-2">{actions}</div>
      </div>
    </div>
  )
}

export function Skeleton({ className = '' }: { className?: string }) {
  return <div className={`skeleton ${className}`} aria-hidden="true" />
}
export function EmptyState({ icon = 'calendar', title, text, action }: { icon?: string; title: string; text: string; action?: ReactNode }) {
  return (
    <div className="surface flex flex-1 flex-col items-center justify-center gap-2 px-6 py-12 text-center">
      <span className="grid size-14 place-items-center rounded-full bg-info-bg text-info-fg"><Icon n={icon} size={26} /></span>
      <h3 className="text-base font-bold">{title}</h3>
      <p className="max-w-sm text-ink-2">{text}</p>
      {action && <div className="mt-2">{action}</div>}
    </div>
  )
}
export function Banner({ tone, title, children, action }: { tone: Tone; title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div role="status" className={`flex flex-wrap items-center gap-3 rounded-xl border px-4 py-3 ${TONE[tone]}`} style={tone === 'proposed' ? { borderStyle: 'solid' } : undefined}>
      <Icon n={TONE_ICON[tone]} size={20} />
      <div className="min-w-0 flex-1">
        <div className="font-bold">{title}</div>
        {children && <div className="text-sm text-ink">{children}</div>}
      </div>
      {action}
    </div>
  )
}
