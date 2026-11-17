import { createContext } from 'react'
import type { User } from '../types/api.ts'

export interface AuthState {
  /** Người dùng hiện tại (lấy từ GET /me); null khi chưa đăng nhập. */
  user: User | null
  /** true khi phiên vừa bị server từ chối (401): trang đăng nhập hiện thông báo. */
  expired: boolean
  login: (email: string, password: string) => Promise<void>
  logout: () => void
}

export const AuthContext = createContext<AuthState | null>(null)
