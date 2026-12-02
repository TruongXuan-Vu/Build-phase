import { useEffect, useState } from 'react'
import { Icon } from '../ui/Icon'
import { Badge, Banner, Button, Dialog, Skeleton, type Tone } from '../ui/kit'
import { CoverFlow, slotLabel } from './PlanPanel'
import { Stepper } from './LeaveView'
import { HandoverSection, MakeupSection } from './AfterLeave'
import { ABSENT, PAST_LEAVES, makeupOptions } from '../data/scenario'
import { DAYS_W, DAY_NAMES, dateOf, fmt, periodLabel, weekLabel } from '../data/dates'
import { SUBJECTS } from '../data/subjects'
import { tLabel } from '../data/school'
import { CITE } from '../state/transcript'
import { prefOutcome } from '../state/derive'
import { effectivePlan, leaveDate, leaveScope, packageFor, pkg, useStore, type State } from '../state/store'
import type { Cell, Day } from '../data/types'
import { useActions } from '../state/actions'

/** Thẻ đơn trong danh sách của giáo viên: đơn hiện tại (theo kịch bản) + đơn cũ (dữ liệu mẫu). */
export interface LeaveCard { id: string; type: string; date: string; periods: number; reason: string; status: string; tone: Tone; sample?: boolean }

const RECENT = 2
export function leaveCards(s: State): LeaveCard[] {
  // Chỉ giữ vài đơn gần nhất; toàn bộ đơn cũ (lọc theo tháng) ở trang Lịch sử
  const past: LeaveCard[] = PAST_LEAVES.slice(-RECENT).map((p) => ({ id: p.id, type: p.type, date: p.date, periods: p.periods, reason: p.reason, status: p.status, tone: 'committed', sample: true }))
  const L = s.leave, ph = L.phase
  const base = { type: L.type, date: leaveDate(s), periods: pkg(s).length, reason: L.reason }
  const cur: LeaveCard = ph === 'idle'
    ? { id: 'new', type: 'Đơn mới', date: '', periods: 0, reason: '', status: 'Chưa có', tone: 'neutral' }
    : { id: 'current', ...base,
        status: ph === 'drafting' ? 'Trợ lý đang soạn' : ph === 'draft' ? 'Nháp, chưa gửi' : ph === 'submitted' ? (L.returned ? 'Đang được bố trí lại' : `Chờ Ban Giám hiệu duyệt`) : L.cancelReq ? 'Chờ duyệt hủy nghỉ' : L.held.length ? `Đã duyệt, ${L.held.length} tiết chờ chốt` : 'Đã duyệt lúc 08:35',
        tone: ph === 'committed' && !L.cancelReq ? 'committed' : ph === 'submitted' || L.cancelReq ? 'pending' : 'neutral' }
  const gone: LeaveCard[] = L.withdrawn ? [{ id: 'withdrawn', ...base, status: 'Đã rút', tone: 'neutral' }] : []
  return [...past, ...gone, cur]
}

const periodName = (p: { cell: Pick<Cell, 'period' | 'class' | 'subject'> }) => {
  const c = p.cell
  return `${periodLabel(c.period)} · Lớp ${c.class} · ${c.subject ? SUBJECTS[c.subject].short : ''}`
}

/** Sau khi duyệt, người xin nghỉ mới thấy tiết của mình được bố trí ra sao (để bàn giao bài). */
function arrangedText(s: State, key: string) {
  const e = effectivePlan(s, key)!
  if (s.leave.held.includes(key)) return 'Tổ trưởng đang chốt người cho tiết này; bạn sẽ được báo'
  if (e.kind === 'sub') return `${tLabel(e.who)} dạy thay`
  if (e.kind === 'swap' && e.swap) return `Đổi tiết với ${tLabel(e.swap.partner)}; bạn dạy lớp này ${DAY_NAMES[e.swap.day]} ${periodLabel(e.swap.period).toLowerCase()}`
  return e.makeup ? `Lớp tự học có người coi; bạn dạy bù ${slotLabel(`${e.makeup.week ?? 1}|${e.makeup.day}|${e.makeup.period}`)}` : 'Lớp tự học có người coi; dạy bù sau'
}

function CardBody({ c, s }: { c: LeaveCard; s: State }) {
  if (c.id === 'new') {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed border-line bg-white p-4 text-center">
        <span className="grid size-12 place-items-center rounded-full bg-info-bg text-info-fg"><Icon n="spark" size={22} /></span>
        <p className="text-[15px] font-semibold">Chưa có đơn mới</p>
        <p className="text-[13px] text-ink-2">Nói với trợ lý ở khung bên trái, ví dụ "Em xin nghỉ thứ Ba tuần sau vì đi khám bệnh". Trợ lý soạn đơn giúp bạn.</p>
      </div>
    )
  }
  const drafting = c.id === 'current' && s.leave.phase === 'drafting'
  return (
    <div className={`flex h-full flex-col gap-2 rounded-2xl bg-white p-6 text-left ${c.id === 'current' ? 'ring-[3px] ring-ink' : 'ring-1 ring-line'}`}>
      <div className="flex flex-wrap items-center gap-1.5">
        <Badge tone={c.tone} icon={c.tone === 'committed' ? 'check' : c.tone === 'pending' ? 'clock' : undefined}>{c.status}</Badge>
        {c.sample && <Badge tone="neutral">Dữ liệu mẫu</Badge>}
      </div>
      <p className="text-xs font-semibold uppercase tracking-wide text-ink-2">{c.type}</p>
      <h3 className="text-[26px] font-semibold leading-tight">{c.date}</h3>
      <p className="text-[15px] text-ink-2">{c.periods} tiết bị ảnh hưởng · lý do: {c.reason}</p>
      {drafting ? (
        <div className="mt-1 space-y-2" aria-busy="true"><p className="text-[13px] font-semibold text-pending">Trợ lý đang soạn đơn…</p><Skeleton className="h-4" /><Skeleton className="h-4 w-2/3" /></div>
      ) : c.id === 'current' ? (
        <ul className="mt-2 space-y-2 text-[15px] text-ink-2" aria-label="Các tiết">
          {pkg(s).map((p) => <li key={p.key} className="flex items-center gap-1.5"><span className="size-1.5 rounded-full bg-ink-2" aria-hidden="true" />{periodName(p)}</li>)}
        </ul>
      ) : c.id === 'withdrawn' ? (
        <p className="mt-2 text-[15px] text-ink-2">Bạn đã rút đơn này; tổ trưởng và người dạy thay đã được báo.</p>
      ) : c.sample ? (
        <ul className="mt-2 space-y-2 text-[15px] text-ink-2" aria-label="Kết quả">
          {(PAST_LEAVES.find((p) => p.id === c.id)?.lines ?? []).map((l) => <li key={l} className="flex gap-1.5"><Icon n="check" size={16} className="mt-0.5 shrink-0 text-committed" />{l}</li>)}
        </ul>
      ) : null}
      {!drafting && <p className="mt-auto flex items-center gap-1 border-t border-divider pt-3 text-[15px] font-semibold text-ink">Xem chi tiết<Icon n="right" size={14} /></p>}
    </div>
  )
}

export const LEAVE_TYPES = ['Nghỉ ốm', 'Nghỉ việc riêng', 'Đi công tác, tập huấn', 'Khác']

/** Bản nháp sửa được: loại nghỉ, ngày, buổi / từng tiết, lý do. Đổi ngày thì danh sách tiết tính lại. */
function DraftFields() {
  const { s, d } = useStore()
  const L = s.leave
  const all = packageFor(L.day)
  const setOff = (off: string[]) => d({ t: 'leave', v: { off, pref: Object.fromEntries(Object.entries(L.pref).filter(([k]) => !off.includes(k))) } })
  const quick: [string, string[]][] = [['Cả ngày', []], ['Buổi sáng', all.filter((p) => p.cell.period > 5).map((p) => p.key)], ['Buổi chiều', all.filter((p) => p.cell.period <= 5).map((p) => p.key)]]
  const field = 'min-h-11 w-full rounded-xl border border-input-edge bg-white px-3 text-[14px] text-ink'
  return (
    <fieldset className="grid gap-3 rounded-xl border border-line bg-white p-3 md:grid-cols-2">
      <legend className="px-1 text-[13px] font-semibold text-ink-2">Nội dung đơn (bạn sửa được trước khi gửi)</legend>
      <label className="grid gap-1 text-[13px] font-semibold text-ink-2">Loại nghỉ
        <select className={field} value={L.type} onChange={(e) => d({ t: 'leave', v: { type: e.target.value } })}>{LEAVE_TYPES.map((t) => <option key={t}>{t}</option>)}</select>
      </label>
      <label className="grid gap-1 text-[13px] font-semibold text-ink-2">Ngày nghỉ
        <select className={field} value={L.day} onChange={(e) => d({ t: 'leave', v: { day: Number(e.target.value) as Day, off: [], pref: {}, selected: null } })}>
          {DAYS_W.map((dd) => <option key={dd} value={dd}>{DAY_NAMES[dd]} {fmt(dateOf(1, dd))}</option>)}
        </select>
      </label>
      <div className="grid gap-1.5 md:col-span-2">
        <span className="text-[13px] font-semibold text-ink-2">Nghỉ những tiết nào</span>
        {all.length === 0 ? <p className="text-[14px] text-ink-2">Ngày này bạn không có tiết nào; đơn không cần bố trí người dạy.</p> : <>
          <div className="flex flex-wrap gap-1.5" role="group" aria-label="Chọn nhanh">
            {quick.filter(([l, off]) => l === 'Cả ngày' || (off.length > 0 && off.length < all.length)).map(([l, off]) => <button key={l} type="button" aria-pressed={L.off.length === off.length && off.every((k) => L.off.includes(k))} onClick={() => setOff(off)} className="min-h-11 rounded-full border border-line bg-white px-3 text-[13px] font-semibold text-ink aria-pressed:border-ink aria-pressed:bg-ink aria-pressed:text-white">{l}</button>)}
          </div>
          <div className="flex flex-wrap gap-1.5">
            {all.map((p) => <label key={p.key} className="flex min-h-11 items-center gap-2 rounded-xl border border-line px-3 text-[13.5px] text-ink"><input type="checkbox" checked={!L.off.includes(p.key)} onChange={(e) => setOff(e.target.checked ? L.off.filter((k) => k !== p.key) : [...L.off, p.key])} />{periodName(p)}</label>)}
          </div>
        </>}
      </div>
      <label className="grid gap-1 text-[13px] font-semibold text-ink-2 md:col-span-2">Lý do
        <input className={field} value={L.reason} placeholder="Ví dụ: đi khám bệnh" onChange={(e) => d({ t: 'leave', v: { reason: e.target.value } })} />
      </label>
    </fieldset>
  )
}

/** Giấy khám cho nghỉ ốm: nộp được bất cứ lúc nào (bản thử chỉ ghi tên file, không tải lên đâu). */
function CertRow() {
  const { s, d } = useStore()
  const c = s.leave.cert
  return (
    <div className="flex flex-wrap items-center gap-2 rounded-xl border border-line bg-white px-3 py-2">
      <span className="min-w-[180px] flex-1 text-[14px] text-ink"><b>Giấy khám:</b> {c ? <>đã nộp <span className="text-ink-2">({c})</span></> : <span className="text-ink-2">chưa nộp. Quy chế cần giấy khám cho nghỉ ốm; bạn nộp sau khi đi khám cũng được.</span>}</span>
      <label className="inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-xl border border-btn-glass bg-white px-3 text-[13.5px] font-semibold text-ink focus-within:ring-2 focus-within:ring-ink">
        <Icon n="upload" size={16} />{c ? 'Nộp lại' : 'Nộp giấy khám'}
        <input type="file" accept="image/*,application/pdf" className="sr-only" onChange={(e) => { const f = e.target.files?.[0]; if (f) d({ t: 'leave', v: { cert: f.name } }) }} />
      </label>
    </div>
  )
}

/** Nội dung popup chi tiết một đơn. Trước khi duyệt: chỉ gợi ý giờ dạy bù, không thấy ai dạy thay. */
function Detail({ id }: { id: string }) {
  const { s, d } = useStore()
  const L = s.leave
  const old = PAST_LEAVES.find((p) => p.id === id)
  if (old) {
    return (
      <div className="space-y-3">
        <Badge tone="neutral">Dữ liệu mẫu</Badge>
        <dl className="grid grid-cols-[110px_1fr] gap-y-1.5 text-[14px]"><dt className="text-ink-2">Loại</dt><dd className="font-semibold text-ink">{old.type}</dd><dt className="text-ink-2">Ngày</dt><dd className="font-semibold text-ink">{old.date}</dd><dt className="text-ink-2">Lý do</dt><dd className="text-ink">{old.reason}</dd></dl>
        <ul className="space-y-1.5 text-[14px] text-ink">{old.lines.map((l) => <li key={l} className="flex gap-2"><Icon n="check" size={16} className="mt-0.5 text-committed" />{l}</li>)}</ul>
      </div>
    )
  }
  if (id === 'withdrawn') return <p className="text-[14px] text-ink-2">Đơn {L.type.toLowerCase()} {leaveDate(s)} ({leaveScope(s)}) đã rút. Không còn tiết nào cần bố trí.</p>
  const ph = L.phase
  const used = (key: string) => new Set(Object.entries(L.pref).filter(([k]) => k !== key).map(([, v]) => v))
  return (
    <div className="space-y-4">
      <Stepper phase={ph} />
      {ph === 'draft' ? <DraftFields /> : (
        <dl className="grid grid-cols-[110px_1fr] gap-y-1.5 text-[14px]">
          <dt className="text-ink-2">Người xin nghỉ</dt><dd className="font-semibold text-ink">{tLabel(ABSENT)}</dd>
          <dt className="text-ink-2">Ngày</dt><dd className="font-semibold text-ink">{leaveDate(s)}, {leaveScope(s)}</dd>
          <dt className="text-ink-2">Loại, lý do</dt><dd className="text-ink">{L.type}, {L.reason}</dd>
        </dl>
      )}
      {ph === 'committed' && <><MakeupSection /><HandoverSection /></>}{/* đơn đã duyệt: việc còn phải làm lên đầu */}
      {L.type === 'Nghỉ ốm' && <CertRow />}
      {L.type === 'Nghỉ ốm' ? (ph === 'committed' ? (
        <details className="rounded-xl border border-line bg-neutral-bg px-3">
          <summary className="flex min-h-11 cursor-pointer items-center gap-1.5 text-[13px] font-bold text-ink-2"><Icon n="book" size={15} />Căn cứ · {CITE.label}</summary>
          <blockquote className="pb-3 text-[13.5px] leading-snug text-ink-2">{CITE.text}</blockquote>
        </details>
      ) : (
        <figure className="rounded-xl border border-line bg-neutral-bg p-3">
          <figcaption className="flex items-center gap-1.5 text-[13px] font-bold text-ink-2"><Icon n="book" size={15} />Căn cứ · {CITE.label}</figcaption>
          <blockquote className="mt-1 text-[13.5px] leading-snug text-ink-2">{CITE.text}</blockquote>
        </figure>
      )) : <p className="rounded-xl border border-line bg-neutral-bg p-3 text-[13.5px] text-ink-2"><Icon n="book" size={15} className="mr-1 inline" />Căn cứ: quy chế nghỉ phép của trường cho loại "{L.type}". Trợ lý chưa có điều khoản cụ thể; người duyệt sẽ đối chiếu.</p>}
      <section aria-labelledby="dl-periods">
        <h3 id="dl-periods" className="mb-1.5 text-[15px] font-semibold text-ink">Các tiết bị ảnh hưởng</h3>
        <ul className="divide-y divide-divider rounded-xl border border-line bg-white">
          {pkg(s).length === 0 && <li className="px-3 py-2.5 text-[14px] font-semibold text-warn-fg">Chưa chọn tiết nào. Chọn ít nhất một tiết ở trên để gửi đơn.</li>}
          {pkg(s).map((p) => {
            const opts = makeupOptions(p).filter((o) => !used(p.key).has(o))
            const pref = L.pref[p.key]
            return (
              <li key={p.key} className="flex flex-wrap items-center gap-x-3 gap-y-1.5 px-3 py-2.5">
                <span className="min-w-[200px] flex-1 text-[14px] font-semibold text-ink">{periodName(p)}</span>
                {ph === 'committed' ? (
                  <span className="min-w-[240px] flex-1 text-[13.5px] text-ink">
                    {arrangedText(s, p.key)}
                    {(() => { const o = prefOutcome(s, p.key); if (!o) return null; return o.used
                      ? <span className="mt-1 flex items-center gap-1 text-ok-fg"><Icon n="check" size={14} />Dùng đúng giờ dạy bù bạn gợi ý</span>
                      : <span className="mt-1 flex gap-1.5 rounded-lg bg-warn-bg px-2 py-1.5 text-warn-fg"><Icon n="warn" size={14} className="mt-0.5 shrink-0" /><span><b>Không dùng giờ bạn gợi ý</b> ({slotLabel(L.pref[p.key])}). {o.reason}{L.prefNote[p.key]?.trim() && <span className="mt-0.5 block">Người duyệt ghi thêm: “{L.prefNote[p.key].trim()}”</span>}</span></span> })()}
                  </span>
                ) : ph === 'draft' ? (
                  <label className="flex w-full flex-col gap-1 text-[13px] text-ink-2 sm:w-auto sm:flex-row sm:items-center sm:gap-2">Gợi ý dạy bù
                    <select value={pref ?? ''} onChange={(e) => d({ t: 'leave', v: { pref: e.target.value ? { ...L.pref, [p.key]: e.target.value } : Object.fromEntries(Object.entries(L.pref).filter(([k]) => k !== p.key)) } })}
                      className="min-h-11 w-full rounded-xl border border-input-edge bg-white px-2 text-[14px] text-ink sm:w-auto">
                      <option value="">Không gợi ý</option>
                      {[1, 2].map((w) => { const g = opts.filter((o) => o.startsWith(`${w}|`)); return g.length ? <optgroup key={w} label={w === 1 ? `Tuần nghỉ (${weekLabel(1)})` : `Tuần sau (${weekLabel(2)})`}>{g.map((o) => <option key={o} value={o}>{slotLabel(o)}</option>)}</optgroup> : null })}
                    </select>
                  </label>
                ) : (
                  <span className="text-[13.5px] text-ink-2">{pref ? `Bạn gợi ý dạy bù ${slotLabel(pref)} · ` : ''}Chờ bố trí</span>
                )}
              </li>
            )
          })}
        </ul>
        {ph !== 'committed' && <p className="mt-2 text-[13px] text-ink-2">Tổ trưởng và Ban Giám hiệu bố trí người dạy cho từng tiết. Bạn sẽ được báo khi đơn được duyệt. Giờ dạy bù bạn gợi ý chỉ là gợi ý (trong tuần nghỉ hoặc tuần sau, lúc cả bạn và lớp đều trống). Nếu người duyệt không dùng, bạn sẽ được báo lý do.</p>}
        {L.cancelReq && <p className="mt-2 rounded-lg bg-pending-bg px-3 py-2 text-[13.5px] font-semibold text-pending">Bạn đã xin hủy nghỉ. Chờ Ban Giám hiệu đồng ý; trong lúc chờ, lịch dạy thay vẫn giữ nguyên.</p>}
      </section>
    </div>
  )
}

export function LeaveDetailDialog({ sheet = false }: { sheet?: boolean }) {
  const { s, d } = useStore()
  const act = useActions()
  const id = s.leave.detail
  if (!id || id === 'new') return null
  const card = leaveCards(s).find((c) => c.id === id)
  if (!card) return null
  const close = () => d({ t: 'leave', v: { detail: null } })
  const ph = s.leave.phase
  const canSend = id === 'current' && ph === 'draft'
  const [confirm, setConfirm] = useState<null | 'withdraw' | 'cancel'>(null)
  const withdraw = () => { d({ t: 'leave', v: { phase: 'idle', withdrawn: true, detail: null, pref: {}, held: [], returned: null } }); setConfirm(null) }
  return (
    <Dialog title={`${card.type} · ${card.date}`} onClose={close} wide={!sheet} sheet={sheet}
      actions={confirm ? <>
        <Button v="secondary" onClick={() => setConfirm(null)}>Quay lại</Button>
        <Button v="primary" onClick={confirm === 'withdraw' ? withdraw : () => { d({ t: 'leave', v: { cancelReq: true } }); setConfirm(null) }}>{confirm === 'withdraw' ? 'Rút đơn' : 'Gửi xin hủy nghỉ'}</Button>
      </> : <>
        {id === 'current' && ph === 'submitted' && <Button v="secondary" icon="x" onClick={() => setConfirm('withdraw')}>Rút đơn</Button>}
        {id === 'current' && ph === 'committed' && !s.leave.cancelReq && <Button v="secondary" icon="x" onClick={() => setConfirm('cancel')}>Xin hủy nghỉ</Button>}
        <Button v="secondary" onClick={close}>Đóng</Button>
        {canSend && <Button v="primary" big icon="send" disabled={pkg(s).length === 0} onClick={() => { act.submit(); close() }}>Gửi đơn</Button>}
      </>}>
      {confirm ? (
        <p className="text-[15px] text-ink">{confirm === 'withdraw'
          ? `Rút đơn ${s.leave.type.toLowerCase()} ${leaveDate(s)}? Đơn chưa duyệt nên rút ngay; tổ trưởng và Ban Giám hiệu được báo.`
          : `Đơn đã duyệt và người dạy thay đã được báo. Xin hủy nghỉ cần Ban Giám hiệu đồng ý; khi đồng ý, người dạy thay được báo là không cần dạy nữa.`}</p>
      ) : <Detail id={id} />}
    </Dialog>
  )
}

/** Trang "Đơn của tôi" trên web: DUY NHẤT một cover flow các đơn; bấm thẻ giữa để mở chi tiết. */
export function MyLeaveView() {
  const { s, d } = useStore()
  const act = useActions()
  const cards = leaveCards(s)
  const last = cards.length - 1
  const [idx, setIdx] = useState(last)
  useEffect(() => { setIdx(last) }, [s.leave.phase, last])
  const open = (c: LeaveCard) => c.id !== 'new' && !(c.id === 'current' && s.leave.phase === 'drafting') && d({ t: 'leave', v: { detail: c.id } })
  const manual = s.ui === 'agentError' && s.leave.phase === 'idle'
  const render = (c: LeaveCard, i: number) => (
    i === idx && c.id !== 'new' && !(c.id === 'current' && s.leave.phase === 'drafting')
      ? <button type="button" onClick={() => open(c)} aria-label={`${c.type} ${c.date}, ${c.status}. Mở chi tiết`} className="block h-full w-full rounded-2xl text-left"><CardBody c={c} s={s} /></button>
      : <CardBody c={c} s={s} />
  )
  if (s.ui === 'loading') return <Skeleton className="h-[420px]" />
  return (
    <div className="flex flex-1 flex-col gap-3">
      {s.ui === 'agentError' && <Banner tone="danger" title="Trợ lý đang không phản hồi">Bạn vẫn tạo được đơn bằng tay.</Banner>}
      <section className="surface flex flex-1 flex-col p-3" aria-label="Các đơn nghỉ của bạn">
        {s.plans === 'cover' ? (
          <div className="flex flex-1 flex-col justify-center rounded-2xl bg-neutral-bg p-3">
            <CoverFlow items={cards} idx={idx} setIdx={setIdx} render={render} keyOf={(c) => c.id} labelOf={(c) => `${c.type} ${c.date}`.trim()} label="Các đơn nghỉ của bạn" height="clamp(400px, calc(100dvh - 390px), 640px)" width={480} />
          </div>
        ) : (
          <ul className="grid gap-3 md:grid-cols-3" aria-label="Các đơn nghỉ của bạn">
            {cards.map((c) => <li key={c.id} className="h-[340px]">{c.id === 'new' || (c.id === 'current' && s.leave.phase === 'drafting') ? <CardBody c={c} s={s} /> : <button type="button" onClick={() => open(c)} aria-label={`${c.type} ${c.date}, ${c.status}. Mở chi tiết`} className="block h-full w-full rounded-2xl text-left"><CardBody c={c} s={s} /></button>}</li>)}
          </ul>
        )}
        {manual && <div className="mt-3 flex justify-center"><Button v="primary" icon="edit" onClick={() => d({ t: 'leave', v: { phase: 'draft', text: 'Đơn tạo bằng tay', detail: 'current', reason: '' } })}>Tạo đơn thủ công</Button></div>}
        <div className="mt-3 flex flex-wrap justify-center gap-2">
          {!manual && s.leave.phase === 'idle' && <Button v="secondary" icon="spark" onClick={() => void act.startLeave()}>Thử câu mẫu: "Em xin nghỉ thứ Ba tuần sau…"</Button>}
          <Button v="secondary" icon="clock" onClick={() => d({ t: 'patch', v: { view: 'inbox' } })}>Đơn cũ hơn: xem ở Lịch sử</Button>
        </div>
      </section>
      <LeaveDetailDialog />
    </div>
  )
}
