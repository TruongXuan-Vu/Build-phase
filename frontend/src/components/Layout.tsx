import { useCallback, useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router'
import { pagesFor } from '../auth/access.ts'
import { roleLabel, rolesOf } from '../auth/roles.ts'
import { useAuth } from '../auth/useAuth.ts'
import { initials } from '../cards/format.ts'
import { FIELD } from '../cards/styles.ts'
import { ApiError } from '../lib/api.ts'
import { APP_NAME, USE_MOCK } from '../lib/config.ts'
import { SidebarCloseContext, SidebarSlotContext } from './SidebarSlot.ts'

function Logo() {
  return (
    <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true">
      <rect x="1" y="1" width="8" height="8" rx="2" className="fill-foreground" />
      <rect x="11" y="1" width="8" height="8" rx="2" className="fill-waiting" />
      <rect x="1" y="11" width="8" height="8" rx="2" className="fill-border" />
      <rect x="11" y="11" width="8" height="8" rx="2" className="fill-foreground" />
    </svg>
  )
}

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

const NAV = (active: boolean) =>
  `flex min-h-11 items-center rounded-md px-2.5 font-medium no-underline transition-colors hover:bg-accent md:min-h-9 ${
    active ? 'bg-secondary text-foreground' : 'text-muted-foreground'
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
    return (
      <div className="min-h-screen bg-background">
        <MockNote />
        <header className="flex items-center gap-2 px-6 py-4 text-[15px] font-semibold tracking-tight">
          <Logo />
          <a href="/" className="text-foreground no-underline">
            {APP_NAME}
          </a>
        </header>
        <main>
          <Outlet />
        </main>
      </div>
    )
  }

  const roles = rolesOf(user)
  const pages = pagesFor(user.role)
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
        <span className="ml-auto flex items-center gap-2 font-semibold">
          <Logo /> {APP_NAME}
        </span>
      </div>
      <aside
        id="app-sidebar"
        aria-label="Thanh bên"
        className={`${open ? 'flex' : 'hidden'} flex-col gap-4 bg-sidebar px-3 py-4 max-md:fixed max-md:inset-x-0 max-md:top-14 max-md:bottom-0 max-md:z-30 max-md:overflow-y-auto md:sticky md:top-0 md:flex md:h-screen md:w-68 md:flex-none md:border-r md:border-border`}
      >
        <NavLink
          to="/"
          className="hidden items-center gap-2 px-2 text-[15px] font-semibold tracking-tight text-foreground no-underline md:inline-flex"
        >
          <Logo />
          {APP_NAME}
        </NavLink>
        <div ref={setSlot} className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto" />
        {pages.length > 1 && (
          <nav aria-label="Trang theo vai trò" className="flex flex-col gap-1">
            {pages.map((p) => (
              <NavLink key={p.key} to={p.path} end={p.path === '/'} className={({ isActive }) => NAV(isActive)}>
                {p.title}
              </NavLink>
            ))}
          </nav>
        )}
        <div className="flex flex-col gap-2 border-t border-border pt-3">
          <div className="flex items-center gap-2.5 px-1">
            <span
              aria-hidden="true"
              className="inline-flex h-8 w-8 flex-none items-center justify-center rounded-full bg-secondary text-xs font-semibold"
            >
              {initials(user.name)}
            </span>
            <span className="min-w-0 flex-1" data-testid="current-user">
              <strong className="block truncate font-medium">{user.name}</strong>
              <span className="text-xs text-muted-foreground">
                {roleLabel(user)}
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
            <Outlet />
          </SidebarSlotContext.Provider>
        </SidebarCloseContext.Provider>
      </div>
    </div>
  )
}
