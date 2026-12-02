import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { Icon } from './Icon'

type Notice = { tone: 'ok' | 'bad'; text: string; n: number }
const Ctx = createContext<(tone: Notice['tone'], text: string) => void>(() => {})
export const useNotify = () => useContext(Ctx)

export function NoticeProvider({ children }: { children: ReactNode }) {
  const [notice, setNotice] = useState<Notice | null>(null)
  const notify = useCallback((tone: Notice['tone'], text: string) => setNotice({ tone, text, n: Date.now() }), [])
  useEffect(() => {
    if (!notice) return
    const t = setTimeout(() => setNotice(null), notice.tone === 'ok' ? 5_000 : 12_000)
    return () => clearTimeout(t)
  }, [notice])
  return (
    <Ctx.Provider value={notify}>
      {children}
      <div aria-live="polite" className="pointer-events-none fixed inset-x-0 top-16 z-[60] flex justify-center px-4">
        {notice && (
          <div key={notice.n} data-testid="notice" data-tone={notice.tone} className={`rise pointer-events-auto flex max-w-xl items-start gap-2.5 rounded-2xl border bg-white px-4 py-3 text-[14px] font-medium text-ink shadow-xl ${notice.tone === 'ok' ? 'border-ok-fg' : 'border-bad-fg'}`}>
            <Icon n={notice.tone === 'ok' ? 'check' : 'warn'} className={`mt-0.5 ${notice.tone === 'ok' ? 'text-ok-fg' : 'text-bad-fg'}`} />
            <p>{notice.text}</p>
            <button type="button" aria-label="Đóng thông báo" onClick={() => setNotice(null)} className="-my-2 -mr-2 grid size-9 shrink-0 place-items-center rounded-full hover:bg-neutral-bg"><Icon n="x" size={16} /></button>
          </div>
        )}
      </div>
    </Ctx.Provider>
  )
}
