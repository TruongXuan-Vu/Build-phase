import { useCallback, useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import { useNavigate } from 'react-router'
import { BTN } from '../cards/styles.ts'
import { timeLabel, TONE_BADGE } from '../cards/format.ts'
import type { ThreadSummary } from '../cards/types.ts'
import { ApiError, api } from '../lib/api.ts'
import { useCloseSidebar, useSidebarSlot } from './SidebarSlot.ts'
import { useAutoRefresh } from './useAutoRefresh.ts'

const GROUP_TITLE: Record<string, string> = {
  need_action: 'Cần bạn xử lý',
  waiting_others: 'Đang chờ người khác',
  done: 'Đã xong',
}
const GROUPS = ['need_action', 'waiting_others', 'done']

export function ThreadList({
  threads,
  error,
  current,
  onPick,
  onNew,
}: {
  threads: ThreadSummary[] | null
  error: string | null
  current: string
  onPick: (id: string) => void
  onNew: () => void
}) {
  return (
    <>
      <button type="button" onClick={onNew} className={`${BTN.primary} gap-2`}>
        <span aria-hidden="true">+</span> Cuộc trò chuyện mới
      </button>
      <nav aria-label="Các cuộc trò chuyện" className="flex flex-col gap-3">
        {error && (
          <p role="alert" className="m-0 px-2 text-sm text-destructive-text">
            {error}
          </p>
        )}
        {threads === null && !error && (
          <p role="status" className="m-0 px-2 text-sm text-muted-foreground">
            Đang tải việc của bạn…
          </p>
        )}
        {threads?.length === 0 && (
          <p className="m-0 px-2 text-sm text-muted-foreground">
            Chưa có việc nào. Đơn nghỉ và việc dạy thay của bạn sẽ hiện ở đây.
          </p>
        )}
        {GROUPS.map((g) => {
          const rows = (threads ?? []).filter((t) => t.group === g)
          if (rows.length === 0) return null
          return (
            <div key={g} className="flex flex-col gap-0.5">
              <h2 className="m-0 mb-1 px-2.5 font-sans text-[11px] leading-4 font-medium text-muted-foreground">
                {GROUP_TITLE[g]} ({rows.length})
              </h2>
              {rows.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  aria-current={t.id === current ? 'page' : undefined}
                  onClick={() => onPick(t.id)}
                  className={`flex min-h-11 w-full items-start gap-2.5 rounded-md border px-2.5 py-2 text-left transition-colors hover:bg-accent ${
                    t.id === current ? 'border-border bg-secondary' : 'border-transparent bg-transparent'
                  }`}
                >
                  <span
                    aria-hidden="true"
                    className={`mt-1.5 h-2 w-2 flex-none rounded-full ${t.unread && t.id !== current ? 'bg-active' : 'bg-transparent'}`}
                  />
                  <span className="min-w-0 flex-1">
                    <span className={`line-clamp-2 leading-5 ${t.unread && t.id !== current ? 'font-semibold' : 'font-medium'}`}>
                      {t.urgent && (
                        <span className={`mr-1.5 rounded border px-1 text-xs font-medium leading-5 ${TONE_BADGE.warning}`}>Đột xuất</span>
                      )}
                      {t.title}
                    </span>
                    <span className="block text-xs leading-5 text-muted-foreground">{t.subtitle}</span>
                  </span>
                  <span className="flex-none text-xs leading-5 text-muted-foreground">{timeLabel(t.updated_at)}</span>
                </button>
              ))}
            </div>
          )
        })}
      </nav>
    </>
  )
}


/** Danh sách luồng ở thanh bên của các trang không phải Trợ lý (Nhật ký, Ủy quyền): bấm một luồng thì về Trợ lý và mở luồng đó. */
export function SidebarThreads() {
  const slot = useSidebarSlot()
  const closeSidebar = useCloseSidebar()
  const navigate = useNavigate()
  const [threads, setThreads] = useState<ThreadSummary[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async (isLive: () => boolean = () => true) => {
    try {
      const t = await api.threads()
      if (isLive()) {
        setThreads(t)
        setError(null)
      }
    } catch (err) {
      if (isLive()) setError(err instanceof ApiError ? err.message : 'Không tải được danh sách việc')
    }
  }, [])

  useEffect(() => {
    let live = true
    // eslint-disable-next-line react-hooks/set-state-in-effect -- nạp dữ liệu khi mở trang
    void load(() => live)
    return () => {
      live = false
    }
  }, [load])
  // Việc mới tự hiện cả khi đang ở Nhật ký hay Ủy quyền.
  useAutoRefresh(load)

  if (!slot) return null
  const go = (id: string | null) => {
    closeSidebar()
    navigate(id ? `/?t=${encodeURIComponent(id)}` : '/')
  }
  return createPortal(<ThreadList threads={threads} error={error} current="" onPick={go} onNew={() => go(null)} />, slot)
}
