import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api } from '../lib/api.ts'
import { clearSession, onUnauthorized, setToken } from '../lib/session.ts'
import type { User } from '../types/api.ts'
import { AuthContext, type AuthState } from './AuthContext.ts'

export default function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [expired, setExpired] = useState(false)

  // Server trả 401 (token sai hoặc hết hạn): lớp API đã xóa phiên, ở đây bỏ người dùng để guard đưa về /login.
  useEffect(
    () =>
      onUnauthorized(() => {
        setUser(null)
        setExpired(true)
      }),
    [],
  )

  const login = useCallback(async (email: string, password: string) => {
    const { access_token } = await api.login(email, password)
    setToken(access_token)
    try {
      setUser(await api.me()) // người dùng hiện tại luôn lấy từ /me
      setExpired(false)
    } catch (err) {
      clearSession()
      throw err
    }
  }, [])

  const logout = useCallback(() => {
    clearSession()
    setUser(null)
    setExpired(false)
  }, [])

  const value = useMemo<AuthState>(() => ({ user, expired, login, logout }), [user, expired, login, logout])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
