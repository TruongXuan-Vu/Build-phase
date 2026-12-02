import { isBGH } from '../data/types'
import { Badge, Banner, EmptyState, Skeleton, type Tone } from '../ui/kit'
import { Icon } from '../ui/Icon'
import { useState } from 'react'
import { leaveDate, leaveScope, pkg, useStore } from '../state/store'
import { exceptionKeys } from '../state/derive'
import { ABSENT, COVER_REQ, PAST_LEAVES, STAFF, TODAY_ABSENT, TODAY_PKG } from '../data/scenario'
import { tLabel } from '../data/school'
import { DAY_NAMES, dateOf, fmt, periodLabel } from '../data/dates'

export interface Item { id: string; title: string; sub: string; bucket: 'need' | 'wait' | 'done'; tone: Tone; status: string; when: string; month: string; conflict?: boolean; timeline: [string, string][] }
type T2 = [string, string]
export function inboxItems(s: ReturnType<typeof useStore>['s']): Item[] {
  const L = s.leave, p = L.phase
  const items: Item[] = []
  const n = pkg(s).length
  const title = `Đơn ${L.type.toLowerCase()} · ${tLabel(ABSENT)} · ${leaveDate(s)}`
  if (p !== 'idle' && p !== 'drafting') {
    const need = (isBGH(s.role) && ((p === 'submitted' && !L.returned) || L.cancelReq)) || (s.role === 'teacher' && p === 'draft')
      || (s.role === 'head' && ((p === 'submitted' && (!!L.returned || exceptionKeys(s).length > 0)) || (p === 'committed' && L.held.length > 0)))
    const status = p === 'draft' ? 'Bản nháp'
      : L.cancelReq ? (isBGH(s.role) ? 'Xin hủy nghỉ, chờ bạn' : 'Đang xin hủy nghỉ')
      : p === 'committed' ? (L.held.length ? `Đã duyệt, ${L.held.length} tiết chờ tổ trưởng` : 'Đã duyệt')
      : L.returned ? (s.role === 'teacher' ? 'Đang được bố trí lại' : s.role === 'head' ? 'Trả lại cho bạn sửa' : 'Đã trả cho tổ trưởng')
      : isBGH(s.role) ? 'Chờ bạn duyệt' : `Chờ Ban Giám hiệu duyệt`
    items.push({
      id: 'leave', title, sub: s.role === 'teacher' ? `${n} tiết · ${leaveScope(s)}` : `${n} tiết · gói có sẵn phương án`, month: '12/2026',
      bucket: p === 'committed' && !need && !L.cancelReq ? 'done' : need ? 'need' : 'wait', tone: p === 'committed' && !L.cancelReq ? 'committed' : need ? 'pending' : 'neutral', status, when: '09:12',
      timeline: [['09:05', `${tLabel(ABSENT)} nói với trợ lý xin nghỉ`], ['09:06', s.role === 'teacher' ? 'Trợ lý soạn đơn' : `Trợ lý soạn đơn và ${n} phương án`],
        ...(p !== 'draft' ? [['09:12', 'Đơn đã gửi'] as T2] : []),
        ...(L.returned && s.role !== 'teacher' ? [['09:40', `Ban Giám hiệu trả gói cho tổ trưởng: “${L.returned}”`] as T2] : []),
        ...(L.cert ? [['10:02', 'Giáo viên nộp giấy khám'] as T2] : []),
        ...(p === 'committed' ? [['08:35', L.held.length ? `${STAFF[L.approver].name} duyệt ${n - L.held.length} tiết, giữ ${L.held.length} tiết chờ tổ trưởng` : `${STAFF[L.approver].name} duyệt cả gói`] as T2] : []),
        ...(L.cancelReq ? [['10:15', 'Giáo viên xin hủy nghỉ'] as T2] : [])],
    })
  }
  if (L.withdrawn) items.push({ id: 'withdrawn', title, sub: `${n} tiết · không còn cần bố trí`, month: '12/2026', bucket: 'done', tone: 'neutral', status: 'Đã rút / đã hủy', when: '10:20', timeline: [['10:20', 'Đơn đã rút; tổ trưởng và người dạy thay đã được báo']] })
  const open = TODAY_PKG[TODAY_PKG.length - 1]
  if (s.role !== 'teacher') items.push({ id: 'today', title: `Tiết chưa có người · lớp ${open.cell.class} · ${periodLabel(open.cell.period)} hôm nay`, sub: `${tLabel(TODAY_ABSENT)} nghỉ ốm`, bucket: s.picks[open.key] ? 'done' : s.role === 'head' ? 'need' : 'wait', tone: s.picks[open.key] ? 'committed' : 'pending', status: s.picks[open.key] ? `Đã phân công: ${tLabel(s.picks[open.key])}` : 'Chưa có người', when: '07:10', month: '12/2026', conflict: s.ui === 'conflict', timeline: [['07:10', 'Trợ lý báo tiết còn thiếu người'], ['07:12', 'Trợ lý đã nhắc tổ trưởng'], ...(s.picks[open.key] ? [['07:30', `Tổ trưởng phân công ${tLabel(s.picks[open.key])}`] as [string, string]] : [])] })
  const cr = COVER_REQ, cw = `lớp ${cr.cell.class} · ${periodLabel(cr.cell.period)} ${DAY_NAMES[cr.day]} ${fmt(dateOf(0, cr.day))}`, rep = s.cover.reply
  if (s.role === 'teacher' || s.role === 'head') {
    const mine = s.role === 'teacher'
    const ask = s.asks.coverReq
    items.push({ id: 'coverReq', title: mine ? `Được phân công dạy thay ${cw}` : `Phân công ${tLabel(ABSENT)} dạy thay ${cw}`, sub: `Thay cho ${tLabel(cr.from)}`, month: '12/2026',
      bucket: rep === 'pending' ? (mine ? 'need' : 'wait') : (rep === 'declined' || rep === 'exempt') && !mine ? (ask ? 'wait' : 'need') : rep === 'exempt' ? 'wait' : 'done', tone: rep === 'accepted' ? 'committed' : 'pending',
      status: rep === 'accepted' ? (mine ? 'Bạn đã xác nhận' : 'Đã xác nhận') : rep === 'exempt' ? (mine ? 'Bạn đã xin miễn' : ask ? `Xin miễn; đã phân công ${tLabel(ask)}` : 'Xin miễn, cần người khác') : rep === 'declined' ? (mine ? 'Bạn đã từ chối' : ask ? `Đã phân công ${tLabel(ask)}, chờ xác nhận` : 'Từ chối, cần người khác') : mine ? 'Chờ bạn xác nhận' : `Chờ ${tLabel(ABSENT)} xác nhận`, when: '08:10',
      timeline: [['08:05', `${tLabel(cr.from)} báo nghỉ`], ['08:10', `Tổ trưởng phân công ${tLabel(ABSENT)}`], ...(rep !== 'pending' ? [['08:40', rep === 'accepted' ? `${tLabel(ABSENT)} xác nhận dạy thay` : rep === 'exempt' ? `${tLabel(ABSENT)} xác nhận, sau đó xin miễn${mine ? '' : ': ' + (s.cover.reason || 'Việc gia đình đột xuất')}` : `${tLabel(ABSENT)} từ chối${mine ? '' : ': ' + (s.cover.reason || 'Việc gia đình đột xuất')}`] as [string, string]] : [])] })
  }
  if (s.role !== 'teacher') items.push({ id: 'cover', title: 'Phân công dạy thay lớp 8C · Tiết 1 hôm nay', sub: 'Đã báo giáo viên được phân công', bucket: 'done', tone: 'neutral', status: 'Đã phân công (gấp)', when: '06:50', month: '12/2026', timeline: [['06:48', 'Tổ trưởng chọn người'], ['06:50', 'Trợ lý đã báo giáo viên']] })
  // Toàn bộ đơn cũ nằm ở đây (Đơn của tôi chỉ giữ vài đơn gần nhất). Dữ liệu mẫu.
  for (const o of PAST_LEAVES) {
    const dm = o.date.match(/(\d\d)\/(\d\d)\/(\d{4})/)!
    items.push({ id: o.id, title: `${o.type} · ${s.role === 'teacher' ? '' : tLabel(ABSENT) + ' · '}${o.date}`, sub: `${o.periods} tiết · ${o.reason} · dữ liệu mẫu`, bucket: 'done', tone: 'committed', status: 'Đã xong', when: `${dm[1]}/${dm[2]}`, month: `${dm[2]}/${dm[3]}`, timeline: o.lines.map((l) => [`${dm[1]}/${dm[2]}`, l] as T2) })
  }
  return items
}

export function InboxView() {
  const { s, d } = useStore()
  const [month, setMonth] = useState('')
  const all = s.ui === 'empty' ? [] : inboxItems(s)
  const months = [...new Set(all.map((i) => i.month))].sort((a, b) => b.slice(3).localeCompare(a.slice(3)) || b.localeCompare(a))
  const items = month ? all.filter((i) => i.month === month) : all
  const sel = items.find((i) => i.id === s.inboxSel) ?? items[0]
  const groups: [Item['bucket'], string][] = [['need', 'Đang chờ bạn'], ['wait', 'Đang chờ người khác'], ['done', 'Đã xong']] // Lịch sử: chỉ xem lại và mở đúng trang để xử lý
  if (s.ui === 'loading') return <div className="grid gap-3 lg:grid-cols-[380px_1fr]"><Skeleton className="h-96" /><Skeleton className="h-96" /></div>
  if (!all.length) return <EmptyState icon="clock" title="Chưa có lịch sử" text="Đơn nghỉ, phân công dạy thay và các thay đổi sẽ được ghi lại ở đây." />
  return (
    <div className="grid gap-3 lg:grid-cols-[400px_minmax(0,1fr)]">
      <section className="surface p-3" aria-label="Lịch sử">
        <label className="mb-2 flex items-center gap-2 px-2 text-[13px] font-semibold text-ink-2">Tháng
          <select value={month} onChange={(e) => { setMonth(e.target.value); d({ t: 'patch', v: { inboxSel: null } }) }} className="min-h-11 flex-1 rounded-xl border border-line bg-white px-3 text-[14px] text-ink">
            <option value="">Tất cả</option>{months.map((m) => <option key={m} value={m}>Tháng {m}</option>)}
          </select>
        </label>
        {groups.map(([b, l]) => {
          const g = items.filter((i) => i.bucket === b)
          if (!g.length) return null
          return (
            <div key={b} className="mb-2"><h3 className="px-2 py-1 text-[13px] font-bold uppercase tracking-wide text-ink-3">{l} · {g.length}</h3>
              <ul className="space-y-1.5">{g.map((i) => (
                <li key={i.id}><button type="button" aria-current={sel?.id === i.id} onClick={() => d({ t: 'patch', v: { inboxSel: i.id } })} className={`w-full rounded-xl p-3 text-left ${sel?.id === i.id ? 'bg-neutral-bg ring-[3px] ring-ink' : 'bg-white ring-1 ring-line'}`}>
                  <div className="flex items-start justify-between gap-2"><span className="font-bold leading-snug">{i.title}</span><span className="text-xs font-medium text-ink-2">{i.when}</span></div>
                  <div className="mt-1 flex flex-wrap items-center gap-2"><Badge tone={i.tone}>{i.status}</Badge><span className="text-[13px] text-ink-2">{i.sub}</span></div>
                </button></li>))}</ul></div>
          )
        })}
      </section>
      {sel && (
        <section className="surface space-y-3 p-4" aria-label="Chi tiết">
          <div className="flex flex-wrap items-center gap-2"><h2 className="mr-auto text-lg font-extrabold">{sel.title}</h2><Badge tone={sel.tone}>{sel.status}</Badge></div>
          {sel.conflict && <Banner tone="pending" title="Người khác đã xử lý trước bạn" action={<button type="button" className="min-h-10 rounded-xl bg-white px-3 font-semibold text-ink ring-1 ring-line" onClick={() => d({ t: 'patch', v: { ui: 'normal' } })}>Tải lại</button>}>Tổ trưởng khác đã chọn người cho tiết này lúc 07:20. Các nút đã khóa.</Banner>}
          <p className="text-ink-2">{sel.sub}</p>
          <ol className="space-y-2 border-l-2 border-line pl-4" aria-label="Diễn tiến">{sel.timeline.map(([t, x]) => (<li key={t + x} className="relative"><span className="absolute -left-[22px] top-1.5 size-3 rounded-full bg-ink" /><span className="font-bold">{t}</span> · {x}</li>))}</ol>
          <div className="flex flex-wrap gap-2">
            {sel.id === 'leave' ? <button type="button" className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-btn-glass px-4 font-semibold text-white border border-btn-glass-edge" onClick={() => d({ t: 'patch', v: { view: 'leave' } })}><Icon n="eye" size={16} />{s.role === 'teacher' ? 'Mở Đơn của tôi' : isBGH(s.role) ? 'Mở Đơn cần duyệt' : 'Mở Đơn trong tổ'}</button> : null}
            {sel.id === 'coverReq' && s.role === 'teacher' ? <button type="button" className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-btn-glass px-4 font-semibold text-white border border-btn-glass-edge" onClick={() => d({ t: 'patch', v: { view: 'approve' } })}><Icon n="eye" size={16} />Mở Việc cần trả lời</button> : null}
            {(sel.id === 'today' || (sel.id === 'coverReq' && (s.cover.reply === 'declined' || s.cover.reply === 'exempt'))) && s.role === 'head' ? <button type="button" className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-btn-glass px-4 font-semibold text-white border border-btn-glass-edge" onClick={() => d({ t: 'patch', v: { view: 'leave' } })}><Icon n="eye" size={16} />Mở Đơn trong tổ</button> : null}
          </div>
        </section>
      )}
    </div>
  )
}
