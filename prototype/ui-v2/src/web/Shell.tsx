import { useRef, useState, type CSSProperties } from 'react'
import { ChatPanel } from '../chat/ChatPanel'
import { DAY_NAMES, fmtDate, weekdayOf } from '../data/dates'
import { go, navFor, rolesWith, useRoute, type NavItem, type View } from '../state/nav'
import { useNow, useSchool } from '../state/school'
import { roleLabel, useMe } from '../state/session'
import { AccountMenu, Forbidden } from '../ui/Account'
import { Icon } from '../ui/Icon'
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
  return (
    <nav aria-label="Các trang" className="surface no-scrollbar flex gap-1 overflow-x-auto p-1.5">
      {items.map((x) => {
        const on = view === x.v
        return (
          <button key={x.v} type="button" aria-current={on ? 'page' : undefined} onClick={() => go(x.v)}
            className={`flex min-h-11 flex-1 items-center justify-center gap-2 whitespace-nowrap rounded-xl border px-4 text-[15px] ${on ? 'border-line bg-neutral-bg font-semibold text-ink shadow-[inset_0_-2px_0_#1a1f1c]' : 'border-transparent font-medium text-ink-2 hover:bg-neutral-bg/60'}`}>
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
      className="group sticky top-[74px] hidden h-[calc(100dvh-90px)] w-4 shrink-0 cursor-col-resize touch-none select-none items-center justify-center rounded-full min-[1100px]:flex">
      <span className={`h-14 w-1.5 rounded-full transition-colors ${active ? 'bg-ink' : 'bg-ink-3/40 group-hover:bg-ink-3 group-focus-visible:bg-ink'}`} aria-hidden="true" />
    </div>
  )
}

export function WebShell() {
  const me = useMe()
  const route = useRoute()
  const school = useSchool().data
  const now = useNow()
  const { n, target } = useBell()
  const nav = navFor(me.role)
  const page = nav.find((x) => x.v === (route.view ?? nav[0].v))
  const [chatW, setChatW] = useChatWidth()
  const roleName = (code: string) => school?.roles.find((r) => r.code === code)?.label.toLowerCase() ?? 'vai trò khác'
  return (
    <div className="app-frame">
      <header className="nav-bar sticky top-0 z-30 flex min-h-14 items-center justify-between gap-3 px-3 py-2">
        <div className="flex items-center gap-2 pr-1">
          <span className="relative inline-block h-6 w-8 shrink-0" aria-hidden="true"><span className="absolute left-0 top-0 size-5 rounded-full bg-brand" /><span className="absolute left-2.5 top-1 size-5 rounded-full bg-[#5b8cff] opacity-90" /></span>
          <p className="leading-tight"><span className="block whitespace-nowrap text-[15px] font-semibold">Trợ lý dạy thay</span>{school && <span className="hidden whitespace-nowrap text-[11.5px] font-medium text-white/75 min-[1280px]:block">{school.name}</span>}</p>
        </div>
        <div className="flex items-center gap-2">
          <button type="button" onClick={() => go(target)} aria-label={n ? `Thông báo: ${n} việc chờ bạn. Mở` : 'Không có việc mới. Mở Lịch sử'} className="relative grid size-10 place-items-center rounded-full border border-white/25 bg-white/10 text-white hover:bg-white/20">
            <Icon n="bell" size={18} />{n > 0 && <span className="absolute -right-1 -top-1 grid min-w-5 place-items-center rounded-full bg-white px-1 text-[11px] font-semibold leading-5 text-ink">{n}</span>}
          </button>
          <AccountMenu />
        </div>
      </header>
      <div className="flex min-w-0 flex-1 flex-col gap-4 p-4 min-[1100px]:flex-row min-[1100px]:items-start min-[1100px]:gap-0" style={{ '--chat-w': `${chatW}px` } as CSSProperties}>
        <ChatPanel className="h-[460px] w-full shrink-0 min-[1100px]:sticky min-[1100px]:top-[74px] min-[1100px]:h-[calc(100dvh-90px)] min-[1100px]:w-[var(--chat-w)]" />
        <Resizer w={chatW} set={setChatW} />
        <main className="flex min-w-0 flex-1 flex-col gap-4 min-[1100px]:min-h-[calc(100dvh-90px)]" aria-label={roleLabel(me)}>
          <div>
            <h1 className="on-bg text-[44px] font-semibold leading-[1.1] tracking-[-0.02em]">{page?.l ?? 'Không có quyền'}</h1>
            <p className="on-bg-2 mt-1 text-[15px]">{DAY_NAMES[weekdayOf(now.iso)]}, {fmtDate(now.iso)} · {roleLabel(me)}</p>
          </div>
          <PageBar items={nav} view={page?.v ?? nav[0].v} go={go} />
          <div className="flex flex-1 flex-col *:flex-1">
            {page ? <PageView view={page.v} id={route.id} /> : <Forbidden forWho={rolesWith(route.view!).map(roleName).join(', ') || 'vai trò khác'} home={() => go(nav[0].v)} />}
          </div>
        </main>
      </div>
    </div>
  )
}
