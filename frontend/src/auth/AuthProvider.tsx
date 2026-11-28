import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { resetDirectoryCache } from '../cards/directory.ts'
import { api } from '../lib/api.ts'
import { clearSession, getToken, onUnauthorized, setToken } from '../lib/session.ts'
import type { User } from '../types/api.ts'
import { AuthContext, type AuthState } from './AuthContext.ts'

export default function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [expired, setExpired] = useState(false)
  const [signedOut, setSignedOut] = useState(false)
  // Trang vừa tải (F5, mở lại tab): access token trong bộ nhớ đã mất, nhưng cookie làm mới có thể còn.
  const [restoring, setRestoring] = useState(() => getToken() === null)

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

  // Khôi phục phiên một lần khi mở trang. Không còn phiên (chưa đăng nhập, đã đăng xuất, cookie hết hạn) thì thôi,
  // không báo "phiên hết hạn": người dùng chỉ thấy màn đăng nhập như bình thường.
  useEffect(() => {
    if (getToken() !== null) return
    let live = true
    api
      .refresh()
      .then((r) => {
        // Trong lúc chờ mà người dùng đã tự đăng nhập thì phiên đó thắng, không ghi đè bằng phiên cũ.
        if (getToken() === null) return adopt(r.access_token)
      })
      .catch(() => {})
      .finally(() => {
        if (live) setRestoring(false)
      })
    return () => {
      live = false
    }
  }, [adopt])

  const login = useCallback(
    async (email: string, password: string) => adopt((await api.login(email, password)).access_token),
    [adopt],
  )

  const switchRole = useCallback(async (role: string) => adopt((await api.switchRole(role)).access_token), [adopt])

  const logout = useCallback(() => {
    // Xóa cookie làm mới ở server để tải lại trang không vào lại được. Lỗi mạng thì trang này vẫn đăng xuất.
    void api.logout().catch(() => {})
    resetDirectoryCache()
    clearSession()
    setUser(null)
    setExpired(false)
    setSignedOut(true)
  }, [])

  const value = useMemo<AuthState>(
    () => ({ user, expired, signedOut, restoring, login, switchRole, logout }),
    [user, expired, signedOut, restoring, login, switchRole, logout],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
