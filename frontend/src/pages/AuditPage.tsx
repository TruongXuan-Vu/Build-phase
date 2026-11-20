import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { BTN, CHIP, FIELD as FIELD_BASE } from '../cards/styles.ts'
import { caseStateLabel, dateTimeLabel, initials } from '../cards/format.ts'
import { ApiError, api } from '../lib/api.ts'
import { SidebarThreads } from '../components/ThreadList.tsx'
import type { AuditFeedEntry, AuditFeedQuery } from '../types/api.ts'

/** Lọc nhanh theo tiền tố mã hành động (GET /audit `action`). */
const FILTERS: { label: string; action: string }[] = [
  { label: 'Tất cả', action: '' },
  { label: 'Duyệt', action: 'case.approve' },
  { label: 'Từ chối', action: 'case.reject' },
  { label: 'Bố trí', action: 'case.assign' },
  { label: 'Xin miễn', action: 'case.request_exemption' },
  { label: 'Ủy quyền', action: 'delegation.' },
]

const FIELD = `${FIELD_BASE} mt-1 text-foreground`

function detailRows(e: AuditFeedEntry): { k: string; v: string }[] {
  const d = e.tool_result ?? {}
  const rows: { k: string; v: string }[] = []
  if (typeof d.from === 'string' && typeof d.to === 'string') {
    // Mã trạng thái không bao giờ hiện ra: chỉ in khi có nhãn tiếng Việt cho cả hai đầu.
    const from = caseStateLabel(d.from)
    const to = caseStateLabel(d.to)
    if (from && to) rows.push({ k: 'Trạng thái', v: `${from} → ${to}` })
  }
  if (typeof d.note === 'string' && d.note) rows.push({ k: 'Ghi chú', v: d.note })
  if (typeof d.reason === 'string' && d.reason) rows.push({ k: 'Lý do', v: d.reason })
  if (typeof d.acting_for === 'string') rows.push({ k: 'Theo ủy quyền của', v: d.acting_for })
  if (Array.isArray(d.periods)) rows.push({ k: 'Số tiết', v: String(d.periods.length) })
  return rows
}

function csv(rows: AuditFeedEntry[]): string {
  const q = (s: string | null | undefined) => `"${(s ?? '').replace(/"/g, '""')}"`
  const head = ['Thời điểm', 'Người thực hiện', 'Hành động', 'Ca', 'Người xin nghỉ']
  return [head.map(q).join(','), ...rows.map((r) => [r.at, r.actor_name, r.action_label, r.case_id, r.requester_name].map(q).join(','))].join(
    '\n',
  )
}

/**
 * Nhật ký thay đổi toàn trường (T-039, API T-044): chỉ ghi thêm. Hiệu trưởng và quản trị thấy cả trường; BGH thấy ca
 * của cơ sở được ủy quyền và thao tác của chính mình. Lọc theo mã ca, người, hành động, ngày; mới nhất trước.
 */
export default function AuditPage() {
  const [params, setParams] = useSearchParams()
  const [q, setQ] = useState('')
  const [action, setAction] = useState('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [rows, setRows] = useState<AuditFeedEntry[] | null>(null)
  const [next, setNext] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [selected, setSelected] = useState<AuditFeedEntry | null>(null)
  const detailRef = useRef<HTMLElement>(null)
  const caseId = params.get('case_id') ?? ''

  const query = useCallback(
    (before?: number): AuditFeedQuery => ({
      q: q.trim() || undefined,
      action: action || undefined,
      from: from || undefined,
      to: to || undefined,
      case_id: caseId || undefined,
      before_id: before,
      limit: 50,
    }),
    [q, action, from, to, caseId],
  )

  const load = useCallback(
    async (before?: number) => {
      try {
        const page = await api.auditFeed(query(before))
        setRows((old) => (before && old ? [...old, ...page.items] : page.items))
        setNext(page.next_before_id)
        setError(null)
      } catch (err) {
        setError(err instanceof ApiError ? err.message : 'Không tải được nhật ký')
        if (!before) setRows([])
      }
    },
    [query],
  )

  useEffect(() => {
    const t = setTimeout(() => void load(), 250) // gõ tìm kiếm thì chờ một nhịp rồi mới gọi
    return () => clearTimeout(t)
  }, [load])

  function select(r: AuditFeedEntry) {
    setSelected(r)
    // Điện thoại và máy tính bảng: chi tiết nằm dưới danh sách, nên cuộn tới đó để người dùng thấy bấm có tác dụng.
    if (typeof window.matchMedia === 'function' && !window.matchMedia('(min-width: 1024px)').matches) {
      requestAnimationFrame(() => detailRef.current?.scrollIntoView?.({ block: 'start' }))
    }
  }

  function exportCsv() {
    if (!rows?.length) return
    const url = URL.createObjectURL(new Blob(['﻿' + csv(rows)], { type: 'text/csv;charset=utf-8' }))
    const a = document.createElement('a')
    a.href = url
    a.download = 'nhat-ky.csv'
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
      <SidebarThreads />
      <section aria-label="Nhật ký thay đổi" className="flex min-w-0 flex-1 flex-col">
        <header className="flex flex-col gap-3 border-b border-border px-4 py-4 sm:px-6">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h1 className="m-0 text-xl font-semibold leading-7">Nhật ký thay đổi</h1>
              <p className="m-0 text-sm text-muted-foreground">Ai làm gì, lúc nào. Chỉ ghi thêm, không sửa hay xóa được.</p>
            </div>
            <button type="button" className={BTN.secondary} onClick={exportCsv} disabled={!rows?.length}>
              Xuất CSV
            </button>
          </div>
          <div className="flex flex-wrap items-end gap-2">
            <label className="flex min-w-48 flex-1 flex-col text-xs text-muted-foreground">
              Tìm theo mã ca hoặc người
              <input className={FIELD} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Mã ca, người thực hiện…" />
            </label>
            <label className="flex flex-col text-xs text-muted-foreground">
              Từ ngày
              <input type="date" className={FIELD} value={from} onChange={(e) => setFrom(e.target.value)} />
            </label>
            <label className="flex flex-col text-xs text-muted-foreground">
              Đến ngày
              <input type="date" className={FIELD} value={to} min={from || undefined} onChange={(e) => setTo(e.target.value)} />
            </label>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {FILTERS.map((f) => (
              <button
                key={f.label}
                type="button"
                aria-pressed={action === f.action}
                onClick={() => setAction(f.action)}
                className={`${CHIP} ${
                  action === f.action ? 'border-foreground bg-foreground text-primary-foreground' : 'border-border bg-card hover:bg-accent'
                }`}
              >
                {f.label}
              </button>
            ))}
            {caseId && (
              <button type="button" className={`${CHIP} border-border bg-muted`} onClick={() => setParams({})}>
                Chỉ ca {caseId.slice(0, 8)} · bỏ lọc
              </button>
            )}
          </div>
        </header>
        <div className="flex-1 px-4 py-4 sm:px-6">
          {error && (
            <div role="alert" className="mb-3 flex flex-wrap items-center gap-3 rounded-md border border-destructive/40 bg-destructive/5 p-3">
              <span className="min-w-0 flex-1 text-destructive-text">{error}</span>
              <button type="button" className={BTN.secondary} onClick={() => void load()}>
                Thử lại
              </button>
            </div>
          )}
          {rows === null && (
            <p role="status" className="text-muted-foreground">
              Đang tải nhật ký…
            </p>
          )}
          {rows?.length === 0 && !error && (
            <div className="py-10 text-center">
              <h2 className="m-0 text-base font-semibold">Không có sự kiện khớp bộ lọc</h2>
              <p className="text-muted-foreground">Thử bỏ bớt bộ lọc hoặc tìm theo mã ca khác.</p>
            </div>
          )}
          {rows && rows.length > 0 && (
            <>
              <ul aria-label="Các sự kiện" className="m-0 flex list-none flex-col gap-2 p-0 md:hidden">
                {rows.map((r) => (
                  <li key={r.id}>
                    <button
                      type="button"
                      aria-pressed={selected?.id === r.id}
                      onClick={() => select(r)}
                      className={`flex min-h-11 w-full flex-col gap-0.5 rounded-lg border border-border px-3 py-2.5 text-left ${selected?.id === r.id ? 'bg-secondary' : 'bg-card'}`}
                    >
                      <span className="font-medium">{r.action_label}</span>
                      <span className="text-sm text-muted-foreground">
                        {r.actor_name ?? 'Hệ thống'}
                        {r.requester_name && r.requester_name !== r.actor_name ? ` · đơn của ${r.requester_name}` : ''}
                      </span>
                      <span className="text-xs text-muted-foreground">{dateTimeLabel(r.at)}</span>
                    </button>
                  </li>
                ))}
              </ul>
              <div className="hidden overflow-hidden rounded-lg border border-border bg-card shadow-xs md:block">
              <table className="w-full border-collapse text-left">
                <caption className="sr-only">Nhật ký thay đổi, mới nhất trước</caption>
                <thead>
                  <tr className="bg-muted text-xs text-muted-foreground">
                    <th scope="col" className="px-3 py-2.5 font-medium">Thời điểm</th>
                    <th scope="col" className="px-3 py-2.5 font-medium">Người thực hiện</th>
                    <th scope="col" className="px-3 py-2.5 font-medium">Hành động</th>
                    <th scope="col" className="px-3 py-2.5 font-medium">Ca</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r) => (
                    <tr
                      key={r.id}
                      onClick={() => select(r)}
                      className={`cursor-pointer border-t border-border transition-colors hover:bg-muted ${selected?.id === r.id ? 'bg-secondary' : ''}`}
                    >
                      <td className="px-3 py-2.5 whitespace-nowrap text-muted-foreground">{dateTimeLabel(r.at)}</td>
                      <td className="px-3 py-2.5">
                        <span className="inline-flex items-center gap-2">
                          <span aria-hidden="true" className="inline-flex h-6 w-6 items-center justify-center rounded-md bg-secondary text-[10px] font-semibold">
                            {initials(r.actor_name ?? '?')}
                          </span>
                          {r.actor_name ?? 'Hệ thống'}
                        </span>
                      </td>
                      <td className="px-3 py-2.5">
                        {/* Nút thật để đến được bằng Tab và mở chi tiết bằng Enter/Space; cả hàng vẫn bấm chuột được. */}
                        <button
                          type="button"
                          aria-pressed={selected?.id === r.id}
                          onClick={(e) => {
                            e.stopPropagation()
                            select(r)
                          }}
                          className="rounded text-left underline-offset-2 hover:underline"
                        >
                          {r.action_label}
                        </button>
                      </td>
                      <td className="px-3 py-2.5">
                        {r.case_id ? <span className="rounded border border-border bg-muted px-1.5 font-mono text-xs">{r.case_id.slice(0, 8)}</span> : '—'}
                        {r.requester_name && r.requester_name !== r.actor_name && (
                          <span className="ml-2 text-xs text-muted-foreground">{r.requester_name}</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              </div>
            </>
          )}
          {next !== null && (
            <button type="button" className={`${BTN.secondary} mt-4`} onClick={() => void load(next)}>
              Tải thêm
            </button>
          )}
        </div>
      </section>
      <aside ref={detailRef} aria-labelledby="ev-h" className="border-t border-border bg-card px-5 py-5 lg:w-80 lg:flex-none lg:border-t-0 lg:border-l">
        {selected ? (
          <>
            <p className="m-0 text-xs text-muted-foreground">{dateTimeLabel(selected.at)}</p>
            <h2 id="ev-h" className="m-0 mt-1 text-base font-semibold">
              {selected.action_label}
            </h2>
            {selected.case_id && (
              <p className="m-0 text-sm text-muted-foreground">
                Ca <span className="font-mono">{selected.case_id.slice(0, 8)}</span>
                {selected.requester_name ? ` · ${selected.requester_name}` : ''}
              </p>
            )}
            <dl className="m-0 mt-4 flex flex-col gap-2">
              <div>
                <dt className="text-xs text-muted-foreground">Người thực hiện</dt>
                <dd className="m-0">{selected.actor_name ?? 'Hệ thống'}</dd>
              </div>
              {detailRows(selected).map((r) => (
                <div key={r.k}>
                  <dt className="text-xs text-muted-foreground">{r.k}</dt>
                  <dd className="m-0">{r.v}</dd>
                </div>
              ))}
            </dl>
            {selected.case_id && (
              <div className="mt-5 flex flex-col gap-2">
                <button type="button" className={BTN.secondary} onClick={() => setParams({ case_id: selected.case_id! })}>
                  Chỉ xem ca này
                </button>
                <Link to={`/?t=${encodeURIComponent(`case:${selected.case_id}`)}`} className="inline-flex min-h-11 items-center text-sm text-foreground md:min-h-0">
                  Mở luồng của ca
                </Link>
              </div>
            )}
          </>
        ) : (
          <>
            <h2 id="ev-h" className="m-0 text-xs font-medium text-muted-foreground">
              Chi tiết
            </h2>
            <p className="m-0 mt-1 text-sm text-muted-foreground">Chọn một sự kiện để xem chi tiết.</p>
          </>
        )}
      </aside>
    </div>
  )
}
