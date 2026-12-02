import { Icon } from '../ui/Icon'
import { ChatPanel } from '../ui/Chat'
import { DevPanel } from '../ui/Dev'
import { useStore, type View } from '../state/store'
import { personOf } from '../data/scenario'
import type { Role } from '../data/types'
import { MOverview, MTimetable } from './Overview'
import { MLeave } from './Leave'
import { EmptyState } from '../ui/kit'
import { bell } from '../state/derive'
import { AccountMenu } from '../ui/Account'
import { InboxView } from '../web/Inbox'
import { ApprovePage } from '../web/Today'

const TABS: Record<Role, { v: View; l: string; i: string }[]> = {
  teacher: [{ v: 'overview', l: 'Tổng quan', i: 'home' }, { v: 'timetable', l: 'Lịch', i: 'calendar' }, { v: 'leave', l: 'Đơn', i: 'file' }, { v: 'approve', l: 'Trả lời', i: 'check' }],
  head: [{ v: 'overview', l: 'Hôm nay', i: 'home' }, { v: 'timetable', l: 'Lịch', i: 'calendar' }, { v: 'leave', l: 'Đơn', i: 'file' }],
  vice: [{ v: 'overview', l: 'Hôm nay', i: 'home' }, { v: 'timetable', l: 'Lịch', i: 'calendar' }, { v: 'leave', l: 'Cần duyệt', i: 'file' }],
  principal: [{ v: 'overview', l: 'Hôm nay', i: 'home' }, { v: 'timetable', l: 'Lịch', i: 'calendar' }, { v: 'leave', l: 'Cần duyệt', i: 'file' }],
  admin: [{ v: 'import', l: 'Nhập', i: 'upload' }],
}

/** Điện thoại 390px: một cột, bề mặt đặc; kính chỉ ở thanh dưới và sheet trợ lý (tối đa 2 lớp mờ). */
export function MobileShell() {
  const { s, d } = useStore()
  const who = personOf(s.role)
  const tabs = TABS[s.role]
  const view = tabs.some((t) => t.v === s.view) ? s.view : tabs[0].v
  const { n, target } = bell(s)
  return (
    <div className="flex min-h-full flex-col">
      <header className="on-bg flex items-center gap-2 px-4 pb-2 pt-3">
        <span className="grid size-9 place-items-center rounded-xl bg-btn-primary text-white"><Icon n="users" size={18} /></span>
        <div className="min-w-0 flex-1 leading-tight"><p className="truncate text-[15px] font-extrabold">Trợ lý dạy thay</p><p className="on-bg-2 truncate text-xs font-medium">{who.name} · {who.title}</p></div>
        {/* Điện thoại không có tab Lịch sử: nút chuông mở Lịch sử (hoặc trang cần xử lý nếu có việc chờ) */}
        <button type="button" onClick={() => d({ t: 'patch', v: { view: target } })} aria-label={n ? `Thông báo: ${n} mới. Mở` : 'Lịch sử và thông báo'} className="relative grid size-11 place-items-center rounded-full bg-btn-primary text-white">
          <Icon n="bell" size={18} />{n > 0 && <span className="absolute -right-0.5 -top-0.5 grid size-5 place-items-center rounded-full bg-white text-[11px] font-semibold text-ink ring-1 ring-ink">{n}</span>}
        </button>
        <AccountMenu mobile />
        <DevPanel />
      </header>
      <main className="flex-1 space-y-3 px-4 pb-36" aria-label="Nội dung">
        {view === 'overview' && <MOverview />}
        {view === 'timetable' && <MTimetable />}
        {view === 'leave' && <MLeave />}
        {view === 'approve' && <ApprovePage mobile />}
        {view === 'inbox' && <InboxView />}
        {view === 'import' && <EmptyState icon="upload" title="Nhập dữ liệu làm trên máy tính" text="Việc nhập file thời khóa biểu cần màn hình lớn. Bạn mở trang này trên máy tính nhé." />}
      </main>
      <nav aria-label="Điều hướng" className="glass-dark fixed inset-x-0 bottom-0 z-30 flex justify-around rounded-t-[24px] border border-white/25 px-2 pb-[max(10px,env(safe-area-inset-bottom))] pt-2">
        {tabs.map((t) => (
          <button key={t.v} type="button" aria-current={view === t.v ? 'page' : undefined} onClick={() => d({ t: 'patch', v: { view: t.v } })} className={`flex min-h-14 min-w-[60px] flex-1 flex-col items-center justify-center gap-0.5 whitespace-nowrap rounded-2xl px-1 text-[12px] font-bold ${view === t.v ? 'border border-white/35 bg-white/20 text-white' : 'border border-transparent text-white/85'}`}>
            <Icon n={t.i} size={22} />{t.l}
          </button>
        ))}
        <button type="button" onClick={() => d({ t: 'patch', v: { chatOpen: true } })} aria-label="Mở trò chuyện với trợ lý" className="flex min-h-14 min-w-[60px] flex-1 flex-col items-center justify-center gap-0.5 rounded-2xl border border-transparent px-2 text-[13px] font-bold text-white/85"><Icon n="spark" size={22} />Trợ lý</button>
      </nav>
      {s.chatOpen && (
        <div className="fixed inset-0 z-40 flex flex-col justify-end" style={{ background: 'rgba(15,23,42,0.45)' }} onMouseDown={(e) => e.target === e.currentTarget && d({ t: 'patch', v: { chatOpen: false } })}>
          <div className="relative h-[78%]" role="dialog" aria-label="Trợ lý">
            <div className="absolute inset-x-0 -top-0 z-10 flex justify-center pt-2"><span className="h-1.5 w-12 rounded-full bg-ink/40" aria-hidden="true" /></div>
            <ChatPanel className="h-full rounded-b-none rounded-t-[24px] !pt-3 bg-[rgba(246,248,250,0.9)] [backdrop-filter:blur(24px)] [-webkit-backdrop-filter:blur(24px)]" />
            <button type="button" aria-label="Đóng trò chuyện" onClick={() => d({ t: 'patch', v: { chatOpen: false } })} className="absolute right-3 top-3 z-20 grid size-11 place-items-center rounded-full bg-white"><Icon n="x" /></button>
          </div>
        </div>
      )}
    </div>
  )
}
