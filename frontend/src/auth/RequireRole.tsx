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
  const { user, signedOut, restoring } = useAuth()
  const location = useLocation()
  // Trang vừa tải lại: đang hỏi server còn phiên không. Chờ, không đẩy về /login rồi lại quay ra.
  if (!user && restoring)
    return (
      <p role="status" className="m-0 px-6 py-6 text-muted-foreground">
        Đang khôi phục phiên đăng nhập…
      </p>
    )
  // Vừa tự đăng xuất thì không nhớ trang này cho người đăng nhập tiếp theo (máy dùng chung ở phòng giáo viên).
  if (!user) return <Navigate to="/login" replace state={signedOut ? null : { from: location.pathname + location.search }} />
  if (!canAccess(user.role, roles)) return <ForbiddenPage roles={roles} />
  return children
}
