import type { Role } from '../types/api.ts'

/**
 * BẢNG TRANG THEO VAI TRÒ — khai báo MỘT chỗ duy nhất (route, menu và guard đều đọc từ đây).
 * Màn chính là Trợ lý (mọi vai trò): việc của từng người hiện thành luồng và thẻ có nút, server quyết định nút nào bấm
 * được (docs/card-schema.md). Các trang còn lại chỉ cho vai trò cần. Tên vai trò là chuỗi khớp `role` của backend.
 * Backend vẫn là nơi quyết định quyền thật; bảng này chỉ quyết định trang nào hiện cho vai trò nào.
 * `roles: null` = mọi người dùng đã đăng nhập đều vào được.
 */
export interface PageAccess {
  key: string
  path: string
  title: string
  roles: readonly Role[] | null
  /** Không hiện trên menu (vd màn chọn vai trò). */
  hidden?: boolean
}

export const PAGES: readonly PageAccess[] = [
  { key: 'assistant', path: '/', title: 'Trợ lý', roles: null },
  // T-039/T-044: nhật ký toàn trường. Hiệu trưởng, quản trị cả trường; BGH theo cơ sở được ủy quyền.
  { key: 'audit', path: '/audit', title: 'Nhật ký thay đổi', roles: ['principal', 'bgh', 'admin'] },
  // T-040/S8: hiệu trưởng tạo, gia hạn, thu hồi ủy quyền; BGH chỉ xem ủy quyền của mình.
  { key: 'delegations', path: '/delegations', title: 'Ủy quyền duyệt', roles: ['principal', 'bgh'] },
  // T-046: người có nhiều vai trò chọn vai trò cho phiên.
  { key: 'choose-role', path: '/choose-role', title: 'Chọn vai trò', roles: null, hidden: true },
]

export function canAccess(role: Role | null | undefined, roles: readonly Role[] | null): boolean {
  if (role === null || role === undefined) return false
  return roles === null || roles.includes(role)
}

export function pagesFor(role: Role | null | undefined, pages: readonly PageAccess[] = PAGES): PageAccess[] {
  return pages.filter((p) => !p.hidden && canAccess(role, p.roles))
}

/** Trang đầu tiên (theo bảng) mà vai trò khác của người dùng vào được: gợi ý ở màn 403. */
export function pageByPath(path: string): PageAccess | undefined {
  return PAGES.find((p) => p.path === path)
}
