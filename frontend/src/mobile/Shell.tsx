import { useEffect, useState } from 'react'
import { ChatPanel } from '../chat/ChatPanel'
import { useChat } from '../chat/ChatProvider'
import { go, phoneNav, useRoute } from '../state/nav'
import { roleLabel, useMe } from '../state/session'
import { AccountMenu } from '../ui/Account'
import { Icon } from '../ui/Icon'
import { Logo } from '../ui/kit'
import { useBell } from '../web/bell'
import { PageView } from '../web/pages'

export function MobileShell() {
  const me = useMe()
  const route = useRoute()
  const { n, target } = useBell()
  const [chatOpen, setChatOpen] = useState(false)
  const [more, setMore] = useState(false)
  const draftId = useChat().draft?.card.id
  useEffect(() => setChatOpen(false), [draftId])
  const { bar, rest } = phoneNav(me.role)
  const page = [...bar, ...rest].find((x) => x.v === route.view) ?? bar[0]
  const open = (v: typeof page.v) => { setMore(false); go(v) }
  const tab = (on: boolean) => `flex min-h-14 min-w-[60px] flex-1 flex-col items-center justify-center gap-0.5 whitespace-nowrap rounded-2xl px-1 text-xs font-bold ${on ? 'border border-white/35 bg-white/20 text-white' : 'border border-transparent text-white/85'}`
  return (
    <div className="flex min-h-full flex-col">
      <header className="on-bg flex items-center gap-2 px-4 pb-2 pt-3">
        <Logo />
        <div className="min-w-0 flex-1 leading-tight"><p className="truncate text-base font-extrabold">Trợ lý dạy thay</p><p className="on-bg-2 truncate text-xs font-medium">{me.name} · {roleLabel(me)}</p></div>
        <button type="button" onClick={() => go(target)} aria-label={n ? `Thông báo: ${n} việc chờ bạn. Mở` : 'Lịch sử và thông báo'} className="relative grid size-11 place-items-center rounded-full bg-btn-primary text-white">
          <Icon n="bell" size={18} />{n > 0 && <span className="absolute -right-0.5 -top-0.5 grid min-w-5 place-items-center rounded-full bg-white px-1 text-xs font-semibold leading-5 text-ink ring-1 ring-ink">{n}</span>}
        </button>
        <AccountMenu mobile />
      </header>
      <main className="flex-1 space-y-3 px-4 pb-36" aria-label={page.l}>
        <h1 className="on-bg text-3xl font-semibold">{page.l}</h1>
        <PageView view={page.v} id={route.view === page.v ? route.id : null} mobile />
      </main>
      <nav aria-label="Điều hướng" className="glass-dark fixed inset-x-0 bottom-0 z-30 rounded-t-[24px] border border-white/25 px-2 pb-[max(10px,env(safe-area-inset-bottom))] pt-2">
        {more && (
          <ul className="mb-2 grid grid-cols-2 gap-1.5 border-b border-white/20 pb-2">
            {rest.map((t) => <li key={t.v}><button type="button" aria-current={page.v === t.v ? 'page' : undefined} onClick={() => open(t.v)} className={`flex min-h-12 w-full items-center gap-2 rounded-xl px-3 text-sm font-semibold ${page.v === t.v ? 'bg-white/20' : 'bg-white/5'}`}><Icon n={t.i} />{t.l}</button></li>)}
          </ul>
        )}
        <div className="flex justify-around">
          {bar.map((t) => <button key={t.v} type="button" aria-current={page.v === t.v ? 'page' : undefined} onClick={() => open(t.v)} className={tab(page.v === t.v)}><Icon n={t.i} size={22} />{t.short}</button>)}
          {rest.length > 0 && <button type="button" aria-expanded={more} onClick={() => setMore((x) => !x)} className={tab(rest.includes(page))}><Icon n="grid" size={22} />Thêm</button>}
          <button type="button" onClick={() => setChatOpen(true)} aria-label="Mở trò chuyện với trợ lý" className={tab(false)}><Icon n="spark" size={22} />Trợ lý</button>
        </div>
      </nav>
      {chatOpen && (
        <div className="fixed inset-0 z-40 flex flex-col justify-end" style={{ background: 'rgba(15,23,42,0.45)' }} onMouseDown={(e) => e.target === e.currentTarget && setChatOpen(false)}>
          <div className="relative h-[84%]" onClick={(e) => (e.target as Element).closest('[data-chat-link]') && setChatOpen(false)} role="dialog" aria-modal="true" aria-label="Trợ lý">
            <div className="absolute inset-x-0 top-0 z-10 flex justify-center pt-2"><span className="h-1.5 w-12 rounded-full bg-ink/40" aria-hidden="true" /></div>
            <ChatPanel onClose={() => setChatOpen(false)} className="h-full rounded-b-none rounded-t-[24px] bg-[rgba(246,248,250,0.94)] !pt-3 [-webkit-backdrop-filter:blur(24px)] [backdrop-filter:blur(24px)]" />
          </div>
        </div>
      )}
    </div>
  )
}
