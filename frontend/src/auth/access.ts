import type { Role } from '../types/api.ts'

/**
 * BẢNG TRANG THEO VAI TRÒ — khai báo MỘT chỗ duy nhất (route, menu và guard đều đọc từ đây).
 * Theo Quy trình v2 (ý kiến thành viên nhóm, chưa kiểm chứng với trường): vai trò gồm teacher, dept_head (tổ trưởng),
 * bgh (thành viên Ban Giám hiệu), principal (hiệu trưởng), admin; không còn registrar (giáo vụ).
 * Tên vai trò là chuỗi khớp `role` của backend (chưa chốt), nên không dùng enum: đổi hoặc thêm vai trò chỉ cần sửa
 * danh sách bên dưới. Backend vẫn là nơi quyết định quyền thật (đúng cơ sở, đúng tổ, ủy quyền còn hiệu lực...);
 * bảng này chỉ quyết định trang nào hiện cho vai trò nào.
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
  // S1: tạo và gửi đơn. Giáo viên, tổ trưởng và BGH gửi đơn như nhau; hiệu trưởng xin nghỉ ngoài hệ thống nên không có.
  { key: 'my-cases', path: '/my-cases', title: 'Đơn của tôi', roles: ['teacher', 'dept_head', 'bgh'] },
  // S7: người được bố trí dạy thay báo hoàn thành hoặc xin miễn (không có nút từ chối).
  { key: 'duties', path: '/duties', title: 'Việc dạy thay của tôi', roles: ['teacher', 'dept_head'] },
  // S3: duyệt MỘT bước. Hiệu trưởng (mọi cơ sở) hoặc BGH có ủy quyền cho cơ sở. Tổ trưởng không duyệt.
  { key: 'approvals', path: '/approvals', title: 'Duyệt đơn', roles: ['principal', 'bgh'] },
  // S2: bố trí người thay, xử lý xin miễn (giữ, đổi người, dạy bù). Tổ trưởng chỉ đơn cùng tổ; BGH theo cơ sở ủy quyền.
  { key: 'coordination', path: '/coordination', title: 'Điều phối dạy thay', roles: ['dept_head', 'principal', 'bgh'] },
  // S8: hiệu trưởng tạo/thu hồi ủy quyền; BGH chỉ xem ủy quyền của mình.
  { key: 'delegations', path: '/delegations', title: 'Ủy quyền duyệt', roles: ['principal', 'bgh'] },
  { key: 'admin', path: '/admin', title: 'Quản trị', roles: ['admin'] },
]

export function canAccess(role: Role | null | undefined, roles: readonly Role[] | null): boolean {
  if (role === null || role === undefined) return false
  return roles === null || roles.includes(role)
}

export function pagesFor(role: Role | null | undefined, pages: readonly PageAccess[] = PAGES): PageAccess[] {
  return pages.filter((p) => canAccess(role, p.roles))
}
