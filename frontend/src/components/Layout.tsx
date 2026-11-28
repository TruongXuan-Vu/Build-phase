import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router'
import { ConversationsContext, type Conversations } from '../assistant/conversations.ts'
import { pagesFor } from '../auth/access.ts'
import { roleName, rolesOf } from '../auth/roles.ts'
import { useAuth } from '../auth/useAuth.ts'
import { initials } from '../cards/format.ts'
import { FIELD } from '../cards/styles.ts'
import { ApiError } from '../lib/api.ts'
import { USE_MOCK } from '../lib/config.ts'
import { Brand } from './Brand.tsx'
import { SidebarCloseContext, SidebarSlotContext } from './SidebarSlot.ts'

function MenuIcon({ open }: { open: boolean }) {
  return (
    <svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" aria-hidden="true">
      {open ? <path d="M4 4l10 10M14 4L4 14" /> : <path d="M3 5h12M3 9h12M3 13h12" />}
    </svg>
  )
}

function MockNote() {
  if (!USE_MOCK) return null
  return (
    <div role="note" className="flex items-center justify-center gap-2 bg-muted px-4 py-1.5 text-xs">
      <span aria-hidden="true" className="h-2 w-2 rounded-full bg-waiting" />
      Chế độ mock: dữ liệu mẫu trong trình duyệt, không gọi backend.
    </div>
  )
}

/** Hội thoại với Trợ lý sống cùng khung này, không theo từng trang; đặt `key` theo người dùng và vai trò để dựng lại khi đổi. */
function ConversationsScope({ children }: { children: ReactNode }) {
  const state = useState<Conversations>({})
  return <ConversationsContext.Provider value={state}>{children}</ConversationsContext.Provider>
}

const NAV = (active: boolean) =>
  `flex min-h-11 items-center rounded-md px-2.5 font-medium no-underline transition-colors hover:bg-accent md:min-h-9 ${
    active ? 'bg-secondary text-foreground' : 'text-muted-foreground hover:text-foreground'
  }`

/** Khung chung: chưa đăng nhập thì một cột giữa; đã đăng nhập thì thanh bên (luồng, menu, người dùng, đổi vai trò). */
export default function Layout() {
  const { user, logout, switchRole } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [slot, setSlot] = useState<HTMLElement | null>(null)
  // Ngăn kéo (điện thoại) nhớ nó được mở ở địa chỉ nào: đổi trang hoặc đổi luồng thì địa chỉ khác nên tự đóng, không cần effect.
  const here = location.pathname + location.search
  const [openAt, setOpenAt] = useState<string | null>(null)
  const open = openAt === here
  const closeSidebar = useCallback(() => setOpenAt(null), [])
  const [roleError, setRoleError] = useState<string | null>(null)

  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') closeSidebar()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [open, closeSidebar])

  if (!user) {
    // Màn đăng nhập tự vẽ logo trong khung giữa; các màn khác (404) giữ logo ở góc.
    return (
      <div className="flex min-h-screen flex-col bg-background">
        <MockNote />
        {location.pathname !== '/login' && (
          <header className="px-6 py-4">
            <a href="/" className="no-underline">
              <Brand />
            </a>
          </header>
        )}
        <main className={location.pathname === '/login' ? 'flex flex-1 items-center justify-center py-8' : ''}>
          <Outlet />
        </main>
      </div>
    )
  }

  const roles = rolesOf(user)
  const pages = pagesFor(user.role).filter((p) => p.key !== 'assistant') // Trợ lý: bấm logo hoặc một luồng
  async function changeRole(role: string) {
    setRoleError(null)
    try {
      await switchRole(role)
      navigate('/', { replace: true })
    } catch (err) {
      setRoleError(err instanceof ApiError ? err.message : 'Không đổi được vai trò')
    }
  }

  return (
    <div className="flex min-h-screen flex-col bg-background md:flex-row">
      <div className="sticky top-0 z-40 flex min-h-14 items-center gap-2 border-b border-border bg-background px-4 py-1.5 md:hidden">
        <button
          type="button"
          aria-expanded={open}
          aria-controls="app-sidebar"
          onClick={() => setOpenAt(open ? null : here)}
          className="inline-flex min-h-11 items-center gap-2 rounded-md border border-border bg-card px-3 font-medium"
        >
          <MenuIcon open={open} />
          Menu
        </button>
        <Brand className="ml-auto" />
      </div>
      <aside
        id="app-sidebar"
        aria-label="Thanh bên"
        className={`${open ? 'flex' : 'hidden'} flex-col gap-4 bg-sidebar px-3 py-4 max-md:fixed max-md:inset-x-0 max-md:top-14 max-md:bottom-0 max-md:z-30 max-md:overflow-y-auto md:sticky md:top-0 md:flex md:h-screen md:w-68 md:flex-none md:border-r md:border-border`}
      >
        <NavLink to="/" className="-mx-3 -mt-4 hidden h-14 flex-none items-center border-b border-border px-5 no-underline md:flex">
          <Brand />
        </NavLink>
        <div ref={setSlot} className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto" />
        {pages.length > 0 && (
          <nav aria-label="Trang theo vai trò" className="flex flex-col gap-1">
            {pages.map((p) => (
              <NavLink key={p.key} to={p.path} end={p.path === '/'} className={({ isActive }) => NAV(isActive)}>
                {p.title}
              </NavLink>
            ))}
          </nav>
        )}
        <div className="-mx-3 -mb-4 flex flex-col gap-2 border-t border-border bg-background/60 px-3 py-3">
          <div className="flex items-center gap-2.5 px-1">
            <span
              aria-hidden="true"
              className="inline-flex h-7 w-7 flex-none items-center justify-center rounded-md bg-foreground text-xs font-semibold text-primary-foreground"
            >
              {initials(user.name)}
            </span>
            <span className="min-w-0 flex-1" data-testid="current-user">
              <strong className="block truncate text-xs font-semibold">{user.name}</strong>
              <span className="block text-[11px] leading-4 text-muted-foreground">
                {roleName(user, user.role)}
                {user.department ? ` · Tổ ${user.department}` : ''}
              </span>
            </span>
            <button
              type="button"
              onClick={() => {
                logout()
                navigate('/login', { replace: true })
              }}
              className="inline-flex min-h-11 items-center rounded-md px-3 text-xs text-muted-foreground transition-colors hover:bg-accent md:min-h-8 md:px-2"
            >
              Đăng xuất
            </button>
          </div>
          {roles.length > 1 && (
            <label className="px-1 text-xs text-muted-foreground">
              Vai trò trong phiên
              <select
                value={user.role}
                onChange={(e) => void changeRole(e.target.value)}
                className={`${FIELD} mt-1 text-sm text-foreground`}
              >
                {roles.map((r) => (
                  <option key={r.role} value={r.role}>
                    {r.label}
                  </option>
                ))}
              </select>
            </label>
          )}
          {roleError && (
            <p role="alert" className="m-0 px-1 text-xs text-destructive-text">
              {roleError}
            </p>
          )}
        </div>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <MockNote />
        <SidebarCloseContext.Provider value={closeSidebar}>
          <SidebarSlotContext.Provider value={slot}>
            <ConversationsScope key={`${user.id}:${user.role}`}>
              <Outlet />
            </ConversationsScope>
          </SidebarSlotContext.Provider>
        </SidebarCloseContext.Provider>
      </div>
    </div>
  )
}
