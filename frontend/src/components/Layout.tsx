import { Link, Outlet, useNavigate } from 'react-router'
import { pagesFor } from '../auth/access.ts'
import { useAuth } from '../auth/useAuth.ts'
import { APP_NAME, USE_MOCK } from '../lib/config.ts'

export default function Layout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()

  function onLogout() {
    logout()
    navigate('/login', { replace: true })
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      {USE_MOCK && (
        <div role="note" className="bg-amber-100 px-4 py-1 text-center text-sm text-amber-900">
          Chế độ mock: dữ liệu mẫu trong trình duyệt, không gọi backend.
        </div>
      )}
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center gap-4 px-4 py-3">
          <Link to="/" className="text-lg font-semibold">
            {APP_NAME}
          </Link>
          {user && (
            <>
              <nav aria-label="Trang theo vai trò" className="flex flex-wrap gap-3 text-sm">
                {pagesFor(user.role)
                  .filter((p) => p.path !== '/')
                  .map((p) => (
                    <Link key={p.key} to={p.path} className="text-blue-700 hover:underline">
                      {p.title}
                    </Link>
                  ))}
              </nav>
              <div className="ml-auto flex items-center gap-3 text-sm">
                <span data-testid="current-user">
                  {user.name} ({user.role}
                  {user.department ? ` · tổ ${user.department}` : ''})
                </span>
                <button type="button" onClick={onLogout} className="rounded border border-slate-300 px-2 py-1">
                  Đăng xuất
                </button>
              </div>
            </>
          )}
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-4 py-8">
        <Outlet />
      </main>
    </div>
  )
}
