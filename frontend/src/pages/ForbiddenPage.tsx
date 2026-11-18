import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import { BTN } from '../cards/styles.ts'
import { canAccess, pageByPath } from '../auth/access.ts'
import { roleLabel, roleName, rolesOf } from '../auth/roles.ts'
import { useAuth } from '../auth/useAuth.ts'
import { ApiError } from '../lib/api.ts'
import type { Role } from '../types/api.ts'

/** 403 (T-046): nói rõ vai trò nào không mở được trang nào; người có vai trò khác mở được thì cho đổi ngay. */
export default function ForbiddenPage({ roles = null }: { roles?: readonly Role[] | null }) {
  const { user, switchRole, logout } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const [error, setError] = useState<string | null>(null)
  const page = pageByPath(location.pathname)
  const other = user ? rolesOf(user).find((r) => r.role !== user.role && canAccess(r.role, roles)) : undefined

  async function switchTo(role: string) {
    setError(null)
    try {
      await switchRole(role)
      navigate(location.pathname, { replace: true })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Không đổi được vai trò')
    }
  }

  return (
    <section role="alert" className="mx-auto mt-16 max-w-md px-4">
      <p className="m-0 text-xs font-medium text-destructive-text">Không có quyền truy cập</p>
      <h1 className="m-0 mt-1 text-2xl font-semibold">
        {user
          ? `Vai trò ${roleLabel(user)} không mở được trang ${page?.title ?? 'này'}`
          : 'Bạn không có quyền truy cập trang này'}
      </h1>
      <p className="mt-2 text-muted-foreground">
        {roles && roles.length > 0 ? (
          <>
            Trang này dành cho: {roles.map((r) => roleName(user, r)).join(', ')}.{' '}
          </>
        ) : null}
        Quyền theo vai trò đang dùng trong phiên. Việc của bạn vẫn nằm trong mục Trợ lý.
      </p>
      {user && (
        <dl className="mt-4 grid grid-cols-[8rem_1fr] gap-y-1 rounded-md border border-border bg-card p-3">
          <dt className="text-muted-foreground">Tài khoản</dt>
          <dd className="m-0">{user.name}</dd>
          <dt className="text-muted-foreground">Vai trò hiện tại</dt>
          <dd className="m-0">
            {roleLabel(user)}
            {user.department ? ` · Tổ ${user.department}` : ''}
          </dd>
        </dl>
      )}
      {error && (
        <p role="alert" className="mt-3 text-destructive-text">
          {error}
        </p>
      )}
      <div className="mt-4 flex flex-wrap gap-2">
        <Link to="/" className={`${BTN.primary} no-underline`}>
          Về Trợ lý
        </Link>
        {other && (
          <button type="button" className={BTN.secondary} onClick={() => void switchTo(other.role)}>
            Đổi sang vai trò {other.label}
          </button>
        )}
        <button
          type="button"
          className={BTN.secondary}
          onClick={() => {
            logout()
            navigate('/login', { replace: true })
          }}
        >
          Đổi tài khoản
        </button>
      </div>
    </section>
  )
}
