import type { RoleOption, User } from '../types/api.ts'

/** Mọi vai trò của người dùng (backend cũ không trả `roles` thì chỉ có vai trò đang dùng, nhãn là mã). */
export function rolesOf(user: User): RoleOption[] {
  return user.roles && user.roles.length > 0 ? user.roles : [{ role: user.role, label: user.role }]
}

/** Nhãn tiếng Việt của vai trò đang dùng (từ pack qua /me), không có thì là mã. */
export function roleLabel(user: User, role: string = user.role): string {
  return rolesOf(user).find((r) => r.role === role)?.label ?? role
}

// Tên dự phòng cho vai trò mà người dùng không có (để nói "trang này dành cho ai" ở màn 403). Tên chính thức do pack quyết định.
const FALLBACK_NAME: Record<string, string> = {
  teacher: 'Giáo viên',
  dept_head: 'Tổ trưởng chuyên môn',
  bgh: 'Ban Giám hiệu',
  principal: 'Hiệu trưởng',
  admin: 'Điều phối viên',
}

/** Tên hiển thị của một vai trò: ưu tiên nhãn từ pack của chính người dùng, rồi tên dự phòng. Không bao giờ in mã thô nếu biết tên. */
export function roleName(user: User | null, role: string): string {
  const own = user ? rolesOf(user).find((r) => r.role === role && r.label !== r.role) : undefined
  return own?.label ?? FALLBACK_NAME[role] ?? role
}
