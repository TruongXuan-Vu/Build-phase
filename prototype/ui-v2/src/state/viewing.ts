import { useEffect, useSyncExternalStore } from 'react'

export interface Viewing { threadId: string; title: string }
let current: Viewing | null = null
const listeners = new Set<() => void>()
const set = (v: Viewing | null) => {
  current = v
  listeners.forEach((f) => f())
}

export const useViewing = () => useSyncExternalStore((f) => { listeners.add(f); return () => listeners.delete(f) }, () => current)

export function useSetViewing(threadId: string | null, title: string) {
  useEffect(() => {
    if (!threadId) return
    set({ threadId, title })
    return () => set(null)
  }, [threadId, title])
}
