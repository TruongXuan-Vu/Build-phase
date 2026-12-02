import { isBGH } from '../data/types'
import { ABSENT, COVER_REQ, TODAY_ABSENT, TODAY_COMMITTED, TODAY_PKG, openSlots } from '../data/scenario'
import { DAY_NAMES, periodLabel } from '../data/dates'
import { tLabel, SELF } from '../data/school'
import type { SubjectId } from '../data/types'
import { coverOpen, effectivePlan, isException, pkg, type State, type View } from './store'

export type Status = 'pending' | 'proposed' | 'committed'
export interface Overlay {
  status: Status
  label: string
  note?: string
  ghost?: { subject: SubjectId | null; text: string } // nội dung ô sau thay đổi
  edited?: boolean
  short?: string // chữ ngắn trong nhãn trạng thái của ô (thay cho "Đề xuất"/"Cần người")
}
export const ovKey = (mode: 'class' | 'teacher', id: string, day: number, period: number) => `${mode}:${id}|${day}|${period}`
const when = (d: number, p: number) => `${DAY_NAMES[d]} ${periodLabel(p).toLowerCase()}`

export { isException } from './store'
export const exceptionKeys = (s: State) => pkg(s).filter((p) => isException(effectivePlan(s, p.key)) && !s.leave.edited[p.key]).map((p) => p.key)

function put(m: Map<string, Overlay>, k: string, o: Overlay) { m.set(k, o) }

/** Ô cần chú ý trên thời khóa biểu theo trạng thái đơn xin nghỉ của kịch bản. */
export function leaveOverlays(s: State): Map<string, Overlay> {
  const m = new Map<string, Overlay>()
  const ph = s.leave.phase
  if (ph === 'idle') return m
  // Người xin nghỉ không thấy ai dạy thay mình trước khi đơn được duyệt: chỉ thấy các tiết của mình đang chờ.
  if (s.role === 'teacher' && ph !== 'committed') {
    for (const pp of pkg(s)) put(m, ovKey('teacher', ABSENT, pp.cell.day, pp.cell.period), { status: 'pending', label: ph === 'draft' || ph === 'drafting' ? 'Nghỉ · chưa gửi' : 'Nghỉ · chờ duyệt', short: ph === 'submitted' ? 'Chờ duyệt' : 'Chưa gửi' })
    return m
  }
  for (const pp of pkg(s)) {
    const c = pp.cell
    const plan = effectivePlan(s, pp.key)!
    const exc = isException(plan) && !s.leave.edited[pp.key]
    const held = ph === 'committed' && s.leave.held.includes(pp.key) // phó hiệu trưởng giữ lại, chờ tổ trưởng chốt
    if (held && s.role === 'teacher') { put(m, ovKey('teacher', ABSENT, c.day, c.period), { status: 'pending', label: 'Nghỉ · chờ tổ trưởng chốt người', short: 'Chờ chốt' }); continue }
    const status: Status = ph === 'drafting' ? 'pending' : ph === 'committed' && !held ? 'committed' : exc ? 'pending' : 'proposed'
    const edited = !!s.leave.edited[pp.key]
    const A = ABSENT
    if (ph === 'drafting') {
      put(m, ovKey('class', c.class, c.day, c.period), { status, label: 'Cần người' })
      put(m, ovKey('teacher', A, c.day, c.period), { status, label: 'Nghỉ · cần người' })
      continue
    }
    const note = exc ? 'Cần tổ trưởng xem' : undefined
    if (plan.kind === 'sub') {
      const t = tLabel(plan.who)
      put(m, ovKey('class', c.class, c.day, c.period), { status, label: `${t} thay`, note, edited, ghost: { subject: c.subject, text: `${t} thay` } })
      put(m, ovKey('teacher', A, c.day, c.period), { status, label: `Nghỉ · ${t} dạy thay`, short: exc ? `${t} · cần xem` : `${t} thay`, edited })
      put(m, ovKey('teacher', plan.who, c.day, c.period), { status, label: `Thay lớp ${c.class}`, edited, ghost: { subject: c.subject, text: `Thay ${c.class}` } })
    } else if (plan.kind === 'swap' && plan.swap) {
      const w = plan.swap
      const lab = `Đổi tiết · ${tLabel(w.partner)}`
      put(m, ovKey('class', c.class, c.day, c.period), { status, label: lab, edited, ghost: { subject: w.partnerSubject, text: `${tLabel(w.partner)} dạy` } })
      put(m, ovKey('class', c.class, w.day, w.period), { status, label: `Đổi từ ${when(c.day, c.period)}`, edited, ghost: { subject: c.subject, text: `${tLabel(A)} dạy` } })
      put(m, ovKey('teacher', A, c.day, c.period), { status, label: `Nghỉ · đổi tiết với ${tLabel(w.partner)}`, short: `Đổi · ${tLabel(w.partner)}`, edited })
      put(m, ovKey('teacher', A, w.day, w.period), { status, label: `Đổi từ ${when(c.day, c.period)}`, short: 'Dạy đổi', edited, ghost: { subject: c.subject, text: `Lớp ${c.class}` } })
      put(m, ovKey('teacher', w.partner, c.day, c.period), { status, label: 'Đổi tiết', edited, ghost: { subject: w.partnerSubject, text: `Lớp ${c.class}` } })
      put(m, ovKey('teacher', w.partner, w.day, w.period), { status, label: `Chuyển sang ${when(c.day, c.period)}`, edited })
    } else {
      const mk = plan.makeup
      put(m, ovKey('class', c.class, c.day, c.period), { status, label: 'Tự học có người coi', edited, ghost: { subject: null, text: plan.who ? `${tLabel(plan.who)} coi lớp` : 'Tự học' } })
      put(m, ovKey('teacher', A, c.day, c.period), { status, label: mk ? `Nghỉ · tự học, dạy bù ${(mk.week ?? 1) === 2 ? 'tuần sau, ' : ''}${when(mk.day, mk.period)}` : 'Nghỉ · tự học, dạy bù sau', short: 'Tự học · bù', edited })
      if (mk && (mk.week ?? 1) === 1) { // dạy bù tuần sau không vẽ lên lưới tuần này
        put(m, ovKey('class', c.class, mk.day, mk.period), { status, label: 'Dạy bù', edited, ghost: { subject: c.subject, text: `${tLabel(A)} dạy bù` } })
        put(m, ovKey('teacher', A, mk.day, mk.period), { status, label: 'Dạy bù', short: 'Dạy bù', edited, ghost: { subject: c.subject, text: `Lớp ${c.class}` } })
      }
      if (plan.who) put(m, ovKey('teacher', plan.who, c.day, c.period), { status, label: `Coi lớp ${c.class}`, edited, ghost: { subject: null, text: `Coi ${c.class}` } })
    }
  }
  return m
}

/** Ca hôm nay (thứ Tư 02/12/2026): giáo viên nghỉ ốm đã được duyệt, hai tiết đã chốt và một tiết chưa. */
export function todayOverlays(s?: State): Map<string, Overlay> {
  const m = new Map<string, Overlay>()
  if (s) coverOverlays(s, m)
  for (const pp of TODAY_PKG) {
    const done = TODAY_COMMITTED.has(pp.key) && !s?.noshow[pp.key]
    const plan = pp.plans.find((p) => p.kind === pp.recommended) ?? pp.plans[0]
    const c = pp.cell
    if (done) {
      const t = plan.kind === 'sub' ? `${tLabel(plan.who)} thay` : plan.kind === 'swap' ? `Đổi tiết · ${tLabel(plan.who)}` : 'Tự học'
      put(m, ovKey('class', c.class, c.day, c.period), { status: 'committed', label: t })
      put(m, ovKey('teacher', TODAY_ABSENT, c.day, c.period), { status: 'committed', label: 'Nghỉ ốm' })
    } else if (s?.picks[pp.key]) {
      put(m, ovKey('class', c.class, c.day, c.period), { status: 'committed', label: s.picks[pp.key] === SELF ? 'Tự học · cần dạy bù' : `${tLabel(s.picks[pp.key])} thay` })
      put(m, ovKey('teacher', TODAY_ABSENT, c.day, c.period), { status: 'committed', label: 'Nghỉ ốm' })
    } else {
      put(m, ovKey('class', c.class, c.day, c.period), { status: 'pending', label: 'Chưa có người' })
      put(m, ovKey('teacher', TODAY_ABSENT, c.day, c.period), { status: 'pending', label: 'Nghỉ · chưa chốt' })
    }
  }
  return m
}

/** Giờ dạy bù giáo viên gợi ý có được dùng không; nếu không, lý do để BÁO LẠI cho giáo viên khi đơn được duyệt. */
export function prefOutcome(s: State, key: string): { used: boolean; reason?: string } | null {
  const pref = s.leave.pref[key]
  if (!pref) return null
  const e = effectivePlan(s, key)!
  const [w, d, p] = pref.split('|').map(Number)
  if (e.kind === 'makeup' && e.makeup && (e.makeup.week ?? 1) === w && e.makeup.day === d && e.makeup.period === p) return { used: true }
  if (e.kind === 'sub') return { used: false, reason: `Đã có ${tLabel(e.who)} dạy thay nên lớp không mất tiết, không cần dạy bù.` }
  if (e.kind === 'swap' && e.swap) return { used: false, reason: `Đổi tiết với ${tLabel(e.swap.partner)} nên lớp không mất tiết; bạn dạy lớp này ${when(e.swap.day, e.swap.period)}.` }
  return { used: false, reason: e.makeup ? `Người duyệt chọn giờ dạy bù khác: ${(e.makeup.week ?? 1) === 2 ? 'tuần sau, ' : ''}${when(e.makeup.day, e.makeup.period)}.` : 'Người duyệt để dạy bù sau, chưa chốt giờ.' }
}
export const unusedPrefs = (s: State) => pkg(s).filter((p) => prefOutcome(s, p.key)?.used === false).map((p) => p.key)

/** Yêu cầu dạy thay gửi tới giáo viên (tuần này, Thứ Năm): hiện trên lịch của giáo viên, của lớp và của tổ trưởng. */
function coverOverlays(s: State, m: Map<string, Overlay>) {
  const { cell: c, day, from } = COVER_REQ
  const r = s.cover.reply
  if (r === 'declined' || r === 'exempt') {
    const pk = s.picks.coverReq, ask = s.asks.coverReq
    put(m, ovKey('class', c.class, day, c.period), pk ? { status: 'committed', label: `${tLabel(pk)} thay`, short: `${tLabel(pk)} thay` } : ask ? { status: 'proposed', label: `Đã phân công ${tLabel(ask)}, chờ xác nhận`, short: 'Chờ xác nhận' } : { status: 'pending', label: 'Cần phân công người khác', short: 'Cần người khác' })
    return
  }
  const ghost = { subject: c.subject, text: `Lớp ${c.class} · dạy thay` }
  put(m, ovKey('teacher', ABSENT, day, c.period), r === 'accepted'
    ? { status: 'committed', label: `Dạy thay ${tLabel(from)}`, short: 'Dạy thay', ghost }
    : { status: 'proposed', label: `Được phân công dạy thay ${tLabel(from)}, chờ bạn xác nhận`, short: 'Chờ xác nhận', ghost })
  put(m, ovKey('class', c.class, day, c.period), r === 'accepted'
    ? { status: 'committed', label: `${tLabel(ABSENT)} thay`, short: `${tLabel(ABSENT)} thay` }
    : { status: 'proposed', label: `Chờ ${tLabel(ABSENT)} nhận`, short: 'Chờ nhận' })
}

/** Chuông: CHỈ đếm việc còn phải làm hoặc kết quả chưa xem (xử lý / xem xong thì số giảm), kèm trang nên mở. */
export function bell(s: State): { n: number; target: View } {
  const L = s.leave, ph = L.phase
  if (s.ui === 'empty') return { n: 0, target: 'inbox' }
  if (s.role === 'teacher') {
    const cover = s.cover.reply === 'pending' && s.ui !== 'conflict' ? 1 : 0
    const result = ph === 'committed' && !s.seen.result ? 1 : 0
    const mk = makeupTodo(s) ? 1 : 0
    return { n: cover + result + mk, target: cover || mk ? 'approve' : result ? 'leave' : 'inbox' }
  }
  if (s.role === 'head') {
    const slots = s.ui === 'conflict' ? 0 : openSlots(coverOpen(s), s.noshow).filter((x) => !s.picks[x.key] && !s.asks[x.key]).length
    const pack = ph === 'submitted' && (L.returned || exceptionKeys(s).length) ? 1 : ph === 'committed' && L.held.length ? 1 : 0
    const n = slots + pack
    return { n, target: n ? 'leave' : 'inbox' }
  }
  if (isBGH(s.role)) {
    const n = (ph === 'submitted' && !L.returned && s.ui !== 'conflict' ? 1 : 0) + (L.cancelReq ? 1 : 0)
    return { n, target: n ? 'leave' : 'inbox' }
  }
  return { n: 0, target: 'inbox' }
}

/** Tiết dạy bù sau khi đơn đã duyệt: chưa hẹn giờ (giáo viên cần hẹn), đã hẹn, đã dạy bù. */
export function makeupRows(s: State) {
  if (s.leave.phase !== 'committed') return []
  return pkg(s).filter((p) => effectivePlan(s, p.key)?.kind === 'makeup' && !s.leave.held.includes(p.key)).map((p) => {
    const mk = effectivePlan(s, p.key)!.makeup
    return { pp: p, slot: mk ? `${mk.week ?? 1}|${mk.day}|${mk.period}` : null, done: s.leave.makeupDone.includes(p.key) }
  })
}
export const makeupTodo = (s: State) => makeupRows(s).filter((r) => !r.slot).length
/** Số tiết chưa có ghi chú bàn giao (người nghỉ viết cho người dạy thay). */
export const handoverMissing = (s: State) => (s.leave.phase === 'idle' || s.leave.phase === 'drafting' ? 0 : pkg(s).filter((p) => !s.leave.handover[p.key]?.trim()).length)
