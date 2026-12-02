import { useState } from 'react'
import { Badge, Button, Dialog, EmptyState, Skeleton } from '../ui/kit'
import { Icon } from '../ui/Icon'
import { fx, tLabel, T } from '../data/school'
import { num1 } from '../data/dates'
import { useStore } from '../state/store'

// Số dạy thay / nghỉ trong tháng là DỮ LIỆU MẪU sinh tất định theo mã giáo viên. Tiết dạy, định mức, vượt định mức lấy từ bảng phân công (ẩn danh).
const h = (id: string, m: number) => [...id].reduce((a, c) => (a * 31 + c.charCodeAt(0)) % 997, 7) % m
export const REPORT = fx.teachers.filter((t) => t.inAssignment).map((t) => {
  const sub = h(t.id, 6)
  return { t, sub, swap: h(t.id + 'x', 3), leaveDays: h(t.id + 'y', 3) === 0 ? 1 : 0, real: Math.round((t.total + sub * 0.25) * 10) / 10 }
}).map((r) => ({ ...r, overMonth: Math.max(0, Math.round((r.real - 19) * 10) / 10) }))

export function csv() {
  const head = 'Giáo viên;Tổ;Tiết dạy mỗi tuần;Định mức;Dạy thay trong tháng;Đổi tiết;Ngày nghỉ;Vượt định mức'
  const rows = REPORT.map((r) => [tLabel(r.t.id), r.t.dept ?? '', num1(r.t.total), '19', r.sub, r.swap, r.leaveDays, num1(r.t.over)].join(';'))
  return '﻿' + [head, ...rows].join('\n')
}

export function ReportView() {
  const { s } = useStore()
  const [dlg, setDlg] = useState(false)
  if (s.ui === 'loading') return <Skeleton className="h-[600px]" />
  if (s.ui === 'empty') return <EmptyState icon="chart" title="Chưa có số liệu tháng này" text="Báo cáo sẽ có sau khi có ít nhất một tiết dạy thay được chốt trong tháng." />
  const over = REPORT.filter((r) => r.t.over > 0)
  const totSub = REPORT.reduce((a, r) => a + r.sub, 0)
  const download = () => {
    const a = document.createElement('a')
    a.href = URL.createObjectURL(new Blob([csv()], { type: 'text/csv;charset=utf-8' }))
    a.download = 'bao-cao-thang-11-2026.csv'
    a.click()
    setDlg(false)
  }
  return (
    <section className="surface space-y-3 p-4" aria-label="Báo cáo tháng">
      <div className="flex flex-wrap items-center gap-2">
        <div className="mr-auto"><h2 className="text-xl font-extrabold">Báo cáo tháng 11/2026</h2><p className="text-ink-2">Dạy thay và vượt định mức 19 tiết mỗi tuần</p></div>
        <Button v="primary" icon="download" onClick={() => setDlg(true)}>Xuất báo cáo</Button>
      </div>
      <ul className="grid gap-2 sm:grid-cols-3">
        <li className="rounded-xl bg-white p-3 ring-1 ring-line"><p className="text-[13px] font-semibold text-ink-2">Tiết dạy thay trong tháng</p><p className="text-[28px] font-semibold leading-tight">{totSub}</p></li>
        <li className="rounded-xl bg-white p-3 ring-1 ring-line"><p className="text-[13px] font-semibold text-ink-2">Giáo viên vượt định mức</p><p className="text-[28px] font-semibold leading-tight">{over.length}</p><p className="text-[13px] text-ink-2">Cao nhất {num1(Math.max(...over.map((r) => r.t.over)))} tiết trên 19</p></li>
        <li className="rounded-xl bg-white p-3 ring-1 ring-line"><p className="text-[13px] font-semibold text-ink-2">Tiết dạy bù chưa xếp</p><p className="text-[28px] font-semibold leading-tight">1</p></li>
      </ul>
      <div className="max-h-[520px] overflow-auto rounded-xl border border-line bg-white">
        <table className="w-full min-w-[760px] text-left text-[14px]">
          <caption className="sr-only">Dạy thay và vượt định mức theo giáo viên</caption>
          <thead className="sticky top-0 bg-neutral-bg text-[13px] text-ink-2"><tr>{['Giáo viên', 'Tổ', 'Tiết mỗi tuần', 'Định mức', 'Dạy thay', 'Đổi tiết', 'Ngày nghỉ', 'Vượt định mức'].map((x) => <th key={x} scope="col" className="px-3 py-2">{x}</th>)}</tr></thead>
          <tbody>
            {REPORT.map((r) => (
              <tr key={r.t.id} className="border-t border-line">
                <th scope="row" className="px-3 py-2 font-semibold">{tLabel(r.t.id)}</th><td className="px-3 py-2 text-ink-2">{T.get(r.t.id)?.dept}</td>
                <td className="px-3 py-2">{num1(r.t.total)} tiết</td><td className="px-3 py-2">19 tiết</td><td className="px-3 py-2">{r.sub}</td><td className="px-3 py-2">{r.swap}</td><td className="px-3 py-2">{r.leaveDays}</td>
                <td className="px-3 py-2">{r.t.over > 0 ? <Badge tone="pending">+{num1(r.t.over)} tiết</Badge> : <span className="text-ink-3">Không</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-[13px] text-ink-2">Tiết mỗi tuần, định mức và vượt định mức lấy từ bảng phân công. Số dạy thay, đổi tiết và ngày nghỉ trong tháng là dữ liệu mẫu để xem bố cục.</p>
      {dlg && (
        <Dialog title="Xuất báo cáo tháng 11/2026" onClose={() => setDlg(false)} actions={<><Button onClick={() => setDlg(false)}>Hủy</Button><Button v="primary" icon="download" onClick={download}>Tải về</Button></>}>
          <p>Tệp gồm {REPORT.length} giáo viên, mở được bằng Excel. Bản thử tải về dạng CSV.</p>
          <label className="mt-3 flex min-h-11 items-center gap-2"><input type="checkbox" defaultChecked /> Chỉ giáo viên có dạy thay hoặc vượt định mức</label>
          <Icon n="file" className="hidden" />
        </Dialog>
      )}
    </section>
  )
}
