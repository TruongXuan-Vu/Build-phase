import { useSyncExternalStore } from 'react'

export type Theme = 'light' | 'dark'

const KEY = 'ui-v2.theme'
const listeners = new Set<() => void>()

function resolve(): Theme {
  try {
    const saved = localStorage.getItem(KEY)
    if (saved === 'dark' || saved === 'light') return saved
  } catch {
    // ignore storage errors
  }
  return typeof matchMedia === 'function' && matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

function apply(theme: Theme) {
  if (typeof document !== 'undefined') document.documentElement.dataset.theme = theme
}

let current: Theme = resolve()
apply(current)

if (typeof matchMedia === 'function') {
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', (e) => {
    try {
      if (localStorage.getItem(KEY)) return
    } catch {
      // ignore storage errors
    }
    current = e.matches ? 'dark' : 'light'
    apply(current)
    listeners.forEach((f) => f())
  })
}

export function useTheme(): Theme {
  return useSyncExternalStore(
    (f) => {
      listeners.add(f)
      return () => listeners.delete(f)
    },
    () => current,
  )
}

export function toggleTheme(): void {
  current = current === 'dark' ? 'light' : 'dark'
  try {
    localStorage.setItem(KEY, current)
  } catch {
    // ignore storage errors
  }
  apply(current)
  listeners.forEach((f) => f())
}
