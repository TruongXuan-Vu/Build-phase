import { useEffect, useState } from 'react'
import { ApiError, api } from '../lib/api.ts'
import type { Case } from '../types/api.ts'

/** Danh sách ca từ GET /cases (backend đã lọc theo tenant, vai trò và tổ). Placeholder để kiểm tra nối API. */
export default function CaseList({ state }: { state?: string }) {
  const [cases, setCases] = useState<Case[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    api
      .listCases(state ? { state } : {})
      .then((rows) => {
        if (!cancelled) setCases(rows)
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof ApiError ? err.message : 'Không tải được danh sách ca')
      })
    return () => {
      cancelled = true
    }
  }, [state])

  if (error) return <p role="alert" className="text-red-600">{error}</p>
  if (cases === null) return <p className="text-slate-500">Đang tải...</p>
  if (cases.length === 0) return <p className="text-slate-500">Chưa có ca nào.</p>
  return (
    <ul className="divide-y divide-slate-200 rounded border border-slate-200 bg-white">
      {cases.map((c) => (
        <li key={c.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-3 py-2 text-sm">
          <span className="font-mono text-xs text-slate-500">{c.id.slice(0, 8)}</span>
          <span>
            {c.date_from} → {c.date_to} ({c.working_days} ngày)
          </span>
          <span className="rounded bg-slate-100 px-2 py-0.5">{c.state}</span>
          <span className="text-slate-500">v{c.version}</span>
        </li>
      ))}
    </ul>
  )
}
