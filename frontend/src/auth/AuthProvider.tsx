import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { resetDirectoryCache } from '../cards/directory.ts'
import { api } from '../lib/api.ts'
import { clearSession, onUnauthorized, setToken } from '../lib/session.ts'
import type { User } from '../types/api.ts'
import { AuthContext, type AuthState } from './AuthContext.ts'

export default function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [expired, setExpired] = useState(false)
  const [signedOut, setSignedOut] = useState(false)

  // Server trả 401 (token sai hoặc hết hạn): lớp API đã xóa phiên, ở đây bỏ người dùng để guard đưa về /login.
  useEffect(
    () =>
      onUnauthorized(() => {
        resetDirectoryCache()
        setUser(null)
        setExpired(true)
      }),
    [],
  )

  const adopt = useCallback(async (token: string) => {
    resetDirectoryCache() // người mới hoặc vai trò mới: danh bạ theo quyền mới
    setToken(token)
    try {
      const me = await api.me() // người dùng hiện tại luôn lấy từ /me
      setUser(me)
      setExpired(false)
      setSignedOut(false)
      return me
    } catch (err) {
      clearSession()
      throw err
    }
  }, [])

  const login = useCallback(
    async (email: string, password: string) => adopt((await api.login(email, password)).access_token),
    [adopt],
  )

  const switchRole = useCallback(async (role: string) => adopt((await api.switchRole(role)).access_token), [adopt])

  const logout = useCallback(() => {
    resetDirectoryCache()
    clearSession()
    setUser(null)
    setExpired(false)
    setSignedOut(true)
  }, [])

  const value = useMemo<AuthState>(
    () => ({ user, expired, signedOut, login, switchRole, logout }),
    [user, expired, signedOut, login, switchRole, logout],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
