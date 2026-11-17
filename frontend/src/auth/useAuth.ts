import { useContext } from 'react'
import { AuthContext, type AuthState } from './AuthContext.ts'

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth phải dùng bên trong <AuthProvider>')
  return ctx
}
