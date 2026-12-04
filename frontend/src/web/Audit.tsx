import { useDeferredValue, useState } from 'react'
import { keepPreviousData, useInfiniteQuery } from '@tanstack/react-query'
import { api } from '../api/client.ts'
import { useApi } from '../api/queries.ts'
import type { AuditItem } from '../api/types.ts'
import { useWrite } from '../cards/useWrite'
import { saveBlob } from '../data/csv'
import { fmtDate, vnClock } from '../data/dates'
import { Icon } from '../ui/Icon'
import { Button, EmptyState } from '../ui/kit'
import { Loaded } from '../ui/Query'
import { useNames } from './OpenPeriods'

const FIELD = 'min-h-11 rounded-xl border border-line bg-white px-3 text-sm text-ink'
const PAGE = 50

function detail(e: AuditItem, nameOf: (id: string) => string): string {
  const r = (e.tool_result ?? {}) as { periods?: { teacher_id?: string }[]; reason?: string; note?: string; name?: string }
  if (e.action.startsWith('account.')) return `Tài khoản của ${r.name}`
  const n = r.periods?.length ?? 0
  const people = [...new Set((r.periods ?? []).flatMap((p) => (p.teacher_id && nameOf(p.teacher_id) ? [nameOf(p.teacher_id)] : [])))]
  return [n ? `${n} tiết${people.length ? `: ${people.join(', ')}` : ''}` : '', r.reason ?? r.note ?? ''].filter(Boolean).join('. ')
}

export function AuditPage({ mobile }: { mobile?: boolean }) {
  const [f, setF] = useState({ q: '', actor_id: '', action: '', from: '', to: '' })
  const set = (v: Partial<typeof f>) => setF((x) => ({ ...x, ...v }))
  const { busy, write } = useWrite()
  const [error, setError] = useState('')
  const typed = useDeferredValue(f)
  const query = Object.fromEntries(Object.entries(typed).filter(([, v]) => v.trim())) as Partial<typeof f>
  const feed = useInfiniteQuery({
    queryKey: ['/api/v1/audit', query],
    queryFn: ({ pageParam }) => api.get('/api/v1/audit', { query: { ...query, limit: PAGE, ...(pageParam ? { before_id: pageParam } : {}) } }),
    initialPageParam: 0,
    getNextPageParam: (last) => last.next_before_id ?? undefined,
    placeholderData: keepPreviousData,
  })
  const recent = useApi('/api/v1/audit', { query: { limit: 200 } }).data?.items ?? []
  const actions = [...new Map(recent.map((e) => [e.action, e.action_label]))].sort((a, b) => a[1].localeCompare(b[1], 'vi'))
  const people = useApi('/api/v1/users', { query: { limit: 200 } }).data ?? []
  const nameOf = useNames()
  const exportCsv = async () => {
    setError('')
    const r = await write(() => api.download('/api/v1/audit/export', query), null)
    if (r.ok) saveBlob(r.data.name, r.data.blob)
    else setError(r.error)
  }
  return (
    <section className="surface flex flex-col gap-3 p-4" aria-labelledby="au-h">
      <div className="flex flex-wrap items-center gap-2">
        <h2 id="au-h" className="mr-auto text-xl font-semibold">Mọi thay đổi trong trường</h2>
        <Button icon="download" data-action="audit_csv" onClick={() => void exportCsv()} disabled={busy}>{busy ? 'Đang xuất…' : 'Xuất CSV'}</Button>
      </div>
      {error && <p role="alert" className="text-sm font-semibold text-danger">{error}</p>}
      <div className="flex flex-wrap items-end gap-2" role="group" aria-label="Lọc nhật ký">
        <input type="search" aria-label="Tìm theo tên người hoặc hành động" value={f.q} onChange={(e) => set({ q: e.target.value })} placeholder="Tìm tên người, hành động…" className={`${FIELD} min-w-[200px] flex-1`} />
        <select aria-label="Người làm" value={f.actor_id} onChange={(e) => set({ actor_id: e.target.value })} className={FIELD}><option value="">Mọi người</option>{people.map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}</select>
        <select aria-label="Hành động" value={f.action} onChange={(e) => set({ action: e.target.value })} className={FIELD}><option value="">Mọi hành động</option>{actions.map(([a, l]) => <option key={a} value={a}>{l}</option>)}</select>
        <label className="flex items-center gap-1.5 text-sm font-semibold text-ink-2">Từ<input type="date" value={f.from} onChange={(e) => set({ from: e.target.value })} className={FIELD} /></label>
        <label className="flex items-center gap-1.5 text-sm font-semibold text-ink-2">đến<input type="date" value={f.to} min={f.from} onChange={(e) => set({ to: e.target.value })} className={FIELD} /></label>
      </div>
      <Loaded q={feed} label="nhật ký" height="h-96">{({ pages }) => {
        const rows = pages.flatMap((p) => p.items)
        if (!rows.length) return <EmptyState icon="eye" title="Không có thay đổi khớp bộ lọc" text="Bỏ bớt bộ lọc để xem thêm." />
        const when = (e: AuditItem) => { const c = vnClock(e.at); return `${fmtDate(c.iso)} ${c.hhmm}` }
        return (
          <>
            {mobile ? (
              <ul className="space-y-2">{rows.map((e) => <li key={e.id} className="rounded-xl bg-white p-3 ring-1 ring-line"><p className="font-semibold text-ink">{e.action_label}</p><p className="text-sm text-ink">{e.actor_name ?? 'Hệ thống'}{e.requester_name ? ` · đơn của ${e.requester_name}` : ''}</p><p className="text-sm text-ink-2">{when(e)}{detail(e, nameOf) && ` · ${detail(e, nameOf)}`}</p></li>)}</ul>
            ) : (
              <div className="scroll-thin overflow-auto rounded-xl border border-line bg-white min-[1100px]:min-h-60 min-[1100px]:flex-[1_1_0]" tabIndex={0} role="region" aria-label="Bảng nhật ký">
                <table className="w-full text-left text-sm">
                  <caption className="sr-only">Nhật ký, mới nhất ở trên</caption>
                  <thead className="sticky top-0 bg-neutral-bg text-sm text-ink-2"><tr>{['Lúc', 'Người làm', 'Hành động', 'Đơn của', 'Chi tiết'].map((x) => <th key={x} scope="col" className="px-3 py-2 font-semibold">{x}</th>)}</tr></thead>
                  <tbody className="divide-y divide-divider">{rows.map((e) => (
                    <tr key={e.id} data-audit={e.action}><td className="whitespace-nowrap px-3 py-2 text-ink-2">{when(e)}</td><td className="px-3 py-2 font-semibold text-ink">{e.actor_name ?? 'Hệ thống'}</td><td className="px-3 py-2 text-ink">{e.action_label}</td><td className="px-3 py-2 text-ink">{e.requester_name}</td><td className="px-3 py-2 text-ink-2">{detail(e, nameOf)}</td></tr>))}</tbody>
                </table>
              </div>
            )}
            {feed.hasNextPage && <Button className="self-center" disabled={feed.isFetchingNextPage} onClick={() => void feed.fetchNextPage()}>{feed.isFetchingNextPage ? 'Đang tải…' : 'Xem cũ hơn'}</Button>}
          </>
        )
      }}</Loaded>
      <p className="mt-auto flex items-center gap-1.5 text-sm text-ink-2"><Icon n="lock" size={14} />Nhật ký chỉ đọc, không ai sửa hay xóa được.</p>
    </section>
  )
}
