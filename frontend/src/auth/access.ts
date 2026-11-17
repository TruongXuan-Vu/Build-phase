import type { Role } from '../types/api.ts'

/**
 * BẢNG TRANG THEO VAI TRÒ — khai báo MỘT chỗ duy nhất (route, menu và guard đều đọc từ đây).
 * Tên vai trò là chuỗi khớp `role` của backend (vai trò chưa chốt, chờ phỏng vấn), nên không dùng enum:
 * đổi hoặc thêm vai trò chỉ cần sửa danh sách bên dưới.
 * `roles: null` = mọi người dùng đã đăng nhập đều vào được.
 */
export interface PageAccess {
  key: string
  path: string
  title: string
  roles: readonly Role[] | null
}

export const PAGES: readonly PageAccess[] = [
  { key: 'home', path: '/', title: 'Trang chủ', roles: null },
  { key: 'my-cases', path: '/my-cases', title: 'Đơn của tôi', roles: ['teacher'] },
  { key: 'approvals', path: '/approvals', title: 'Duyệt đơn', roles: ['dept_head', 'principal'] },
  { key: 'registrar', path: '/registrar', title: 'Giáo vụ', roles: ['registrar'] },
  { key: 'admin', path: '/admin', title: 'Quản trị', roles: ['admin'] },
]

export function canAccess(role: Role | null | undefined, roles: readonly Role[] | null): boolean {
  if (role === null || role === undefined) return false
  return roles === null || roles.includes(role)
}

export function pagesFor(role: Role | null | undefined, pages: readonly PageAccess[] = PAGES): PageAccess[] {
  return pages.filter((p) => canAccess(role, p.roles))
}
