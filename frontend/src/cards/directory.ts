import { api } from '../lib/api.ts'
import type { DirectoryUser } from '../types/api.ts'

// Danh bạ cho các ô chọn giáo viên trong trang (GET /users, server lọc theo tenant). Nạp một lần cho mỗi cơ sở: lọc
// `campus_id` ở server nên trường nhiều cơ sở không bị cắt ở MAX_USERS. Vai trò lọc ở ô chọn (một người có nhiều vai trò).
const MAX_USERS = 200
const byCampus = new Map<string, Promise<DirectoryUser[]>>()

export function loadDirectory(campusId?: string | null): Promise<DirectoryUser[]> {
  const key = campusId ?? ''
  let rows = byCampus.get(key)
  if (!rows) {
    rows = api.users({ limit: MAX_USERS, ...(campusId ? { campus_id: campusId } : {}) }).catch((err: unknown) => {
      byCampus.delete(key)
      throw err
    })
    byCampus.set(key, rows)
  }
  return rows
}

/** Xóa danh bạ đã nạp: gọi khi đăng xuất, hết phiên, đổi người hay đổi vai trò (danh bạ theo quyền của người xem). */
export function resetDirectoryCache(): void {
  byCampus.clear()
}
