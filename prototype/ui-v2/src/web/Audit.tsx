import { useMemo, useState } from 'react'
import { Icon } from '../ui/Icon'
import { Button, EmptyState, Skeleton } from '../ui/kit'
import { ABSENT, COVER_REQ, HEAD, STAFF, TODAY_ABSENT, TODAY_COMMITTED, TODAY_PKG } from '../data/scenario'
import { tLabel } from '../data/school'
import { periodLabel } from '../data/dates'
import { coverOpen, leaveDate, pkg, useStore, type State } from '../state/store'

/** Một dòng nhật ký: ai làm gì, lúc nào, với cái gì. Backend ghi mọi thao tác đổi dữ liệu; trang này chỉ đọc. */
interface Entry { day: string; time: string; who: string; action: string; object: string; detail: string }

const TODAY = '02/12/2026'
function entries(s: State): Entry[] {
  const L = s.leave, vice = STAFF.vice.name, head = tLabel(HEAD), me = tLabel(ABSENT)
  const out: Entry[] = []
  const add = (time: string, who: string, action: string, object: string, detail = '', day = TODAY) => out.push({ day, time, who, action, object, detail })
  // Ca hôm nay
  add('06:40', tLabel(TODAY_ABSENT), 'Gửi đơn', `Đơn nghỉ ốm ${TODAY}`, `${TODAY_PKG.length} tiết`)
  add('06:52', vice, 'Duyệt', `Đơn nghỉ ốm của ${tLabel(TODAY_ABSENT)}`, `${TODAY_COMMITTED.size}/${TODAY_PKG.length} tiết đã có người`)
  for (const p of TODAY_PKG) {
    if (s.picks[p.key]) add('07:30', head, 'Phân công', `Lớp ${p.cell.class} · ${periodLabel(p.cell.period)} hôm nay`, s.picks[p.key] === 'tuhoc' ? 'Tiết đã qua: ghi nhận lớp tự học, cần dạy bù' : `${tLabel(s.picks[p.key])} dạy thay (gấp)`)
    if (s.noshow[p.key]) add('07:05', head, 'Báo người thay vắng', `Lớp ${p.cell.class} · ${periodLabel(p.cell.period)} hôm nay`, 'Tiết quay lại "Tiết cần người"')
  }
  // Nhờ dạy thay ngày mai
  const cw = `Lớp ${COVER_REQ.cell.class} · ${periodLabel(COVER_REQ.cell.period)} 03/12/2026`
  add('08:10', head, 'Phân công', cw, `Phân công ${me}`)
  if (s.cover.reply === 'accepted' || s.cover.reply === 'exempt') add('08:40', me, 'Xác nhận dạy thay', cw)
  if (s.cover.reply === 'declined') add('08:40', me, 'Từ chối phân công', cw, s.cover.reason)
  if (s.cover.reply === 'exempt') add('09:00', me, 'Xin miễn', cw, s.cover.reason)
  if (coverOpen(s) && s.asks.coverReq) add('09:05', head, 'Phân công', cw, `Phân công ${tLabel(s.asks.coverReq)}`)
  // Đơn tuần sau
  const lo = `Đơn ${L.type.toLowerCase()} ${leaveDate(s)} của ${me}`
  if (L.phase === 'submitted' || L.phase === 'committed' || L.withdrawn) add('09:12', me, 'Gửi đơn', lo, `${pkg(s).length} tiết`)
  if (L.returned) add('09:40', vice, 'Trả lại cho tổ trưởng', lo, L.returned)
  if (L.phase === 'committed') add('09:50', STAFF[L.approver].name, 'Duyệt', lo, L.held.length ? `Duyệt ${pkg(s).length - L.held.length} tiết, giữ ${L.held.length} tiết chờ tổ trưởng` : 'Duyệt cả gói')
  if (L.cert) add('10:02', me, 'Nộp giấy khám', lo)
  if (L.cancelReq) add('10:15', me, 'Xin hủy nghỉ', lo)
  if (L.withdrawn) add('10:20', me, 'Rút đơn', lo)
  // Dữ liệu trường
  if (s.imp.phase === 'applied') add('15:30', STAFF.admin.name, 'Nạp thời khóa biểu', 'Thời khóa biểu học kỳ I', 'Hiệu lực từ 07/12/2026', '01/12/2026')
  if (s.dataChange === 'applied') add('10:30', STAFF.admin.name, 'Sửa dữ liệu qua trợ lý', 'Phân công chuyên môn', 'Đổi giáo viên dạy một lớp từ 14/12/2026')
  // Dữ liệu mẫu cũ hơn
  add('16:05', head, 'Phân công', 'Lớp 8C · Tiết 1 hôm nay', 'Dữ liệu mẫu', '01/12/2026')
  add('08:20', vice, 'Duyệt', 'Đơn nghỉ việc riêng 25/11/2026', 'Dữ liệu mẫu', '24/11/2026')
  const key = (e: Entry) => e.day.split('/').reverse().join('') + e.time
  return out.sort((a, b) => key(b).localeCompare(key(a)))
}

const csvCell = (v: string) => `"${v.replace(/"/g, '""')}"`

/** Nhật ký thay đổi toàn trường (một cơ sở): lọc theo người, hành động, ngày; xuất CSV. */
export function AuditView() {
  const { s } = useStore()
  const all = useMemo(() => entries(s), [s])
  const [who, setWho] = useState(''), [act, setAct] = useState(''), [day, setDay] = useState(''), [q, setQ] = useState('')
  const rows = all.filter((e) => (!who || e.who === who) && (!act || e.action === act) && (!day || e.day === day) && (!q || `${e.object} ${e.detail}`.toLowerCase().includes(q.toLowerCase())))
  const uniq = (k: keyof Entry) => [...new Set(all.map((e) => e[k]))]
  const exportCsv = () => {
    const text = '﻿' + [['Ngày', 'Giờ', 'Người làm', 'Hành động', 'Đối tượng', 'Chi tiết'], ...rows.map((e) => [e.day, e.time, e.who, e.action, e.object, e.detail])].map((r) => r.map(csvCell).join(',')).join('\n')
    const a = document.createElement('a')
    a.href = URL.createObjectURL(new Blob([text], { type: 'text/csv;charset=utf-8' }))
    a.download = `nhat-ky-${day ? day.replace(/\//g, '-') : 'tat-ca'}.csv`
    a.click()
    URL.revokeObjectURL(a.href)
  }
  if (s.ui === 'loading') return <Skeleton className="h-96" />
  const sel = 'min-h-11 rounded-xl border border-line bg-white px-3 text-[14px] text-ink'
  return (
    <section className="surface flex flex-col gap-3 p-4" aria-labelledby="au-h">
      <div className="flex flex-wrap items-center gap-2">
        <h2 id="au-h" className="mr-auto text-lg font-semibold">Mọi thay đổi trong trường · {rows.length} dòng</h2>
        <Button v="secondary" icon="download" onClick={exportCsv} disabled={!rows.length}>Xuất CSV</Button>
      </div>
      <div className="flex flex-wrap gap-2" role="group" aria-label="Lọc nhật ký">
        <label className="sr-only" htmlFor="au-q">Tìm theo đối tượng</label>
        <input id="au-q" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Tìm lớp, đơn, tên…" className={`${sel} min-w-[200px] flex-1`} />
        <label className="sr-only" htmlFor="au-w">Người làm</label>
        <select id="au-w" value={who} onChange={(e) => setWho(e.target.value)} className={sel}><option value="">Mọi người</option>{uniq('who').map((x) => <option key={x}>{x}</option>)}</select>
        <label className="sr-only" htmlFor="au-a">Hành động</label>
        <select id="au-a" value={act} onChange={(e) => setAct(e.target.value)} className={sel}><option value="">Mọi hành động</option>{uniq('action').map((x) => <option key={x}>{x}</option>)}</select>
        <label className="sr-only" htmlFor="au-d">Ngày</label>
        <select id="au-d" value={day} onChange={(e) => setDay(e.target.value)} className={sel}><option value="">Mọi ngày</option>{uniq('day').map((x) => <option key={x}>{x}</option>)}</select>
      </div>
      {s.ui === 'empty' || !rows.length ? <EmptyState icon="eye" title="Không có thay đổi khớp bộ lọc" text="Bỏ bớt bộ lọc để xem thêm." /> : (
        <div className="overflow-x-auto rounded-xl border border-line bg-white">
          <table className="w-full text-left text-[14px]">
            <thead className="bg-neutral-bg text-[13px] text-ink-2"><tr><th className="px-3 py-2 font-semibold">Lúc</th><th className="px-3 py-2 font-semibold">Người làm</th><th className="px-3 py-2 font-semibold">Hành động</th><th className="px-3 py-2 font-semibold">Đối tượng</th><th className="px-3 py-2 font-semibold">Chi tiết</th></tr></thead>
            <tbody className="divide-y divide-divider">{rows.map((e, i) => (
              <tr key={i}><td className="whitespace-nowrap px-3 py-2 text-ink-2">{e.day === TODAY ? 'Hôm nay' : e.day} {e.time}</td><td className="px-3 py-2 font-semibold text-ink">{e.who}</td><td className="px-3 py-2 text-ink">{e.action}</td><td className="px-3 py-2 text-ink">{e.object}</td><td className="px-3 py-2 text-ink-2">{e.detail}</td></tr>))}</tbody>
          </table>
        </div>
      )}
      <p className="mt-auto flex items-center gap-1.5 text-[13px] text-ink-2"><Icon n="lock" size={14} />Nhật ký chỉ đọc, không ai sửa hay xóa được. Hiệu trưởng, Phó hiệu trưởng và quản trị dữ liệu xem được.</p>
    </section>
  )
}
