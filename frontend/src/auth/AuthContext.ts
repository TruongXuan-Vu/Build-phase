import { createContext } from 'react'
import type { User } from '../types/api.ts'

export interface AuthState {
  /** Người dùng hiện tại (lấy từ GET /me); null khi chưa đăng nhập. */
  user: User | null
  /** true khi phiên vừa bị server từ chối (401): trang đăng nhập hiện thông báo. */
  expired: boolean
  /** true khi người dùng vừa tự đăng xuất: người đăng nhập tiếp theo không bị đưa về trang của người trước. */
  signedOut?: boolean
  /**
   * true trong lúc trang vừa tải đang hỏi server xem còn phiên không (cookie làm mới). Lúc này chưa biết đã đăng nhập
   * hay chưa: guard chờ, không đẩy về /login.
   */
  restoring?: boolean
  /** Trả người dùng vừa đăng nhập (để màn đăng nhập biết có cần chọn vai trò không). */
  login: (email: string, password: string) => Promise<User>
  /** Đổi vai trò đang dùng (T-046): server cấp token mới cho vai trò đó. */
  switchRole: (role: string) => Promise<User>
  logout: () => void
}

export const AuthContext = createContext<AuthState | null>(null)
