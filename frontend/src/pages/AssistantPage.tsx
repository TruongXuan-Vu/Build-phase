import {
  memo,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
  type FormEvent,
} from 'react'
import { createPortal } from 'react-dom'
import { Link, useSearchParams } from 'react-router'
import { canAccess, PAGES } from '../auth/access.ts'
import { useAuth } from '../auth/useAuth.ts'
import { applyEvent, llmDownAfter, chipsFor, EMPTY, newId, type ChatMessage, type Conversation } from '../assistant/chat.ts'
import type { ActionResult } from '../cards/ActionBar.tsx'
import { BTN, CHIP } from '../cards/styles.ts'
import CardView from '../cards/CardView.tsx'
import { cardKind, timeLabel, todayLabel, TONE_BADGE } from '../cards/format.ts'
import type { FactsBlock, ThreadDetail, ThreadSummary } from '../cards/types.ts'
import { useCloseSidebar, useSidebarSlot } from '../components/SidebarSlot.ts'
import { ApiError, api } from '../lib/api.ts'

const NEW = '__new'
const GROUP_TITLE: Record<string, string> = {
  need_action: 'Cần bạn xử lý',
  waiting_others: 'Đang chờ người khác',
  done: 'Đã xong',
}
const GROUPS = ['need_action', 'waiting_others', 'done']

const RULES: Partial<Record<string, { title: string; items: string[] }>> = {
  period_plan: {
    title: 'Ràng buộc cứng do hệ thống kiểm tra',
    items: [
      'Không trùng tiết đang dạy.',
      'Không bố trí người đang nghỉ hoặc chính người xin nghỉ.',
      'Gợi ý ưu tiên người đã dạy thay ít tiết nhất (luân phiên).',
    ],
  },
  replan: {
    title: 'Ba cách xử lý xin miễn',
    items: [
      'Giữ: người thay vẫn dạy, lượt xin miễn không được hoàn lại.',
      'Đổi người: người cũ được giải phóng.',
      'Dạy bù: chọn ngày bù, người điều phối xác nhận sau buổi bù.',
    ],
  },
  delegation_draft: {
    title: 'Hệ thống đảm bảo',
    items: [
      'Hết ngày kết thúc thì tự hết hiệu lực.',
      'Người được ủy quyền không ủy quyền tiếp được.',
      'Nhật ký ghi cả người duyệt và người ủy quyền.',
    ],
  },
  assigned_to_me: {
    title: 'Khi không dạy được',
    items: ['Không có nút từ chối.', 'Xin miễn kèm lý do; người điều phối sẽ giữ, đổi người hoặc chuyển dạy bù.'],
  },
}

const WIDE = '(min-width: 1280px)'

/** Màn hình đủ rộng để có cột hồ sơ ca bên phải (xl). jsdom không có matchMedia nên coi là hẹp. */
function useWide(): boolean {
  return useSyncExternalStore(
    (cb) => {
      if (typeof window.matchMedia !== 'function') return () => {}
      const mq = window.matchMedia(WIDE)
      mq.addEventListener('change', cb)
      return () => mq.removeEventListener('change', cb)
    },
    () => typeof window.matchMedia === 'function' && window.matchMedia(WIDE).matches,
    () => false,
  )
}

function ThreadList({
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

/** Màn đầu: việc đang chờ bạn, bấm là mở thẻ. Không còn phải đoán việc nằm ở đâu. */
function NeedList({ threads, onPick }: { threads: ThreadSummary[] | null; onPick: (id: string) => void }) {
  if (threads === null) return null
  const need = threads.filter((t) => t.group === 'need_action')
  if (need.length === 0)
    return (
      <p className="m-0 rounded-lg border border-border bg-card px-4 py-3 text-muted-foreground">
        Không có việc nào cần bạn xử lý lúc này.
      </p>
    )
  return (
    <section aria-label="Việc đang chờ bạn" className="overflow-hidden rounded-lg border border-border bg-card shadow-xs">
      <h2 className="m-0 px-4 py-3 text-[15px] font-semibold leading-6">Đang chờ bạn ({need.length})</h2>
      <ul className="m-0 list-none border-t border-border p-0">
        {need.map((t) => (
          <li key={t.id} className="border-t border-border first:border-t-0">
            <button
              type="button"
              onClick={() => onPick(t.id)}
              className="grid min-h-14 w-full grid-cols-[minmax(0,1fr)_auto] items-center gap-3 px-4 py-3 text-left transition-colors hover:bg-accent"
            >
              <span className="min-w-0">
                <span className="block font-medium">
                  {t.urgent && <span className={`mr-1.5 rounded border px-1.5 text-xs leading-5 ${TONE_BADGE.danger}`}>Đột xuất</span>}
                  {t.title}
                </span>
                <span className="block text-sm text-muted-foreground">{t.subtitle}</span>
              </span>
              <svg aria-hidden="true" width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" className="flex-none text-muted-foreground">
                <path d="M6 3l5 5-5 5" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}

/** Số việc theo luồng, đếm từ danh sách luồng sẵn có (không cần API riêng). */
function Overview({ threads, canAudit }: { threads: ThreadSummary[] | null; canAudit: boolean }) {
  const count = (g: string) => (threads ?? []).filter((t) => t.group === g).length
  const rows = [
    { label: 'Cần bạn xử lý', n: count('need_action') },
    { label: 'Đang chờ người khác', n: count('waiting_others') },
    { label: 'Đã xong', n: count('done') },
  ]
  return (
    <>
      <h2 id="pn-h" className="sr-only">
        Tổng quan
      </h2>
      <dl className="m-0 flex flex-col">
        {rows.map((r) => (
          <div key={r.label} className="border-b border-border py-3 first:pt-0">
            <dt className="text-xs text-muted-foreground">{r.label}</dt>
            <dd className="m-0 text-[15px] font-semibold">{threads === null ? '…' : `${r.n} việc`}</dd>
          </div>
        ))}
      </dl>
      {canAudit && (
        <Link to="/audit" className={`${BTN.secondary} mt-5 w-full no-underline`}>
          Mở nhật ký thay đổi
        </Link>
      )}
    </>
  )
}

function Panel({ detail, canAudit, threads }: { detail: ThreadDetail | null; canAudit: boolean; threads: ThreadSummary[] | null }) {
  if (!detail) return <Overview threads={threads} canAudit={canAudit} />
  const first = detail.cards[0]
  const facts = detail.cards.flatMap((c) => c.blocks).find((b): b is FactsBlock => b.type === 'facts')
  const rules = detail.cards.map((c) => RULES[c.type]).find(Boolean)
  return (
    <>
      <p className="m-0 text-xs font-medium text-muted-foreground">
        {detail.thread.case_id ? `Hồ sơ ca ${detail.thread.case_id.slice(0, 8)}` : cardKind(first?.type ?? '')}
      </p>
      <h2 id="pn-h" className="m-0 mt-0.5 text-[15px] font-semibold leading-6">
        {detail.thread.title}
      </h2>
      <p className="m-0 text-sm text-muted-foreground">{detail.thread.subtitle}</p>
      {facts && (
        <dl className="m-0 mt-4 flex flex-col gap-2">
          {facts.rows.map((f) => (
            <div key={f.label}>
              <dt className="text-xs text-muted-foreground">{f.label}</dt>
              <dd className="m-0 font-medium">{f.value}</dd>
            </div>
          ))}
        </dl>
      )}
      {rules && (
        <section className="mt-5">
          <h3 className="m-0 text-xs font-medium text-muted-foreground">{rules.title}</h3>
          <ul className="m-0 mt-1 list-disc pl-5 text-sm">
            {rules.items.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
        </section>
      )}
      {canAudit && detail.thread.case_id && (
        <Link
          to={`/audit?case_id=${encodeURIComponent(detail.thread.case_id)}`}
          className="mt-5 inline-flex min-h-11 items-center text-sm text-foreground md:min-h-0"
        >
          Xem nhật ký của ca
        </Link>
      )}
    </>
  )
}

interface MessageProps {
  m: ChatMessage
  onDone: (r: ActionResult) => void
  onReload: () => void
  onResume?: (v: 'approve' | 'reject') => void
  onRetry?: () => void
}

// memo: mỗi sự kiện stream chỉ đổi đúng một tin nhắn, các thẻ ở tin khác không phải vẽ lại.
const Message = memo(function Message({ m, onDone, onReload, onResume, onRetry }: MessageProps) {
  if (m.from === 'me')
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-lg bg-primary px-3.5 py-2 whitespace-pre-wrap text-primary-foreground sm:max-w-[80%]">{m.text}</div>
      </div>
    )
  if (m.from === 'sys')
    return (
      <p className="m-0 flex items-center gap-3 text-xs text-muted-foreground">
        <span className="h-px flex-1 bg-border" />
        {m.text}
        <span className="h-px flex-1 bg-border" />
      </p>
    )
  return (
    <div className="flex animate-in gap-3 sm:gap-3">
      <span
        aria-hidden="true"
        className="hidden h-7 w-7 flex-none items-center sm:inline-flex justify-center rounded-md bg-foreground text-xs font-semibold text-primary-foreground"
      >
        TL
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-2">
        <span className="text-xs text-muted-foreground">Trợ lý · {timeLabel(m.at)}</span>
        {m.steps && m.steps.length > 0 && !m.status && !m.error && (
          <details>
            <summary className="flex min-h-8 items-center gap-1 text-xs text-muted-foreground">
              <span className="chev inline-block transition-transform">›</span>Đã thực hiện {m.steps.length} bước
            </summary>
            <ol className="m-0 mt-1 pl-5 text-xs text-muted-foreground">
              {m.steps.map((s, i) => (
                <li key={i}>{s}</li>
              ))}
            </ol>
          </details>
        )}
        {m.status && (
          <p role="status" className="m-0 flex items-center gap-2 text-muted-foreground">
            <span aria-hidden="true" className="h-3 w-3 animate-spin rounded-full border-2 border-border border-t-foreground" />
            {m.status}
          </p>
        )}
        {m.text && <p className="m-0 whitespace-pre-wrap">{m.text}</p>}
        {m.error && (
          <div role="alert" className="flex flex-wrap items-center gap-2 text-muted-foreground">
            <span>Chưa trả lời được câu này.</span>
            {onRetry && (
              <button type="button" className={BTN.secondary} onClick={onRetry}>
                Thử lại
              </button>
            )}
          </div>
        )}
        {m.citations && m.citations.length > 0 && (
          <details className="rounded-md border border-border bg-card px-3 py-2">
            <summary className="flex min-h-8 items-center gap-1 text-xs font-medium text-muted-foreground">
              <span className="chev inline-block transition-transform">›</span>Nguồn ({m.citations.length})
            </summary>
            <ul className="m-0 mt-2 flex list-none flex-col gap-2 p-0 text-sm">
              {m.citations.map((c) => (
                <li key={c.id}>
                  <span className="font-mono text-xs">[{c.id}]</span> <strong className="font-medium">{c.title}</strong>
                  <span className="block text-xs text-muted-foreground">
                    {c.source} · {c.text}
                  </span>
                </li>
              ))}
            </ul>
          </details>
        )}
        {m.interrupt && onResume && (
          <div role="alertdialog" aria-label={m.interrupt.question} className="rounded-md border border-foreground p-3">
            <p className="m-0 font-semibold">{m.interrupt.question}</p>
            <p className="m-0 text-muted-foreground">{m.interrupt.action}</p>
            <div className="mt-2 flex gap-2">
              <button type="button" className={BTN.primary} onClick={() => onResume('approve')}>
                Đồng ý
              </button>
              <button type="button" className={BTN.secondary} onClick={() => onResume('reject')}>
                Từ chối
              </button>
            </div>
          </div>
        )}
        {(m.cards ?? []).map((c) => (
          // key theo phiên bản: thẻ nào đổi (version mới) thì dựng lại sạch trạng thái "Đã lưu"; thẻ không đổi giữ nguyên.
          <CardView key={`${c.id}:${c.version ?? ''}:${c.stamp?.at ?? ''}`} card={c} onDone={onDone} onReload={onReload} />
        ))}
      </div>
    </div>
  )
})

/**
 * Màn chính (T-037): thanh bên là các luồng (GET /threads), giữa là thẻ của luồng đang mở và hội thoại với Trợ lý
 * (POST /chat/stream đọc bằng fetch), bên phải là hồ sơ ca. Thẻ và nút lấy từ dữ liệu hệ thống nên vẫn dùng được khi
 * Trợ lý lỗi (khi đó hiện băng báo lỗi).
 */
export default function AssistantPage() {
  const { user } = useAuth()
  const slot = useSidebarSlot()
  const closeSidebar = useCloseSidebar()
  const wide = useWide()
  const [params, setParams] = useSearchParams()
  const current = params.get('t') ?? NEW
  const [threads, setThreads] = useState<ThreadSummary[] | null>(null)
  const [threadsError, setThreadsError] = useState<string | null>(null)
  const [detail, setDetail] = useState<ThreadDetail | null>(null)
  const [detailError, setDetailError] = useState<string | null>(null)
  const [loadingDetail, setLoadingDetail] = useState(false)
  const [convs, setConvs] = useState<Record<string, Conversation>>({})
  const [llmDown, setLlmDown] = useState(false)
  const [draft, setDraft] = useState('')
  const [toast, setToast] = useState<string | null>(null)
  const [hello] = useState(() => new Date().toISOString())
  const endRef = useRef<HTMLDivElement>(null)
  const feedRef = useRef<HTMLDivElement>(null)
  const loadSeq = useRef(0)
  const composing = useRef(false)
  const conv = convs[current] ?? EMPTY
  const canAudit = canAccess(user?.role, PAGES.find((p) => p.key === 'audit')?.roles ?? null)

  const loadThreads = useCallback(async () => {
    try {
      setThreads(await api.threads())
      setThreadsError(null)
    } catch (err) {
      setThreadsError(err instanceof ApiError ? err.message : 'Không tải được danh sách việc')
    }
  }, [])

  // Chuyển luồng nhanh thì kết quả của lần gọi cũ không được ghi đè luồng mới (đua yêu cầu).
  const loadDetail = useCallback(async (id: string) => {
    const seq = ++loadSeq.current
    if (id === NEW) {
      setDetail(null)
      setDetailError(null)
      setLoadingDetail(false)
      return
    }
    setLoadingDetail(true)
    try {
      const d = await api.thread(id)
      if (seq !== loadSeq.current) return
      setDetail(d)
      setDetailError(null)
    } catch (err) {
      if (seq !== loadSeq.current) return
      setDetail(null)
      setDetailError(err instanceof ApiError ? err.message : 'Không tải được luồng')
    } finally {
      if (seq === loadSeq.current) setLoadingDetail(false)
    }
  }, [])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- nạp dữ liệu khi mở trang
    void loadThreads()
  }, [loadThreads])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- nạp luồng khi đổi luồng đang mở
    void loadDetail(current)
  }, [current, loadDetail])

  // Mở một luồng thì đưa thẻ đang chờ bạn (có nút bấm được) lên đầu vùng đọc.
  const openedThread = detail?.thread.id
  useEffect(() => {
    if (!openedThread) return
    feedRef.current?.querySelector<HTMLElement>('[data-actionable="true"]')?.scrollIntoView?.({ block: 'start' })
  }, [openedThread])

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: 'end' })
  }, [conv.messages.length])

  useEffect(() => {
    if (!toast) return
    const t = setTimeout(() => setToast(null), 4000)
    return () => clearTimeout(t)
  }, [toast])

  const setConv = useCallback(
    (key: string, fn: (c: Conversation) => Conversation) => setConvs((all) => ({ ...all, [key]: fn(all[key] ?? EMPTY) })),
    [],
  )

  const open = useCallback(
    (id: string) => {
      setParams(id === NEW ? {} : { t: id })
      closeSidebar()
    },
    [setParams, closeSidebar],
  )

  async function ask(text: string) {
    const message = text.trim()
    if (!message || conv.busy) return
    const key = current
    const aiId = newId()
    const now = new Date().toISOString()
    setDraft('')
    setConv(key, (c) => ({
      ...c,
      busy: true,
      messages: [
        ...c.messages,
        { id: newId(), from: 'me', text: message, at: now },
        { id: aiId, from: 'ai', text: '', at: now, status: 'Đang gửi' },
      ],
    }))
    try {
      const events = await api.chatStream(message, (convs[key] ?? EMPTY).sessionId)
      for await (const evt of events) {
        setConv(key, (c) => applyEvent(c, aiId, evt).conv)
        // Không đọc cờ từ trong updater: React chạy updater muộn (lúc render), không phải ngay tại đây.
        const down = llmDownAfter(evt)
        if (down !== undefined) setLlmDown(down)
      }
      setConv(key, (c) => ({ ...c, busy: false }))
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'Trợ lý tạm thời không trả lời được.'
      setConv(key, (c) => applyEvent(c, aiId, { event: 'error', data: { message: msg } }).conv)
      if (!(err instanceof ApiError) || err.status === 0 || err.status >= 500) setLlmDown(true)
    }
  }

  // Các hàm dưới đây được truyền vào tin nhắn đã memo: đọc giá trị mới nhất qua ref để tham chiếu không đổi theo từng sự kiện stream.
  const latest = useRef({ current, conv, ask })
  useEffect(() => {
    latest.current = { current, conv, ask }
  })

  const resume = useCallback(
    async (v: 'approve' | 'reject') => {
      const { current: key, conv: c0 } = latest.current
      const sid = c0.sessionId
      if (!sid) return
      setConv(key, (c) => ({ ...c, messages: c.messages.map((m) => ({ ...m, interrupt: undefined })) }))
      try {
        const r = await api.chatResume(sid, v)
        setConv(key, (c) => ({
          ...c,
          messages: [...c.messages, { id: newId(), from: 'ai', text: r.response ?? 'Đã ghi nhận.', at: new Date().toISOString() }],
        }))
      } catch (err) {
        setToast(err instanceof ApiError ? err.message : 'Không gửi được xác nhận')
      }
    },
    [setConv],
  )

  const reload = useCallback(() => void loadDetail(latest.current.current), [loadDetail])

  const onCardDone = useCallback(
    (r: ActionResult) => {
      void loadThreads()
      if (r.action.id === 'create_draft') {
        const id = (r.data as { id?: string } | null)?.id
        setToast('Đã tạo đơn nháp. Kiểm tra rồi bấm Gửi duyệt.')
        if (id) open(`case:${id}`)
        return
      }
      setToast(`Đã lưu: ${r.action.label}`)
      void loadDetail(latest.current.current)
    },
    [loadThreads, loadDetail, open],
  )

  const onResume = useCallback((v: 'approve' | 'reject') => void resume(v), [resume])

  function submit(e: FormEvent) {
    e.preventDefault()
    void ask(draft)
  }

  const header = detail
    ? { title: detail.thread.title, sub: detail.thread.subtitle }
    : user?.role === 'principal'
      ? { title: 'Tóm tắt sáng nay', sub: `${todayLabel()} · Cập nhật lúc ${timeLabel(hello)}` }
      : { title: 'Trợ lý', sub: 'Hỏi quy chế, xem việc của bạn, soạn đơn xin nghỉ' }

  const threadMessage = useMemo<ChatMessage | null>(
    () => (detail ? { id: 'thread', from: 'ai', text: '', at: detail.thread.updated_at, cards: detail.cards } : null),
    [detail],
  )
  const helloMessage = useMemo<ChatMessage>(
    () => ({
      id: 'hello',
      from: 'ai',
      at: hello,
      text: `Chào ${user?.name ?? 'bạn'}. Trợ lý chỉ đọc và soạn nháp; duyệt, bố trí và ủy quyền chỉ được ghi khi bạn bấm nút trên thẻ.`,
    }),
    [hello, user?.name],
  )

  const panel = <Panel detail={detail} canAudit={canAudit} threads={threads} />

  return (
    <div className="flex min-h-0 flex-1 flex-col md:h-dvh md:flex-none xl:flex-row">
      {slot &&
        createPortal(
          <ThreadList
            threads={threads}
            error={threadsError}
            current={current}
            onPick={open}
            onNew={() => {
              setConvs((all) => ({ ...all, [NEW]: EMPTY }))
              open(NEW)
            }}
          />,
          slot,
        )}
      <section aria-label="Cuộc trò chuyện với trợ lý" className="flex min-w-0 flex-1 flex-col md:min-h-0">
        <header className="flex items-center justify-between gap-4 border-b border-border px-4 py-3.5 sm:px-6">
          <div className="min-w-0">
            <h1 className="m-0 text-xl font-semibold leading-7">{header.title}</h1>
            <p className="m-0 text-sm text-muted-foreground">{header.sub}</p>
          </div>
          {detail?.thread.case_id && (
            <span className="flex-none rounded border border-border bg-muted px-1.5 font-mono text-xs">{detail.thread.case_id.slice(0, 8)}</span>
          )}
        </header>
        {llmDown && (
          <div role="status" className="mx-4 mt-4 flex gap-2.5 rounded-lg border border-border bg-card px-3 py-2.5 sm:mx-6">
            <span aria-hidden="true" className="mt-2 h-2 w-2 flex-none rounded-full bg-waiting" />
            <span>
              <strong className="font-medium">Trợ lý tạm thời không trả lời được.</strong> Thẻ đơn, phương án và nút duyệt vẫn
              dùng được vì chúng lấy từ dữ liệu hệ thống, không do trợ lý viết ra.
            </span>
          </div>
        )}
        <div ref={feedRef} className="flex flex-1 flex-col gap-5 px-4 py-5 sm:px-6 md:min-h-0 md:overflow-y-auto">
          {detailError && (
            <div role="alert" className="flex flex-wrap items-center gap-3 rounded-md border border-destructive/40 bg-destructive/5 p-3">
              <span className="min-w-0 flex-1 text-destructive-text">{detailError}</span>
              <button type="button" className={BTN.secondary} onClick={reload}>
                Thử lại
              </button>
            </div>
          )}
          {loadingDetail && !detail && !detailError && (
            <p role="status" className="m-0 text-muted-foreground">
              Đang mở luồng…
            </p>
          )}
          {!wide && detail && (
            <details className="rounded-lg border border-border bg-card px-4 py-2.5">
              <summary className="flex min-h-11 items-center gap-1 font-medium">
                <span className="chev inline-block transition-transform">›</span>Hồ sơ ca và quy tắc
              </summary>
              <div className="pb-2">{panel}</div>
            </details>
          )}
          {threadMessage && <Message m={threadMessage} onDone={onCardDone} onReload={reload} />}
          {!detail && !detailError && !loadingDetail && conv.messages.length === 0 && (
            <>
              <Message m={helloMessage} onDone={onCardDone} onReload={reload} />
              <NeedList threads={threads} onPick={open} />
            </>
          )}
          {conv.messages.map((m, i) => (
            <Message
              key={m.id}
              m={m}
              onDone={onCardDone}
              onReload={reload}
              onResume={onResume}
              onRetry={
                m.error && !conv.busy
                  ? () => {
                      const asked = conv.messages.slice(0, i).findLast((x) => x.from === 'me')
                      if (asked) void latest.current.ask(asked.text)
                    }
                  : undefined
              }
            />
          ))}
          <div ref={endRef} />
        </div>
        <div className="sticky bottom-0 z-10 border-t border-border bg-background px-4 py-3 sm:px-6 md:static">
          <div className="-mx-4 mb-2 flex gap-1.5 overflow-x-auto px-4 pb-0.5 sm:-mx-6 sm:px-6 md:mx-0 md:px-0 [scrollbar-width:none]">
            {chipsFor(user?.role ?? '').map((c) => (
              <button
                key={c}
                type="button"
                disabled={conv.busy}
                onClick={() => void ask(c)}
                className={`${CHIP} flex-none border-border bg-card hover:bg-accent`}
              >
                {c}
              </button>
            ))}
          </div>
          <form onSubmit={submit} className="relative">
            <label htmlFor="ask" className="sr-only">
              Nhắn trợ lý
            </label>
            <textarea
              id="ask"
              rows={1}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onCompositionStart={() => (composing.current = true)}
              onCompositionEnd={() => (composing.current = false)}
              onKeyDown={(e) => {
                // Gõ tiếng Việt bằng bộ gõ (Telex, VNI): Enter chốt chữ đang gõ, không phải gửi tin.
                if (e.key === 'Enter' && !e.shiftKey && !composing.current && !e.nativeEvent.isComposing) {
                  e.preventDefault()
                  void ask(draft)
                }
              }}
              placeholder="Nhắn trợ lý…"
              className="block min-h-12 w-full resize-none rounded-lg border border-input bg-card py-3 pr-14 pl-3.5 leading-5"
            />
            <button
              type="submit"
              aria-label="Gửi"
              disabled={conv.busy || !draft.trim()}
              className="absolute right-2 bottom-2 inline-flex h-8 w-8 items-center justify-center rounded-md bg-primary text-primary-foreground transition-colors hover:bg-primary-hover disabled:opacity-40"
            >
              <svg aria-hidden="true" width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round">
                <path d="M8 13V3M3.5 7.5L8 3l4.5 4.5" />
              </svg>
            </button>
          </form>
        </div>
      </section>
      {wide && (
        <aside aria-labelledby="pn-h" className="h-dvh w-80 flex-none overflow-y-auto border-l border-border bg-card px-5 py-5">
          {panel}
        </aside>
      )}
      {toast && (
        <div
          role="status"
          className="fixed inset-x-4 bottom-24 z-50 animate-in rounded-md bg-foreground px-4 py-2 text-sm text-primary-foreground shadow-xs md:inset-x-auto md:right-4 md:bottom-4"
        >
          {toast}
        </div>
      )}
    </div>
  )
}
