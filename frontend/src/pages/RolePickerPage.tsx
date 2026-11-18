import { useState } from 'react'
import { Navigate, useLocation, useNavigate } from 'react-router'
import { BTN } from '../cards/styles.ts'
import { rolesOf } from '../auth/roles.ts'
import { useAuth } from '../auth/useAuth.ts'
import { ApiError } from '../lib/api.ts'

/** S0 bước 2 (T-046): tài khoản có nhiều vai trò chọn vai trò cho phiên; đổi lại được ở góc dưới thanh bên. */
export default function RolePickerPage() {
  const { user, switchRole, logout } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const from = (location.state as { from?: string } | null)?.from ?? '/'
  if (!user) return <Navigate to="/login" replace />
  const roles = rolesOf(user)

  async function pick(role: string) {
    setBusy(role)
    setError(null)
    try {
      if (role !== user!.role) await switchRole(role)
      navigate(from, { replace: true })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Không đổi được vai trò')
      setBusy(null)
    }
  }

  return (
    <section aria-labelledby="rl-h" className="mx-auto mt-16 w-full max-w-sm px-4">
      <h1 id="rl-h" className="m-0 text-2xl font-semibold">
        Chào {user.name}
      </h1>
      <p className="mt-1 text-muted-foreground">
        Tài khoản của bạn có {roles.length} vai trò. Chọn vai trò cho phiên này; có thể đổi ở góc dưới thanh bên.
      </p>
      {error && (
        <p role="alert" className="mt-3 text-destructive-text">
          {error}
        </p>
      )}
      <ul className="m-0 mt-4 flex list-none flex-col gap-2 p-0">
        {roles.map((r) => (
          <li key={r.role}>
            <button
              type="button"
              disabled={busy !== null}
              onClick={() => void pick(r.role)}
              className="flex min-h-14 w-full items-center justify-between gap-3 rounded-md border border-border bg-card px-4 py-3 text-left shadow-xs transition-colors hover:bg-accent disabled:opacity-50"
            >
              <span>
                <strong className="block font-medium">{r.label}</strong>
                <span className="text-xs text-muted-foreground">
                  {r.role === user.role ? 'Vai trò chính' : 'Vai trò phụ'}
                  {busy === r.role ? ' · đang chuyển…' : ''}
                </span>
              </span>
              <span aria-hidden="true">›</span>
            </button>
          </li>
        ))}
      </ul>
      <button
        type="button"
        className={`${BTN.secondary} mt-4 w-full`}
        onClick={() => {
          logout()
          navigate('/login', { replace: true })
        }}
      >
        Đăng nhập tài khoản khác
      </button>
    </section>
  )
}
