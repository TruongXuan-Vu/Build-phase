import { isBGH } from '../data/types'
import { Icon } from '../ui/Icon'
import { Badge, Banner, Button, Dialog, EmptyState, Skeleton } from '../ui/kit'
import { Legend, Timetable } from '../ui/Timetable'
import { Alternatives } from './PlanPanel'
import { MyLeaveView } from './MyLeave'
import { OpenSlots, TodayStatus } from './OpenSlots'
import { ABSENT, openSlots } from '../data/scenario'
import { useState } from 'react'
import { DAY_NAMES, dateOf, fmt, periodLabel, weekLabel } from '../data/dates'
import { tLabel } from '../data/school'
import { CITE } from '../state/transcript'
import { unusedPrefs, exceptionKeys, leaveOverlays } from '../state/derive'
import { coverOpen, effectivePlan, findPP, leaveDate, leaveScope, pkg, useStore, type State } from '../state/store'
import { useActions } from '../state/actions'

const STEPS = ['Nháp', 'Đã gửi', 'Đã duyệt', 'Đã báo người dạy'] as const
export function Stepper({ phase }: { phase: string }) {
  const at = phase === 'committed' ? 3 : phase === 'submitted' ? 1 : phase === 'draft' || phase === 'drafting' ? 0 : -1
  return (
    <ol className="flex flex-wrap items-center gap-x-1 gap-y-1" aria-label="Tiến trình đơn">
      {STEPS.map((l, i) => {
        const done = i < at || (i === at && phase === 'committed'), cur = i === at
        return (
          <li key={l} className="flex items-center gap-1" aria-current={cur ? 'step' : undefined}>
            <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[13px] font-bold ${done ? 'bg-ok-bg text-ok-fg' : cur ? 'bg-btn-primary text-white' : 'bg-neutral-bg text-neutral-fg'}`}>
              {done ? <Icon n="check" size={13} /> : <span className="text-xs">{i + 1}</span>}{l}
            </span>
            {i < STEPS.length - 1 && <Icon n="right" size={14} className="text-ink-3" />}
          </li>
        )
      })}
    </ol>
  )
}

export function selectSlot(s: State, slot: string, d: (a: { t: 'leave'; v: { selected: string } }) => void) {
  const [day, period] = slot.split('|').map(Number)
  const hit = pkg(s).find((p) => p.cell.day === day && p.cell.period === period)
  if (hit) d({ t: 'leave', v: { selected: hit.key } })
  return !!hit
}

/** Popup phương án của tiết đang chọn (trang duyệt): cover flow hoặc phẳng, đổi người, gợi ý dạy bù của giáo viên. */
function PlanDialog({ canEdit }: { canEdit: boolean }) {
  const { s, d } = useStore()
  const L = s.leave
  const P = pkg(s)
  const i = P.findIndex((p) => p.key === L.selected)
  if (!L.planOpen || i < 0) return null
  const pp = P[i]
  const go = (n: number) => d({ t: 'leave', v: { selected: P[n].key } })
  const close = () => d({ t: 'leave', v: { planOpen: false } })
  return (
    <Dialog wide onClose={close} title={`Tiết ${i + 1}/${P.length}: ${DAY_NAMES[pp.cell.day]} ${fmt(dateOf(1, pp.cell.day))} · lớp ${pp.cell.class} · ${periodLabel(pp.cell.period).toLowerCase()}`}
      actions={<>
        <Button v="secondary" icon="left" disabled={i === 0} onClick={() => go(i - 1)}>Tiết trước</Button>
        <Button v="secondary" disabled={i === P.length - 1} onClick={() => go(i + 1)}>Tiết sau<Icon n="right" size={18} /></Button>
        <Button v="secondary" onClick={close}>Xong</Button>
      </>}>
      <Alternatives canEdit={canEdit} bare />
    </Dialog>
  )
}

/** Việc tổ trưởng cần làm với gói: tiết ngoại lệ, gói bị trả lại, tiết phó hiệu trưởng giữ lại khi duyệt phần còn lại. */
export function HeadTasks() {
  const { s, d } = useStore()
  const L = s.leave
  const exc = exceptionKeys(s)
  const fixed = Object.values(L.edited).filter(Boolean).length
  // Tiết hôm nay chưa có người gấp hơn: khi còn, nút đen thuộc về "Tiết cần người" (mỗi màn một nút đen)
  const urgentLeft = s.ui !== 'conflict' && s.ui !== 'empty' && openSlots(coverOpen(s), s.noshow).some((x) => !s.picks[x.key] && !s.asks[x.key])
  const pv = urgentLeft ? 'secondary' : 'primary'
  if (L.phase === 'committed' && L.held.length) {
    const k = L.held[0], pp = findPP(s, k)!
    return (
      <Banner tone="pending" title={`Ban Giám hiệu đã duyệt phần còn lại; ${L.held.length} tiết chờ bạn chốt người`}
        action={<><Button v="secondary" onClick={() => d({ t: 'leave', v: { selected: k, planOpen: true } })}>Xem tiết đó</Button><Button v={pv} icon="check" onClick={() => d({ t: 'leave', v: { held: L.held.slice(1), edited: { ...L.edited, [k]: true } } })}>Chốt và báo giáo viên</Button></>}>
        Lớp {pp.cell.class}, {periodLabel(pp.cell.period).toLowerCase()}: người dạy thay đang chọn chưa đúng chuyên môn. Đổi người nếu cần rồi bấm chốt; giáo viên chỉ nhận một thông báo cho tiết này.
      </Banner>
    )
  }
  if (L.phase !== 'submitted') return null
  if (L.returned) {
    return (
      <Banner tone="pending" title={`Ban Giám hiệu trả gói lại cho bạn`}
        action={<Button v={pv} icon="send" disabled={fixed === 0} onClick={() => d({ t: 'leave', v: { returned: null } })}>Gửi lại để duyệt</Button>}>
        Lý do: “{L.returned}”. Bấm vào tiết trên bảng để đổi người. {fixed === 0 ? 'Sửa ít nhất một tiết rồi gửi lại.' : `Bạn đã sửa ${fixed} tiết.`}
      </Banner>
    )
  }
  if (!exc.length) return null
  return (
    <Banner tone="pending" title={`Việc của tổ trưởng: ${exc.length} tiết cần xem`} action={<Button v="secondary" onClick={() => d({ t: 'leave', v: { selected: exc[0], planOpen: true } })}>Mở tiết đó</Button>}>
      Chỉ các tiết ngoại lệ cần bạn. Các tiết còn lại trợ lý đã xếp xong và đang chờ Ban Giám hiệu duyệt.
    </Banner>
  )
}

export function LeaveView() {
  const { s, d } = useStore()
  const L = s.leave
  if (s.role === 'teacher') return <MyLeaveView />
  const canEdit = s.role === 'head' || isBGH(s.role)
  const exc = exceptionKeys(s)
  const edited = Object.values(L.edited).filter(Boolean).length
  const prefs = Object.keys(L.pref).length
  const selectedSlot = (() => { const p = findPP(s, L.selected); return p ? `${p.cell.day}|${p.cell.period}` : null })()
  if (s.ui === 'loading') return <div className="space-y-3" aria-busy="true" aria-label="Đang tải"><Skeleton className="h-16" /><Skeleton className="h-[640px]" /></div>
  if (L.phase === 'idle' || L.phase === 'drafting' || L.phase === 'draft' || s.ui === 'empty') {
    return (
      <div className="flex flex-col gap-3">
        {s.role === 'head' && <><OpenSlots /><TodayStatus /></>}
        {s.ui === 'agentError' && <Banner tone="danger" title="Trợ lý đang không phản hồi">Bạn vẫn xem được thời khóa biểu. Gợi ý người dạy thay vẫn chạy được mà không cần trợ lý.</Banner>}
        <EmptyState icon="inbox" title={isBGH(s.role) ? 'Chưa có gói nào chờ bạn duyệt' : 'Chưa có đơn nào trong tổ'} text={L.withdrawn ? `${tLabel(ABSENT)} đã rút đơn ${leaveDate(s)}. Không còn tiết nào cần bố trí.` : 'Khi giáo viên gửi đơn, cả gói phương án sẽ hiện ở đây.'} />
      </div>
    )
  }
  const overlays = leaveOverlays(s)
  const conflict = s.ui === 'conflict' && isBGH(s.role) && L.phase === 'submitted'
  const openSlot = (sl: string) => { if (selectSlot(s, sl, d)) d({ t: 'leave', v: { planOpen: true } }) }
  return (
    <div className="space-y-3">
      {s.role === 'head' && <><OpenSlots /><TodayStatus /></>}
      <section className="surface flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3" aria-label="Đơn nghỉ">
        <div className="min-w-0 flex-1">
          <h2 className="text-[17px] font-semibold leading-snug">Đơn {L.type.toLowerCase()} · {tLabel(ABSENT)} · {leaveDate(s)}</h2>
          <p className="text-[13.5px] text-ink-2">{leaveScope(s).replace(/^./, (c) => c.toUpperCase())} · {pkg(s).length} tiết · {L.reason || 'chưa ghi lý do'}{L.type === 'Nghỉ ốm' ? (L.cert ? ' · đã nộp giấy khám' : ' · giấy khám bổ sung sau') : ''}{prefs ? ` · giáo viên gợi ý dạy bù ${prefs} tiết` : ''}</p>
        </div>
        <Stepper phase={L.phase} />
        <details className="w-full text-[13px]">
          <summary className="inline-flex min-h-9 cursor-pointer items-center gap-1.5 font-semibold text-ink-2"><Icon n="book" size={15} />Căn cứ · {CITE.label}</summary>
          <p className="mt-1 rounded-lg bg-neutral-bg p-2.5 leading-snug text-ink-2">{CITE.text}</p>
        </details>
      </section>
      {s.role === 'head' && <HeadTasks />}
      {isBGH(s.role) && L.cancelReq && <CancelReq />}
      {isBGH(s.role) && L.returned && L.phase === 'submitted' && <Banner tone="neutral" title="Bạn đã trả gói cho tổ trưởng">Lý do: “{L.returned}”. Gói sẽ quay lại đây khi tổ trưởng sửa xong.</Banner>}
      {s.ui === 'agentError' && <Banner tone="danger" title="Trợ lý đang không phản hồi">Bảng bên dưới vẫn dùng được: bấm vào ô để chọn hoặc đổi người dạy thay bằng tay.</Banner>}
      <section className="surface p-3" aria-label="Thời khóa biểu tuần của người xin nghỉ">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2 px-1">
          <div><h3 className="text-[15px] font-bold">Tuần {weekLabel(1)} · giáo viên {tLabel(ABSENT)}</h3><p className="text-[13px] text-ink-2">Bấm vào ô có viền để xem và đổi phương án của tiết đó.</p></div>
          <Legend />
        </div>
        <Timetable fill={isBGH(s.role) && !(L.returned && L.phase === 'submitted') ? 560 : 430} mode="teacher" id={ABSENT} week={1} overlays={overlays} selected={selectedSlot} onSelect={openSlot} caption={`Thời khóa biểu tuần ${weekLabel(1)} của giáo viên xin nghỉ`} />
      </section>
      {isBGH(s.role) && !(L.returned && L.phase === 'submitted') && <DecisionBar edited={edited} excCount={exc.length} conflict={conflict} />}
      <PlanDialog canEdit={canEdit} />
    </div>
  )
}

/** Giáo viên xin hủy nghỉ sau khi đơn đã duyệt: phó hiệu trưởng đồng ý thì người dạy thay được báo không cần dạy. */
export function CancelReq() {
  const { s, d } = useStore()
  return (
    <Banner tone="pending" title={`${tLabel(ABSENT)} xin hủy nghỉ ${leaveDate(s)}`}
      action={<><Button v="secondary" onClick={() => d({ t: 'leave', v: { cancelReq: false } })}>Không đồng ý</Button><Button v="primary" icon="check" onClick={() => d({ t: 'leave', v: { cancelReq: false, withdrawn: true, phase: 'idle', held: [] } })}>Đồng ý hủy nghỉ</Button></>}>
      Đồng ý thì các tiết trở lại như cũ và người dạy thay được báo là không cần dạy nữa.
    </Banner>
  )
}

export function DecisionBar({ edited, excCount, conflict }: { edited: number; excCount: number; conflict: boolean }) {
  const { s, d } = useStore()
  const unused = unusedPrefs(s).length
  const act = useActions()
  const P = pkg(s)
  const exc = exceptionKeys(s)
  const subs = new Set(P.map((p) => effectivePlan(s, p.key)!).filter((p) => p.who).map((p) => p.who))
  const [ret, setRet] = useState<string | null>(null)
  const ok = P.length - excCount
  return (
    <div className="glass-float sticky bottom-4 z-30 rounded-[var(--radius-card)] p-3" role="region" aria-label="Duyệt gói phương án">
      {s.leave.phase === 'committed' ? (
        <div className="flex flex-wrap items-center gap-3"><Badge tone="committed">Đã duyệt lúc 08:35</Badge><p className="font-semibold">{s.leave.held.length ? `Đã chốt ${P.length - s.leave.held.length}/${P.length} tiết; ${s.leave.held.length} tiết chờ tổ trưởng chốt rồi tự báo giáo viên.` : `Gói ${P.length} tiết đã chốt. ${subs.size} giáo viên đã được báo.`}</p></div>
      ) : conflict ? (
        <Banner tone="pending" title="Người khác đã xử lý gói này" action={<Button v="primary" onClick={() => d({ t: 'patch', v: { ui: 'normal' } })}>Xem kết quả</Button>}>
          Một người khác trong Ban Giám hiệu đã duyệt gói của {tLabel(ABSENT)} lúc 08:31. Nút duyệt đã khóa để tránh duyệt hai lần.
        </Banner>
      ) : (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <div className="min-w-[260px] flex-1">
            <p className="font-bold">Gói của {tLabel(ABSENT)}: {P.length} tiết · {subs.size} giáo viên được bố trí</p>
            {excCount > 0 && <p className="mt-0.5 flex items-center gap-1.5 text-[13.5px] font-semibold text-warn-fg"><Icon n="warn" size={15} />{excCount} tiết chưa ổn ({exc.map((k) => { const c = findPP(s, k)!.cell; return `lớp ${c.class} ${periodLabel(c.period).toLowerCase()}` }).join(', ')}): sẽ giữ lại chờ tổ trưởng chốt, không báo giáo viên trước.</p>}
            <p className="text-[13px] text-ink-2">{edited > 0 ? `${edited} tiết đã chỉnh bởi bạn. ` : ''}{unused > 0 ? `${unused} giờ dạy bù giáo viên gợi ý không dùng; giáo viên sẽ được báo lý do. ` : ''}Thông báo đã gửi thì không thu hồi được.</p>
          </div>
          <Button v="secondary" icon="left" className="!min-h-11" onClick={() => setRet('')}>Trả lại cho tổ trưởng</Button>
          <Button v="primary" big icon="check" onClick={() => { d({ t: 'leave', v: { held: exc } }); act.commit() }}>{excCount > 0 ? `Duyệt ${ok} tiết, chờ tổ trưởng ${excCount} tiết` : 'Duyệt cả gói'}</Button>
        </div>
      )}
      {ret !== null && (
        <Dialog title="Trả gói lại cho tổ trưởng" onClose={() => setRet(null)}
          actions={<><Button v="secondary" onClick={() => setRet(null)}>Quay lại</Button><Button v="primary" disabled={!ret.trim()} onClick={() => { d({ t: 'leave', v: { returned: ret.trim(), edited: {} } }); setRet(null) }}>Gửi cho tổ trưởng</Button></>}>
          <label className="grid gap-1.5 text-[14px] font-semibold text-ink">Cần tổ trưởng sửa gì? (bắt buộc)
            <textarea rows={3} value={ret} onChange={(e) => setRet(e.target.value)} placeholder="Ví dụ: tiết 3 lớp 9B nên xếp người đúng môn Văn." className="rounded-xl border border-input-edge bg-white px-3 py-2 text-[14px] font-normal" />
          </label>
          <p className="mt-2 text-[13px] text-ink-2">Gói về mục việc cần làm của tổ trưởng. Giáo viên xin nghỉ chỉ thấy đơn "đang được bố trí lại", không thấy chi tiết.</p>
        </Dialog>
      )}
    </div>
  )
}
