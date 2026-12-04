import { useApi } from '../api/queries.ts'
import type { Thread } from '../api/types.ts'
import { CardBadgeView, CardView } from '../cards/CardView'
import { fmtAt } from '../data/dates'
import { go } from '../state/nav'
import { Badge, Button, EmptyState } from '../ui/kit'
import { Loaded } from '../ui/Query'

const GROUPS: [Thread['group'], string][] = [['need_action', 'Đang chờ bạn'], ['waiting_others', 'Đang chờ người khác'], ['done', 'Đã xong trong 14 ngày']]

export function ThreadCards({ threadId }: { threadId: string }) {
  const q = useApi('/api/v1/threads/{thread_id}', { path: { thread_id: threadId } })
  return <Loaded q={q} label="chi tiết" height="h-96">{(d) => <div className="space-y-3">{d.cards.map((c) => <CardView key={c.id} card={c} />)}</div>}</Loaded>
}

export function ThreadButton({ t, on, open }: { t: Thread; on: boolean; open: () => void }) {
  const hint = t.subtitle.split(' · ').slice(1).join(' · ')
  const todo = t.group === 'need_action'
  return (
    <button type="button" data-thread={t.id} aria-current={on || undefined} onClick={open} className={`w-full rounded-xl p-3 text-left ${on ? 'bg-neutral-bg ring-[3px] ring-ink' : 'bg-white ring-1 ring-line'}`}>
      <span className="flex items-start justify-between gap-2"><span className="font-bold leading-snug">{todo && <span className="mr-1.5 inline-block size-2 -translate-y-px rounded-full bg-now" aria-hidden="true" />}{t.title}</span><time dateTime={t.updated_at} className="shrink-0 text-xs font-medium text-ink-2">{fmtAt(t.updated_at)}</time></span>
      <span className="mt-1 flex flex-wrap items-center gap-2">
        <CardBadgeView badge={t.badge} />
        {t.urgent && <Badge tone="danger">Đột xuất</Badge>}
        {hint && <span className="text-sm font-semibold text-ink">{hint}</span>}
      </span>
    </button>
  )
}

export function HistoryPage({ id, mobile }: { id: string | null; mobile?: boolean }) {
  const q = useApi('/api/v1/threads')
  return (
    <Loaded q={q} label="lịch sử" height="h-96">{(all) => {
      if (!all.length) return <EmptyState icon="clock" title="Chưa có lịch sử" text="Đơn nghỉ, phân công dạy thay và các thay đổi sẽ được ghi lại ở đây." />
      const sel = id ?? (mobile ? null : all[0].id)
      if (mobile && sel) return <div className="space-y-3"><Button icon="left" onClick={() => go('history')}>Về danh sách</Button><ThreadCards threadId={sel} /></div>
      return (
        <div className="grid items-start gap-3 min-[1280px]:h-full min-[1280px]:grid-cols-[320px_minmax(0,1fr)] min-[1280px]:grid-rows-[minmax(0,1fr)]">
          <section className="surface scroll-thin max-h-full overflow-y-auto p-3" aria-label="Lịch sử">
            {GROUPS.map(([g, label]) => {
              const items = all.filter((t) => t.group === g)
              return items.length > 0 && (
                <div key={g} className="mb-2"><h2 className="px-2 py-1 text-sm font-bold text-ink-3">{label} · {items.length}</h2>
                  <ul className="space-y-1.5">{items.map((t) => <li key={t.id}><ThreadButton t={t} on={t.id === sel} open={() => go('history', t.id)} /></li>)}</ul></div>
              )
            })}
          </section>
          {sel && <div className="scroll-thin max-h-full overflow-y-auto"><ThreadCards key={sel} threadId={sel} /></div>}
        </div>
      )
    }}</Loaded>
  )
}
