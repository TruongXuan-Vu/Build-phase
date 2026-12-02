import { useState } from 'react'
import { useApi } from '../api/queries.ts'
import type { WorkloadRow } from '../api/types.ts'
import { saveBlob, toCsv } from '../data/csv'
import { fmtDate } from '../data/dates'
import { useNow } from '../state/school'
import { Badge, Button, EmptyState } from '../ui/kit'
import { Loaded } from '../ui/Query'

const HEAD = ['Giáo viên', 'Tổ', 'Tiết theo thời khóa biểu mỗi tuần', 'Định mức mỗi tuần', 'Đã dạy thay', 'Sắp dạy thay', 'Vượt định mức'] as const
const over = (r: WorkloadRow) => Math.max(0, (r.timetable_periods_per_week ?? 0) - (r.standard_periods_per_week ?? Infinity))
const SELECT = 'min-h-11 rounded-xl border border-line bg-white px-3 text-sm font-semibold'

const Stat = ({ label, value, hint }: { label: string; value: number; hint?: string }) => (
  <li className="rounded-xl bg-white p-3 ring-1 ring-line"><p className="text-[13px] font-semibold text-ink-2">{label}</p><p className="text-[28px] font-semibold leading-tight">{value}</p>{hint && <p className="text-[13px] text-ink-2">{hint}</p>}</li>
)

export function ReportPage({ mobile }: { mobile?: boolean }) {
  const { iso } = useNow()
  const thisYear = Number(iso.slice(0, 4))
  const [year, setYear] = useState(thisYear)
  const [dept, setDept] = useState('')
  const q = useApi('/api/v1/stats/substitutes', { query: { year } })
  return (
    <section className="surface flex flex-col gap-3 p-4" aria-label="Báo cáo dạy thay">
      <Loaded q={q} label="báo cáo" height="h-[600px]">{(data) => {
        const depts = [...new Set(data.rows.flatMap((r) => r.department ?? []))].sort((a, b) => a.localeCompare(b, 'vi'))
        const rows = data.rows.filter((r) => !dept || r.department === dept).sort((a, b) => b.substitute_done + b.substitute_pending - a.substitute_done - a.substitute_pending || a.name.localeCompare(b.name, 'vi'))
        const sum = (f: (r: WorkloadRow) => number) => rows.reduce((n, r) => n + f(r), 0)
        const line = (r: WorkloadRow) => [r.name, r.department ?? '', r.timetable_periods_per_week ?? '', r.standard_periods_per_week ?? '', r.substitute_done, r.substitute_pending, over(r)]
        const exportCsv = () => saveBlob(`bao-cao-day-thay-${data.year_from}-${data.year_to}.csv`, new Blob([toCsv([[...HEAD], ...rows.map(line)])], { type: 'text/csv;charset=utf-8' }))
        return (
          <>
            <div className="flex flex-wrap items-center gap-2">
              <div className="mr-auto"><h2 className="text-xl font-extrabold">Dạy thay và định mức</h2><p className="text-ink-2">Từ {fmtDate(data.year_from)} đến {fmtDate(data.year_to)}</p></div>
              <select aria-label="Chọn năm" className={SELECT} value={year} onChange={(e) => setYear(Number(e.target.value))}>{[thisYear, thisYear - 1].map((y) => <option key={y} value={y}>{y === thisYear ? 'Năm học này' : 'Năm học trước'}</option>)}</select>
              <select aria-label="Chọn tổ" className={SELECT} value={dept} onChange={(e) => setDept(e.target.value)}><option value="">Mọi tổ</option>{depts.map((d) => <option key={d}>{d}</option>)}</select>
              <Button v="primary" icon="download" data-action="report_csv" disabled={!rows.length} onClick={exportCsv}>Xuất CSV</Button>
            </div>
            {!rows.length ? <EmptyState icon="chart" title="Chưa có số liệu" text="Báo cáo sẽ có khi trường có giáo viên trong thời khóa biểu." /> : (
              <>
                <ul className="grid gap-2 sm:grid-cols-3">
                  <Stat label="Tiết đã dạy thay" value={sum((r) => r.substitute_done)} />
                  <Stat label="Tiết sắp dạy thay" value={sum((r) => r.substitute_pending)} />
                  <Stat label="Giáo viên vượt định mức" value={rows.filter((r) => over(r) > 0).length} hint="So thời khóa biểu với định mức mỗi tuần" />
                </ul>
                {mobile ? (
                  <ul className="space-y-2">
                    {rows.map((r) => <li key={r.teacher_id} className="rounded-xl bg-white p-3 ring-1 ring-line"><p className="font-semibold text-ink">{r.name}<span className="ml-2 text-[13px] font-medium text-ink-2">{r.department}</span></p><p className="text-[14px] text-ink-2">{r.timetable_periods_per_week}/{r.standard_periods_per_week} tiết mỗi tuần · dạy thay {r.substitute_done} · sắp dạy {r.substitute_pending}</p>{over(r) > 0 && <Badge tone="pending">Vượt {over(r)} tiết</Badge>}</li>)}
                  </ul>
                ) : (
                  <div className="scroll-thin min-h-60 flex-[1_1_0] overflow-auto rounded-xl border border-line bg-white" tabIndex={0} role="region" aria-label="Bảng dạy thay theo giáo viên">
                    <table className="w-full min-w-[760px] text-left text-[14px]">
                      <caption className="sr-only">Dạy thay và định mức theo giáo viên</caption>
                      <thead className="sticky top-0 bg-neutral-bg text-[13px] text-ink-2"><tr>{['Giáo viên', 'Tổ', 'Tiết mỗi tuần', 'Định mức', 'Đã dạy thay', 'Sắp dạy thay', 'Vượt định mức'].map((x) => <th key={x} scope="col" className="px-3 py-2">{x}</th>)}</tr></thead>
                      <tbody>
                        {rows.map((r) => (
                          <tr key={r.teacher_id} className="border-t border-line">
                            <th scope="row" className="px-3 py-2 font-semibold">{r.name}</th><td className="px-3 py-2 text-ink-2">{r.department}</td><td className="px-3 py-2">{r.timetable_periods_per_week}</td><td className="px-3 py-2">{r.standard_periods_per_week}</td><td className="px-3 py-2">{r.substitute_done}</td><td className="px-3 py-2">{r.substitute_pending}</td>
                            <td className="px-3 py-2">{over(r) > 0 ? <Badge tone="pending">+{over(r)} tiết</Badge> : <span className="text-ink-2">Không</span>}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </>
            )}
          </>
        )
      }}</Loaded>
    </section>
  )
}
