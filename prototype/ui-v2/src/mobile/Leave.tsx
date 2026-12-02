import { isBGH } from '../data/types'
import { useState } from 'react'
import { Icon } from '../ui/Icon'
import { Badge, Banner, Button, EmptyState, Skeleton } from '../ui/kit'
import { Legend, Timetable } from '../ui/Timetable'
import { PlanCard } from '../web/PlanPanel'
import { CancelReq, DecisionBar, HeadTasks, Stepper } from '../web/LeaveView'
import { ABSENT } from '../data/scenario'
import { periodLabel } from '../data/dates'
import { SUBJECTS } from '../data/subjects'
import { tLabel } from '../data/school'
import { CITE } from '../state/transcript'
import { exceptionKeys, isException, leaveOverlays } from '../state/derive'
import { effectivePlan, leaveDate, leaveScope, pkg, useStore } from '../state/store'
import { useActions } from '../state/actions'
import { LeaveDetailDialog, leaveCards } from '../web/MyLeave'
import { OpenSlots, TodayStatus } from '../web/OpenSlots'

const KIND = { sub: 'Dạy thay', swap: 'Đổi tiết', makeup: 'Tự học · dạy bù' } as const

export function MLeave() {
  const { s, d } = useStore()
  const act = useActions()
  const L = s.leave
  const [open, setOpen] = useState<string | null>(L.selected)
  const canEdit = s.role === 'head' || isBGH(s.role)
  const exc = exceptionKeys(s)
  if (s.role === 'teacher' && s.ui !== 'loading' && s.ui !== 'empty' && !(L.phase === 'idle' && s.ui === 'agentError')) return <MMyLeave />
  if (s.ui === 'loading') return <div className="space-y-3"><Skeleton className="h-28" /><Skeleton className="h-64" /></div>
  if (L.phase === 'idle' || s.ui === 'empty') {
    return (
      <div className="space-y-3">
        {s.role === 'head' && <><OpenSlots /><TodayStatus /></>}
        {s.ui === 'agentError' && <Banner tone="danger" title="Trợ lý đang không phản hồi">Bạn vẫn xem được lịch và chọn người bằng tay.</Banner>}
        <EmptyState icon="inbox" title={isBGH(s.role) ? 'Chưa có gói nào chờ bạn duyệt' : 'Bạn chưa có đơn nghỉ nào'} text={s.role === 'teacher' ? 'Bấm "Hỏi trợ lý" rồi nói một câu, ví dụ "Em xin nghỉ thứ Ba tuần sau vì đi khám bệnh".' : 'Khi giáo viên gửi đơn, cả gói phương án sẽ hiện ở đây.'}
          action={s.ui === 'agentError' && s.role === 'teacher' ? <Button v="primary" big icon="edit" onClick={() => d({ t: 'leave', v: { phase: 'draft', text: 'Đơn tạo bằng tay', reason: '', detail: 'current' } })}>Tạo đơn thủ công</Button> : undefined} />
      </div>
    )
  }
  const drafting = L.phase === 'drafting'
  const conflict = s.ui === 'conflict' && isBGH(s.role) && L.phase === 'submitted'
  return (
    <div className={`space-y-3 ${isBGH(s.role) && L.phase === 'submitted' ? 'pb-56' : ''}`}>{/* chừa chỗ cho thanh duyệt dính phía dưới */}
      {s.role === 'head' && <><OpenSlots /><TodayStatus /></>}
      <section className="surface-solid space-y-2 p-3">
        <p className="text-xs font-bold uppercase tracking-wide text-ink-3">Đơn {L.type.toLowerCase()}</p>
        <h2 className="text-lg font-extrabold leading-snug">{tLabel(ABSENT)} · {leaveDate(s)}</h2>
        <p className="text-ink-2">{leaveScope(s).replace(/^./, (c) => c.toUpperCase())} · {pkg(s).length} tiết · lý do: {L.reason || 'chưa ghi'}</p>
        <Stepper phase={L.phase} />
        <details className="rounded-xl bg-neutral-bg p-2.5 text-[13.5px]"><summary className="flex min-h-11 cursor-pointer items-center gap-1.5 font-bold text-ink-2"><Icon n="book" size={15} />Căn cứ · {CITE.label}</summary><p className="mt-1 text-ink-2">{CITE.text}</p></details>
      </section>
      {s.role === 'head' && !drafting && <HeadTasks />}
      {isBGH(s.role) && L.cancelReq && <CancelReq />}
      {isBGH(s.role) && L.returned && L.phase === 'submitted' && <Banner tone="neutral" title="Bạn đã trả gói cho tổ trưởng">Lý do: “{L.returned}”.</Banner>}
      {s.ui === 'agentError' && <Banner tone="danger" title="Trợ lý đang không phản hồi">Bạn vẫn chọn hoặc đổi người bằng tay bên dưới.</Banner>}
      {drafting ? (
        <section className="surface-solid space-y-2 p-3" aria-busy="true"><p className="font-bold text-pending">Trợ lý đang tìm người…</p><Skeleton className="h-16" /><Skeleton className="h-16" /><Skeleton className="h-16" /><Skeleton className="h-16" /></section>
      ) : (
        <ol className="space-y-2" aria-label={`Cả gói ${pkg(s).length} tiết`}>
          {pkg(s).map((p, i) => {
            const e = effectivePlan(s, p.key)!
            const ex = isException(e) && !L.edited[p.key]
            const isOpen = open === p.key
            return (
              <li key={p.key} className={`surface-solid overflow-hidden ${ex ? 'cell-pending' : ''}`}>
                <button type="button" aria-expanded={isOpen} onClick={() => { setOpen(isOpen ? null : p.key); d({ t: 'leave', v: { selected: p.key } }) }} className="flex min-h-16 w-full items-center gap-3 px-3 py-2 text-left">
                  <span className="grid size-8 shrink-0 place-items-center rounded-full bg-ink text-sm font-bold text-white">{i + 1}</span>
                  <span className="min-w-0 flex-1">
                    <span className="flex items-center gap-1.5 text-[15px] font-bold leading-tight"><span className="inline-block size-3 rounded-sm" style={{ background: p.cell.subject ? SUBJECTS[p.cell.subject].bg : '#ccc' }} aria-hidden />{p.cell.class} · {periodLabel(p.cell.period)} · {p.cell.subject ? SUBJECTS[p.cell.subject].short : ''}</span>
                    <span className="block text-[14px] leading-snug text-ink-2">{KIND[e.kind]}: {e.kind === 'makeup' ? 'dạy bù' : tLabel(e.who)}</span>
                    <span className="mt-0.5 flex flex-wrap gap-1">
                      <Badge tone={L.phase === 'committed' ? 'committed' : ex ? 'pending' : 'proposed'}>{L.phase === 'committed' ? 'Đã chốt' : ex ? 'Cần xem' : 'Đề xuất'}</Badge>
                      {L.edited[p.key] && <Badge tone="info" icon="edit">Đã chỉnh</Badge>}
                    </span>
                  </span>
                  <Icon n="down" className={isOpen ? 'rotate-180' : ''} />
                </button>
                {isOpen && (
                  <div className="space-y-2 border-t border-line bg-neutral-bg p-2">
                    {p.plans.map((pl) => {
                      const shown = pl.kind === e.kind ? e : pl
                      return <PlanCard key={pl.id} plan={shown} recommended={p.recommended === pl.kind} chosen={pl.kind === e.kind} canEdit={canEdit} compact onChoose={() => d({ t: 'choose', key: p.key, plan: pl.id })} />
                    })}
                    {canEdit && e.kind === 'sub' && (
                      <fieldset><legend className="mb-1 px-1 text-[13px] font-bold">Đổi người dạy thay</legend>
                        <div className="divide-y divide-line overflow-hidden rounded-xl bg-white ring-1 ring-line">{p.candidates.slice(0, 4).map((c) => (
                          <button key={c.id} type="button" aria-pressed={e.who === c.id} onClick={() => d({ t: 'override', key: p.key, who: c.id })} className={`flex min-h-12 w-full items-start gap-2 px-3 py-2 text-left ${e.who === c.id ? 'bg-neutral-bg' : ''}`}>
                            <span className="mt-0.5 grid size-5 shrink-0 place-items-center rounded-full border-2 border-ink">{e.who === c.id && <span className="size-2.5 rounded-full bg-ink" />}</span>
                            <span><span className="block text-[14px] font-bold">{tLabel(c.id)}</span><span className="block text-[13px] text-ink-2">{[...c.reasons.slice(0, 2), ...c.warnings].join(' · ')}</span></span>
                          </button>))}</div></fieldset>
                    )}
                    {!canEdit && <p className="px-1 text-[13px] text-ink-2">Chỉ tổ trưởng và Phó hiệu trưởng được sửa. Bạn chỉ xem.</p>}
                  </div>
                )}
              </li>
            )
          })}
        </ol>
      )}
      {!drafting && (
        <details className="surface-solid p-3"><summary className="flex min-h-11 cursor-pointer items-center gap-2 font-bold"><Icon n="calendar" size={18} />Xem trên thời khóa biểu tuần sau</summary>
          <div className="mt-2 space-y-2"><Legend /><Timetable compact mode="teacher" id={ABSENT} week={1} overlays={leaveOverlays(s)} caption="Thời khóa biểu tuần sau của giáo viên xin nghỉ" /></div></details>
      )}
      {/* Thanh hành động dính, nằm trên thanh điều hướng */}
      {!drafting && (
        <div className="fixed inset-x-0 bottom-[84px] z-20 px-4">
          {s.role === 'teacher' && L.phase === 'draft' && <Button v="primary" big icon="send" className="w-full shadow-xl" disabled={!pkg(s).length} onClick={act.submit}>Gửi đơn ({pkg(s).length} tiết)</Button>}
          {s.role === 'teacher' && L.phase === 'submitted' && <div className="rounded-2xl bg-white p-3 shadow-xl"><Badge tone="pending" icon="clock">Chờ Ban Giám hiệu duyệt</Badge></div>}
          {isBGH(s.role) && L.phase === 'submitted' && !conflict && !L.returned && <DecisionBar edited={Object.values(L.edited).filter(Boolean).length} excCount={exc.length} conflict={false} />}
          {conflict && <Banner tone="pending" title="Người khác đã xử lý gói này" action={<Button v="primary" className="!min-h-11" onClick={() => d({ t: 'patch', v: { ui: 'normal' } })}>Xem</Button>}>Đã duyệt lúc 08:31.</Banner>}
          {L.phase === 'committed' && (isBGH(s.role) || s.role === 'teacher') && <div className="rounded-2xl bg-white p-3 shadow-xl"><Badge tone="committed">Đã duyệt lúc 08:35</Badge></div>}
        </div>
      )}
    </div>
  )
}

/** Điện thoại, người xin nghỉ: danh sách đơn (không 3D trên màn nhỏ); chạm để mở chi tiết dạng sheet. */
function MMyLeave() {
  const { s, d } = useStore()
  const cards = leaveCards(s).slice().reverse()
  return (
    <div className="space-y-3">
      <h2 className="on-bg text-lg font-semibold">Đơn của tôi</h2>
      <ul className="space-y-2" aria-label="Các đơn nghỉ của bạn">
        {cards.map((c) => {
          const busy = c.id === 'new' || (c.id === 'current' && s.leave.phase === 'drafting')
          const body = (
            <>
              <span className="min-w-0 flex-1">
                <span className="block text-xs font-semibold uppercase tracking-wide text-ink-2">{c.type}</span>
                <span className="block text-[16px] font-semibold text-ink">{c.id === 'new' ? 'Nói với trợ lý để soạn đơn' : c.date}</span>
                {c.id !== 'new' && <span className="block text-[13.5px] text-ink-2">{c.periods} tiết · {c.reason}</span>}
                <span className="mt-1.5 flex flex-wrap gap-1.5"><Badge tone={c.tone}>{c.status}</Badge>{c.sample && <Badge tone="neutral">Dữ liệu mẫu</Badge>}</span>
              </span>
              {!busy && <Icon n="right" className="shrink-0 text-ink-2" />}
            </>
          )
          return (
            <li key={c.id} className={`surface-solid overflow-hidden ${c.id === 'current' ? 'ring-[3px] ring-ink' : ''}`}>
              {busy ? <div className="flex items-center gap-3 p-3">{body}</div>
                : <button type="button" onClick={() => d({ t: 'leave', v: { detail: c.id } })} className="flex min-h-16 w-full items-center gap-3 p-3 text-left">{body}</button>}
            </li>
          )
        })}
      </ul>
      <Button v="secondary" icon="clock" className="w-full !min-h-11" onClick={() => d({ t: 'patch', v: { view: 'inbox' } })}>Đơn cũ hơn: xem ở Lịch sử</Button>
      <LeaveDetailDialog sheet />
    </div>
  )
}
