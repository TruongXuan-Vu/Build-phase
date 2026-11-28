import { useState, type FormEvent } from 'react'
import { Navigate, useLocation } from 'react-router'
import { rolesOf } from '../auth/roles.ts'
import { useAuth } from '../auth/useAuth.ts'
import { BTN, CHIP, FIELD as FIELD_BASE } from '../cards/styles.ts'
import { Brand } from '../components/Brand.tsx'
import { ApiError } from '../lib/api.ts'

function messageFor(err: unknown): string {
  if (err instanceof ApiError) return err.message
  return 'Đăng nhập không thành công, vui lòng thử lại'
}

const FIELD = `${FIELD_BASE} mt-1 font-normal`

// Chế độ mock: vài tài khoản mẫu điền sẵn vào form (điều kiện viết thẳng với import.meta.env để bản build thường loại cả chunk mock).
const MOCK_ACCOUNTS_ON = import.meta.env.VITE_USE_MOCK === 'true' || import.meta.env.MODE === 'mock'
const MOCK_ACCOUNTS = [
  { label: 'Hiệu trưởng', email: 'principal@demo.vn' },
  { label: 'Giáo viên', email: 'teacher@demo.vn' },
  { label: 'Tổ trưởng', email: 'dept_head@demo.vn' },
  { label: 'BGH', email: 'bgh@demo.vn' },
]

/** Màn S0 — Đăng nhập. Tài khoản nhiều vai trò thì sang màn chọn vai trò (T-046). */
export default function LoginPage() {
  const { user, expired, restoring, login } = useAuth()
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
  // Mở thẳng /login khi cookie làm mới còn hạn: chờ khôi phục xong rồi mới quyết định hiện biểu mẫu hay vào thẳng.
  if (restoring)
    return (
      <p role="status" className="m-0 px-6 py-6 text-center text-muted-foreground">
        Đang khôi phục phiên đăng nhập…
      </p>
    )

  async function fillMock(mail: string) {
    if (!MOCK_ACCOUNTS_ON) return
    const { MOCK_PASSWORD } = await import('../lib/mock.ts')
    setEmail(mail)
    setPassword(MOCK_PASSWORD)
    setError(null)
  }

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
    <section aria-labelledby="lg-h" className="mx-auto w-full max-w-[25rem] px-4">
      <a href="/" className="mb-4 inline-flex no-underline">
        <Brand />
      </a>
      <div className="rounded-lg border border-border bg-card p-6 shadow-xs">
        <h1 id="lg-h" className="m-0 text-xl font-semibold">
          Đăng nhập
        </h1>
        <p className="m-0 mt-0.5 text-muted-foreground">Dùng tài khoản trường cấp cho bạn.</p>
        {expired && (
          <p role="status" className="mt-3 rounded-md border border-waiting bg-waiting/10 p-2 text-sm">
            Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại.
          </p>
        )}
        <form onSubmit={onSubmit} className="mt-4 space-y-4" noValidate>
          <label className="block text-xs font-medium">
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
          <label className="block text-xs font-medium">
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
        {MOCK_ACCOUNTS_ON && (
          <div className="mt-5 border-t border-border pt-4">
            <p className="m-0 text-xs text-muted-foreground">Tài khoản mẫu (chỉ có ở chế độ mock)</p>
            <div className="mt-2 flex flex-wrap gap-2">
              {MOCK_ACCOUNTS.map((a) => (
                <button key={a.email} type="button" className={`${CHIP} border-border bg-card hover:bg-accent`} onClick={() => void fillMock(a.email)}>
                  {a.label}
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
      <p className="mt-4 text-center text-xs text-muted-foreground">Trợ lý chỉ đề xuất; người có thẩm quyền bấm xác nhận.</p>
    </section>
  )
}
