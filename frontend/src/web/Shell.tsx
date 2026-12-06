import { useLayoutEffect, useRef, useState, type CSSProperties } from 'react'
import { ChatPanel } from '../chat/ChatPanel'
import { go, navFor, rolesWith, useRoute, type NavItem, type View } from '../state/nav'
import { useSchool } from '../state/school'
import { useMe } from '../state/session'
import { AccountMenu, Forbidden, ThemeToggle } from '../ui/Account'
import { Icon } from '../ui/Icon'
import { Logo } from '../ui/kit'
import { useBell } from './bell'
import { PageView } from './pages'

const CHAT_W = { min: 280, max: 620, def: 340, key: 'ui-v2.chatW' }
function useChatWidth() {
  const [w, setW] = useState(() => {
    const v = Number(localStorage.getItem(CHAT_W.key))
    return v >= CHAT_W.min && v <= CHAT_W.max ? v : CHAT_W.def
  })
  const set = (v: number) => {
    const c = Math.round(Math.min(CHAT_W.max, Math.max(CHAT_W.min, v)))
    setW(c)
    localStorage.setItem(CHAT_W.key, String(c))
  }
  return [w, set] as const
}

function PageBar({ items, view, go }: { items: NavItem[]; view: View; go: (v: View) => void }) {
  const navRef = useRef<HTMLElement | null>(null)
  const pillRef = useRef<HTMLSpanElement | null>(null)
  const btnRefs = useRef<Record<string, HTMLButtonElement | null>>({})
  const prevView = useRef<View | null>(null)
  const prevKey = useRef('')
  const itemsKey = items.map((x) => x.v).join(',')

  const viewRef = useRef(view)
  viewRef.current = view

  const place = (target: View, animate: boolean) => {
    const pill = pillRef.current
    const btn = btnRefs.current[target]
    if (!pill) return
    if (!btn) {
      pill.style.opacity = '0'
      return
    }
    pill.dataset.slide = animate ? 'on' : 'off'
    pill.style.width = `${btn.offsetWidth}px`
    pill.style.transform = `translate3d(${btn.offsetLeft}px, 0, 0)`
    pill.style.opacity = '1'
  }

  useLayoutEffect(() => {
    const sameList = prevKey.current === itemsKey
    const shouldSlide = sameList && prevView.current !== null && prevView.current !== view
    place(view, shouldSlide)
    if (shouldSlide && navRef.current && navRef.current.scrollWidth > navRef.current.clientWidth) {
      btnRefs.current[view]?.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'smooth' })
    }
    prevView.current = view
    prevKey.current = itemsKey
  }, [view, itemsKey])

  useLayoutEffect(() => {
    const nav = navRef.current
    if (!nav) return
    let lastWidth = nav.clientWidth
    const ro = new ResizeObserver(() => {
      if (nav.clientWidth === lastWidth) return
      lastWidth = nav.clientWidth
      place(viewRef.current, false)
    })
    ro.observe(nav)
    return () => ro.disconnect()
  }, [itemsKey])

  return (
    <nav ref={navRef} aria-label="Các trang" className="surface no-scrollbar relative flex shrink-0 gap-1 overflow-x-auto p-1">
      <span ref={pillRef} aria-hidden="true" data-slide="off" className="page-bar-pill pointer-events-none absolute inset-y-1 left-0 z-0 rounded-xl border border-line bg-neutral-bg shadow-[inset_0_-2px_0_var(--color-ink)]" />
      {items.map((x) => {
        const on = view === x.v
        return (
          <button key={x.v} ref={(el) => { btnRefs.current[x.v] = el }} type="button" aria-current={on ? 'page' : undefined} onClick={() => go(x.v)}
            className={`page-bar-tab relative z-10 flex min-h-11 flex-1 items-center justify-center gap-2 whitespace-nowrap rounded-xl border border-transparent px-2.5 text-base ${on ? 'font-semibold text-ink' : 'font-medium text-ink-2'}`}>
            <Icon n={x.i} size={18} />{x.l}
          </button>
        )
      })}
    </nav>
  )
}

function Resizer({ w, set }: { w: number; set: (v: number) => void }) {
  const drag = useRef<{ x: number; w: number } | null>(null)
  const [active, setActive] = useState(false)
  return (
    <div role="separator" aria-orientation="vertical" aria-label="Đổi độ rộng khung trò chuyện" aria-valuenow={w} aria-valuemin={CHAT_W.min} aria-valuemax={CHAT_W.max}
      aria-valuetext={`${w} điểm ảnh`} tabIndex={0}
      title="Kéo để đổi độ rộng · bấm đúp để về mặc định"
      onPointerDown={(e) => { drag.current = { x: e.clientX, w }; setActive(true); e.currentTarget.setPointerCapture(e.pointerId) }}
      onPointerMove={(e) => { if (drag.current) set(drag.current.w + e.clientX - drag.current.x) }}
      onPointerUp={() => { drag.current = null; setActive(false) }}
      onPointerCancel={() => { drag.current = null; setActive(false) }}
      onDoubleClick={() => set(CHAT_W.def)}
      onKeyDown={(e) => {
        const step = e.shiftKey ? 64 : 16
        if (e.key === 'ArrowLeft') set(w - step)
        else if (e.key === 'ArrowRight') set(w + step)
        else if (e.key === 'Home') set(CHAT_W.min)
        else if (e.key === 'End') set(CHAT_W.max)
        else return
        e.preventDefault()
      }}
      className="group hidden h-full w-4 shrink-0 cursor-col-resize touch-none select-none items-center justify-center rounded-full min-[1100px]:flex">
      <span className={`h-14 w-1.5 rounded-full transition-colors ${active ? 'bg-ink' : 'bg-ink-3/40 group-hover:bg-ink-3 group-focus-visible:bg-ink'}`} aria-hidden="true" />
    </div>
  )
}

export function WebShell() {
  const me = useMe()
  const route = useRoute()
  const school = useSchool().data
  const { n, target } = useBell()
  const nav = navFor(me.role)
  const page = nav.find((x) => x.v === (route.view ?? nav[0].v))
  const [chatW, setChatW] = useChatWidth()
  const roleName = (code: string) => school?.roles.find((r) => r.code === code)?.label.toLowerCase() ?? 'vai trò khác'
  return (
    <div className="app-frame min-[1100px]:h-dvh min-[1100px]:overflow-hidden">
      <header className="nav-bar sticky top-0 z-30 flex min-h-14 items-center justify-between gap-3 px-3 py-2">
        <div className="flex items-center gap-2 pr-1">
          <Logo />
          <p className="leading-tight"><span className="block whitespace-nowrap text-base font-semibold">Trợ lý dạy thay</span>{school && <span className="hidden whitespace-nowrap text-xs font-medium text-white/75 min-[1280px]:block">{school.name}</span>}</p>
        </div>
        <div className="flex items-center gap-2">
          <ThemeToggle variant="bar" />
          <button type="button" onClick={() => go(target)} aria-label={n ? `Thông báo: ${n} việc chờ bạn. Mở` : 'Không có việc mới. Mở Lịch sử'} className="relative grid size-10 place-items-center rounded-full border border-white/25 bg-white/10 text-white hover:bg-white/20">
            <Icon n="bell" size={18} />{n > 0 && <span className="absolute -right-1 -top-1 grid min-w-5 place-items-center rounded-full bg-white px-1 text-xs font-semibold leading-5 text-ink">{n}</span>}
          </button>
          <AccountMenu />
        </div>
      </header>
      <div className="flex min-w-0 flex-1 flex-col gap-3 p-3 min-[1100px]:min-h-0 min-[1100px]:flex-row min-[1100px]:gap-0" style={{ '--chat-w': `${chatW}px` } as CSSProperties}>
        <ChatPanel className="h-[460px] w-full shrink-0 min-[1100px]:h-full min-[1100px]:w-[var(--chat-w)]" />
        <Resizer w={chatW} set={setChatW} />
        <main className="flex min-w-0 flex-1 flex-col gap-3" aria-label={page?.l ?? 'Không có quyền'}>
          <PageBar items={nav} view={page?.v ?? nav[0].v} go={go} />
          <div className="scroll-thin relative flex flex-1 flex-col *:flex-auto min-[1100px]:min-h-0 min-[1100px]:overflow-y-auto min-[1100px]:rounded-[var(--radius-card)]">
            {page ? <PageView view={page.v} id={route.id} /> : <Forbidden forWho={rolesWith(route.view!).map(roleName).join(', ') || 'vai trò khác'} home={() => go(nav[0].v)} />}
          </div>
        </main>
      </div>
    </div>
  )
}
