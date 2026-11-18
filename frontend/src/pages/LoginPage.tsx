import { useState, type FormEvent } from 'react'
import { Navigate, useLocation } from 'react-router'
import { rolesOf } from '../auth/roles.ts'
import { useAuth } from '../auth/useAuth.ts'
import { BTN, FIELD as FIELD_BASE } from '../cards/styles.ts'
import { ApiError } from '../lib/api.ts'

function messageFor(err: unknown): string {
  if (err instanceof ApiError) return err.message
  return 'Đăng nhập không thành công, vui lòng thử lại'
}

const FIELD = `${FIELD_BASE} mt-1`

/** Màn S0 — Đăng nhập. Tài khoản nhiều vai trò thì sang màn chọn vai trò (T-046). */
export default function LoginPage() {
  const { user, expired, login } = useAuth()
  const location = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const from = (location.state as { from?: string } | null)?.from ?? '/'
  // Đăng nhập xong Layout đổi khung (có thanh bên) nên màn này được gắn lại: chuyển trang ở đây, không ở onSubmit.
  if (user)
    return rolesOf(user).length > 1 ? (
      <Navigate to="/choose-role" replace state={{ from }} />
    ) : (
      <Navigate to={from} replace />
    )

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    if (!email.trim() || !password) {
      setError('Nhập email và mật khẩu')
      return
    }
    setBusy(true)
    setError(null)
    try {
      await login(email.trim(), password)
    } catch (err) {
      setError(messageFor(err))
      setBusy(false)
    }
  }

  return (
    <section aria-labelledby="lg-h" className="mx-auto mt-16 w-full max-w-sm px-4">
      <h1 id="lg-h" className="m-0 text-2xl font-semibold">
        Đăng nhập
      </h1>
      <p className="mt-1 text-muted-foreground">Dùng tài khoản trường cấp cho bạn.</p>
      {expired && (
        <p role="status" className="mt-3 rounded-md border border-waiting bg-waiting/10 p-2 text-sm">
          Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại.
        </p>
      )}
      <form onSubmit={onSubmit} className="mt-4 space-y-4" noValidate>
        <label className="block text-sm font-medium">
          Email
          <input
            type="email"
            autoFocus
            aria-invalid={error ? true : undefined}
            aria-describedby={error ? 'lg-err' : undefined}
            autoComplete="username"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="ten@truong.edu.vn"
            className={FIELD}
          />
        </label>
        <label className="block text-sm font-medium">
          Mật khẩu
          <input
            type="password"
            aria-invalid={error ? true : undefined}
            aria-describedby={error ? 'lg-err' : undefined}
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className={FIELD}
          />
        </label>
        {error && (
          <p id="lg-err" role="alert" className="m-0 text-sm text-destructive-text">
            {error}
          </p>
        )}
        <button type="submit" disabled={busy} className={`${BTN.primary} w-full`}>
          {busy ? 'Đang đăng nhập...' : 'Đăng nhập'}
        </button>
      </form>
      <p className="mt-6 text-center text-xs text-muted-foreground">
        Trợ lý chỉ đề xuất; mọi quyết định do người có thẩm quyền bấm xác nhận.
      </p>
    </section>
  )
}
