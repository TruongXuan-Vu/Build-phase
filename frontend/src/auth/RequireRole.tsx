import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router'
import ForbiddenPage from '../pages/ForbiddenPage.tsx'
import type { Role } from '../types/api.ts'
import { canAccess } from './access.ts'
import { useAuth } from './useAuth.ts'

/**
 * Chặn trang: chưa đăng nhập thì về /login (nhớ trang định vào); sai vai trò thì hiện trang 403.
 * `roles` lấy từ bảng PAGES trong access.ts; null = mọi người dùng đã đăng nhập.
 */
export default function RequireRole({
  roles = null,
  children,
}: {
  roles?: readonly Role[] | null
  children: ReactNode
}) {
  const { user, signedOut } = useAuth()
  const location = useLocation()
  // Vừa tự đăng xuất thì không nhớ trang này cho người đăng nhập tiếp theo (máy dùng chung ở phòng giáo viên).
  if (!user) return <Navigate to="/login" replace state={signedOut ? null : { from: location.pathname + location.search }} />
  if (!canAccess(user.role, roles)) return <ForbiddenPage roles={roles} />
  return children
}
