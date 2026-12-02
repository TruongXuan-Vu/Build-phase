import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api } from '../api/client.ts'
import { queryClient } from '../api/queries.ts'
import type { User } from '../api/types.ts'

const SIGNED_IN = 'ui-v2.signedIn'
interface Session {
  user: User | null
  status: 'loading' | 'ready' | 'offline'
  choosing: boolean
  retry: () => void
  login: (email: string, password: string) => Promise<void>
  choose: (role: string) => Promise<void>
  logout: () => Promise<void>
}
const Ctx = createContext<Session | null>(null)

const identity = (u: User | null) => (u ? `${u.id}|${u.role}` : '')

export function SessionProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [status, setStatus] = useState<Session['status']>(() => (localStorage.getItem(SIGNED_IN) ? 'loading' : 'ready'))
  const [choosing, setChoosing] = useState(false)

  const restore = () => {
    if (!localStorage.getItem(SIGNED_IN)) return
    setStatus('loading')
    api.renew().catch(() => setStatus('offline'))
  }
  useEffect(() => {
    let current: User | null = null
    api.onSession((s) => {
      const next = s?.user ?? null
      if (next) localStorage.setItem(SIGNED_IN, '1')
      else localStorage.removeItem(SIGNED_IN)
      if (identity(current) !== identity(next)) queryClient.clear()
      if (current && current.id !== next?.id) sessionStorage.clear()
      current = next
      setUser(next)
      setStatus('ready')
    })
    restore()
  }, [])

  const value = useMemo<Session>(
    () => ({
      user,
      status,
      choosing,
      retry: restore,
      login: async (email, password) => {
        setChoosing(true)
        const s = await api.login(email, password).catch((e) => { setChoosing(false); throw e })
        setChoosing(s.user.roles.length > 1)
      },
      choose: async (role) => {
        if (role !== user?.role) await api.switchRole(role)
        setChoosing(false)
      },
      logout: () => api.logout(),
    }),
    [user, status, choosing],
  )
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useSession(): Session {
  const s = useContext(Ctx)
  if (!s) throw new Error('useSession cần SessionProvider')
  return s
}
export function useMe(): User {
  const { user } = useSession()
  if (!user) throw new Error('useMe cần người dùng đã đăng nhập')
  return user
}
export const roleLabel = (u: User) => u.roles.find((r) => r.role === u.role)?.label ?? u.role
