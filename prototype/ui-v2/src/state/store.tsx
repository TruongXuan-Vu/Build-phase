import { createContext, useContext, useMemo, useReducer, type Dispatch, type ReactNode } from 'react'
import { ABSENT, LEAVE_DAY, PACKAGE, LEAVE_TEXT, TODAY_PKG, TODAY_ABSENT, TODAY_COMMITTED, makeupOptions, parseSlot } from '../data/scenario'
import { DAY_NAMES, dateOf, fmt, periodLabel } from '../data/dates'
import { buildPackage, type Plan, type PeriodPlan } from '../data/planner'
import { tLabel } from '../data/school'
import type { Day, Role } from '../data/types'

export type View = 'overview' | 'timetable' | 'leave' | 'approve' | 'inbox' | 'report' | 'import' | 'audit' // inbox = trang "Lịch sử"; approve = "Đơn cần duyệt" của giáo viên
export type LeavePhase = 'idle' | 'drafting' | 'draft' | 'submitted' | 'committed'
export type UiState = 'normal' | 'loading' | 'empty' | 'agentError' | 'conflict'
export type PlansMode = 'cover' | 'flat'
export type ImportPhase = 'idle' | 'reading' | 'review' | 'applied'
/** Trả lời của giáo viên cho yêu cầu dạy thay (COVER_REQ). */
export type CoverReply = 'pending' | 'accepted' | 'declined' | 'exempt' // exempt: đã nhận rồi xin miễn (có việc đột xuất)

export interface State {
  role: Role
  view: View
  ui: UiState
  plans: PlansMode
  instant: boolean
  tt: { mode: 'class' | 'teacher'; subject: string; week: number; peek: string | null } // peek: lớp giáo viên đang xem (null = lịch của mình)
  leave: {
    phase: LeavePhase
    text: string
    choice: Record<string, string> // pkey -> plan id
    override: Record<string, string> // pkey -> người được chọn lại (kế hoạch dạy thay)
    edited: Record<string, boolean>
    selected: string | null
    log: { at: string; text: string }[]
    pref: Record<string, string> // pkey -> giờ dạy bù giáo viên gợi ý ("ngày|tiết")
    makeupAt: Record<string, string> // pkey -> giờ dạy bù người duyệt chọn theo gợi ý ("ngày|tiết")
    detail: string | null // đơn đang mở popup chi tiết (trang của giáo viên)
    planOpen: boolean // popup phương án của tiết đang chọn (trang duyệt)
    prefNote: Record<string, string> // pkey -> chú thích người duyệt gõ kèm lý do tự suy khi không dùng giờ gợi ý
    // Nội dung đơn giáo viên sửa được ở bản nháp
    day: Day // ngày nghỉ trong tuần sau (tuần 1)
    off: string[] // pkey các tiết của ngày đó KHÔNG xin nghỉ (rỗng = cả ngày)
    type: string
    reason: string
    cert: string | null // tên file giấy khám đã nộp
    withdrawn: boolean // giáo viên đã rút đơn (hoặc hủy nghỉ được đồng ý)
    cancelReq: boolean // đơn đã duyệt, giáo viên xin hủy nghỉ, chờ phó hiệu trưởng
    returned: string | null // phó hiệu trưởng trả gói cho tổ trưởng, kèm lý do
    held: string[] // pkey phó hiệu trưởng giữ lại chờ tổ trưởng chốt khi duyệt phần còn lại
    handover: Record<string, string> // pkey -> ghi chú bàn giao người nghỉ viết cho người dạy thay
    handoverDraft: boolean // ghi chú đang là bản nháp trợ lý tách từ giáo án, chưa lưu
    makeupDone: string[] // pkey các tiết đã dạy bù xong
    approver: 'vice' | 'principal' // người trong Ban Giám hiệu đã duyệt
  }
  agent: { working: boolean; steps: string[]; done: number }
  extra: { id: number; from: 'user' | 'agent'; text: string }[]
  cover: { reply: CoverReply; reason: string; asking: boolean } // asking: đang mở hộp chọn lý do từ chối
  imp: { phase: ImportPhase; progress: number; answers: Record<string, string>; replan: boolean; files: number }
  inboxSel: string | null
  picks: Record<string, string> // tổ trưởng PHÂN CÔNG người cho tiết gấp (OpenSlot.key -> giáo viên)
  asks: Record<string, string> // tổ trưởng GỬI LỜI NHỜ cho tiết chưa gấp, chờ người đó trả lời
  seen: Record<string, boolean> // thông báo đã xem (chuông chỉ đếm việc chưa xem / chưa xử lý)
  chatOpen: boolean // mobile: bottom sheet
  authed: boolean // đã đăng nhập (mặc định có, ?login=1 để xem màn đăng nhập)
  memory: Record<Role, string[]> // điều trợ lý ghi nhớ về người dùng (một cuộc trò chuyện liên tục, không có "phiên mới")
  confirm: { act: string; text: string } | null // trợ lý hỏi xác nhận trước việc báo cho người khác / không hoàn tác được
  noshow: Record<string, boolean> // tổ trưởng báo người dạy thay không có mặt (tiết hôm nay quay lại "cần người")
  dataChange: 'none' | 'proposed' | 'applied' // quản trị sửa dữ liệu qua trợ lý sau khi đã nạp
}

/** Trợ lý nhớ về giáo viên (ví dụ; backend sẽ tự rút ra từ các lần trò chuyện và người dùng xóa được). */
export const HANDOVER_SAMPLE = (cls: string) => `Lớp ${cls}: tiếp bài đang học trong sách giáo khoa, cho học sinh làm bài tập cuối bài; thu vở cuối tiết để trên bàn giáo viên.`
export const MEMORY_DEFAULT: Record<Role, string[]> = {
  teacher: ['Bạn dạy Ngữ văn và Nội dung giáo dục địa phương, khối 6 đến 9', 'Bạn thường gợi ý dạy bù vào buổi chiều', 'Bạn muốn được nhắc nộp giấy khám sau khi nghỉ ốm'],
  head: ['Tổ Ngữ văn ưu tiên người cùng khối khi dạy thay', 'Bạn muốn được báo ngay khi có tiết hôm nay chưa có người'],
  vice: ['Bạn duyệt đơn vào khoảng 8 giờ sáng', 'Bạn muốn thấy trước tiết nào chưa đúng chuyên môn'],
  principal: ['Bạn muốn báo cáo tuần gửi vào sáng thứ Hai'],
  admin: ['Trường có một cơ sở; thời khóa biểu học kỳ I nạp ngày 07/12/2026'],
}
const initChoice = () => Object.fromEntries(PACKAGE.map((p) => [p.key, p.recommended === 'sub' ? p.plans[0].id : p.recommended])) as Record<string, string>

export const initialState: State = {
  role: 'teacher', view: 'overview', ui: 'normal', plans: 'cover', instant: false,
  tt: { mode: 'class', subject: TODAY_PKG[0].cell.class, week: 0, peek: null },
  leave: { phase: 'idle', text: '', choice: initChoice(), override: {}, edited: {}, selected: null, log: [], pref: {}, makeupAt: {}, detail: null, planOpen: false, prefNote: {},
    day: LEAVE_DAY, off: [], type: 'Nghỉ ốm', reason: 'đi khám bệnh', cert: null, withdrawn: false, cancelReq: false, returned: null, held: [], handover: {}, handoverDraft: false, makeupDone: [], approver: 'vice' },
  agent: { working: false, steps: [], done: 0 },
  extra: [],
  cover: { reply: 'pending', reason: '', asking: false },
  imp: { phase: 'idle', progress: 0, answers: {}, replan: true, files: 0 },
  inboxSel: null,
  picks: {},
  asks: {},
  seen: {},
  chatOpen: false,
  authed: true,
  memory: MEMORY_DEFAULT,
  confirm: null,
  noshow: {},
  dataChange: 'none',
}

export type Action =
  | { t: 'patch'; v: Partial<State> }
  | { t: 'role'; role: Role }
  | { t: 'leave'; v: Partial<State['leave']> }
  | { t: 'agent'; v: Partial<State['agent']> }
  | { t: 'choose'; key: string; plan: string }
  | { t: 'override'; key: string; who: string }
  | { t: 'makeupAt'; key: string; slot: string }
  | { t: 'say'; from: 'user' | 'agent'; text: string }
  | { t: 'cover'; v: Partial<State['cover']> }
  | { t: 'imp'; v: Partial<State['imp']> }
  | { t: 'tt'; v: Partial<State['tt']> }

function reducer(s: State, a: Action): State {
  switch (a.t) {
    case 'patch': {
      const n = { ...s, ...a.v }
      // Giáo viên mở "Đơn của tôi" sau khi đơn được duyệt = đã xem kết quả; chuông không đếm nữa
      if (n.role === 'teacher' && n.view === 'leave' && n.leave.phase === 'committed' && !n.seen.result) n.seen = { ...n.seen, result: true }
      return n
    }
    case 'role': return { ...s, role: a.role, view: defaultView(a.role), extra: [], chatOpen: false, confirm: null }
    case 'leave': return { ...s, leave: { ...s.leave, ...a.v } }
    case 'agent': return { ...s, agent: { ...s.agent, ...a.v } }
    case 'choose': return { ...s, leave: { ...s.leave, choice: { ...s.leave.choice, [a.key]: a.plan }, edited: { ...s.leave.edited, [a.key]: true }, override: a.plan === 'sub' ? s.leave.override : omit(s.leave.override, a.key), makeupAt: omit(s.leave.makeupAt, a.key) } }
    case 'override': return { ...s, leave: { ...s.leave, choice: { ...s.leave.choice, [a.key]: 'sub' }, override: { ...s.leave.override, [a.key]: a.who }, edited: { ...s.leave.edited, [a.key]: true } } }
    case 'makeupAt': return { ...s, leave: { ...s.leave, choice: { ...s.leave.choice, [a.key]: 'makeup' }, makeupAt: { ...s.leave.makeupAt, [a.key]: a.slot }, override: omit(s.leave.override, a.key), edited: { ...s.leave.edited, [a.key]: true } } }
    case 'say': return { ...s, extra: [...s.extra, { id: s.extra.length + 1, from: a.from, text: a.text }] }
    case 'cover': return { ...s, cover: { ...s.cover, ...a.v } }
    case 'imp': return { ...s, imp: { ...s.imp, ...a.v } }
    case 'tt': return { ...s, tt: { ...s.tt, ...a.v } }
  }
}
const omit = (o: Record<string, string>, k: string) => Object.fromEntries(Object.entries(o).filter(([x]) => x !== k))
/** Tiết dạy thay của giáo viên quay lại cho tổ trưởng: từ chối, hoặc đã xác nhận rồi xin miễn. */
export const coverOpen = (s: State) => s.cover.reply === 'declined' || s.cover.reply === 'exempt'
export const defaultView = (r: Role): View => (r === 'admin' ? 'import' : 'overview')

// ---------------- đơn nghỉ theo nội dung giáo viên đã sửa ----------------
const pkgCache = new Map<Day, PeriodPlan[]>([[LEAVE_DAY, PACKAGE]])
/** Các tiết của người xin nghỉ trong một ngày của tuần sau, kèm phương án (tính một lần mỗi ngày). */
export function packageFor(day: Day): PeriodPlan[] {
  let p = pkgCache.get(day)
  if (!p) { p = buildPackage(ABSENT, day); pkgCache.set(day, p) }
  return p
}
/** Các tiết thật sự xin nghỉ (bỏ các tiết giáo viên bỏ chọn). */
export const pkg = (s: State) => packageFor(s.leave.day).filter((p) => !s.leave.off.includes(p.key))
export const findPP = (s: State, key: string | null) => pkg(s).find((p) => p.key === key)
export const leaveDate = (s: State) => `${DAY_NAMES[s.leave.day]} ${fmt(dateOf(1, s.leave.day))}`
export const leaveScope = (s: State) => {
  const all = packageFor(s.leave.day), n = pkg(s).length
  if (n === all.length) return 'cả ngày'
  const m = pkg(s).every((p) => p.cell.period <= 5), c = pkg(s).every((p) => p.cell.period > 5)
  return m && all.some((p) => p.cell.period > 5) ? 'buổi sáng' : c && all.some((p) => p.cell.period <= 5) ? 'buổi chiều' : `${n}/${all.length} tiết trong ngày`
}

/** Tiết ngoại lệ: người dạy thay có cảnh báo hoặc không đúng chuyên môn (tổ trưởng cần xem). */
export function isException(plan: Plan | undefined): boolean {
  if (!plan || plan.kind !== 'sub') return false
  return plan.warnings.length > 0 || !plan.reasons.some((r) => r.startsWith('Đúng chuyên môn') || r.startsWith('Đang đứng lớp'))
}

/** Phương án đang có hiệu lực cho một tiết (sau khi người duyệt chỉnh). */
export function effectivePlan(s: State, key: string): Plan | undefined {
  const pp = findPP(s, key)
  if (!pp) return undefined
  const base = pp.plans.find((p) => p.id === s.leave.choice[key]) ?? (pp.recommended === 'sub' ? pp.plans[0] : pp.plans.find((p) => p.kind === pp.recommended)) ?? pp.plans[0]
  const who = s.leave.override[key]
  if (base.kind === 'sub' && who) {
    const c = pp.candidates.find((x) => x.id === who)
    return { ...base, id: 'sub', who, title: `${tLabel(who)} dạy thay`, reasons: c?.reasons.slice(0, 4) ?? base.reasons, warnings: c?.warnings ?? [], effect: 'Giáo viên được chọn thêm 1 tiết' }
  }
  const at = s.leave.makeupAt[key]
  if (base.kind === 'makeup' && at === 'none') return { ...base, makeup: null, title: 'Tự học có người coi, dạy bù sau (chưa có giờ)' } // không tìm được giờ trống: giáo viên hẹn sau
  if (base.kind === 'makeup' && at) {
    const { week, day, period } = parseSlot(at)
    const w = `${DAY_NAMES[day]} ${fmt(dateOf(week, day))}, ${periodLabel(period).toLowerCase()}`
    return { ...base, makeup: { day, period, week }, title: `Tự học có người coi, dạy bù ${w}`, reasons: [base.reasons[0], `Giờ dạy bù do ${tLabel(ABSENT)} gợi ý; lớp ${pp.cell.class} và giáo viên cùng trống`], warnings: [], effect: 'Học sinh học bù, không mất tiết' }
  }
  return base
}

// ---------------- liên kết sâu ----------------
const ROLES: Role[] = ['teacher', 'head', 'vice', 'principal', 'admin']
const VIEWS: View[] = ['overview', 'timetable', 'leave', 'approve', 'inbox', 'report', 'import', 'audit']
function fromUrl(): State {
  const q = new URLSearchParams(location.search)
  // role=cover (cũ) = giáo viên được phân công dạy thay: nay là giáo viên bình thường
  const role = (ROLES.includes(q.get('role') as Role) ? q.get('role') : 'teacher') as Role
  let s: State = { ...initialState, role, view: defaultView(role), instant: q.get('instant') === '1' }
  const view = q.get('view') as View
  if (VIEWS.includes(view)) s.view = view
  const flow = q.get('flow'); const step = q.get('step')
  if (flow === 'leave') {
    s.view = VIEWS.includes(view) ? view : 'leave' // ?view= thắng flow (ví dụ mở Lịch sử khi đơn đã duyệt)
    const ph = (['idle', 'drafting', 'draft', 'submitted', 'committed'].includes(step ?? '') ? step : 'draft') as LeavePhase
    s.leave = { ...s.leave, phase: ph, text: ph === 'idle' ? '' : LEAVE_TEXT, selected: PACKAGE.some((p) => p.key === q.get('sel')) ? q.get('sel') : ph === 'idle' ? null : PACKAGE[0].key }
    if (q.get('sel') === 'today') s.inboxSel = 'today'
    if (q.get('detail')) s.leave.detail = q.get('detail')
    if (q.get('open') === '1') s.leave.planOpen = true
    if (q.get('pref') === '1') { const pp = PACKAGE[PACKAGE.length - 1]; const o = makeupOptions(pp)[0]; if (o) s.leave.pref = { [pp.key]: o } }
    if (q.get('note') === '1') { const pp = PACKAGE[PACKAGE.length - 1]; s.leave.prefNote = { [pp.key]: 'Chiều thứ Tư lớp 9B đi trải nghiệm, không học bù được.' } }
    if (ph === 'drafting') s.agent = { working: true, steps: AGENT_STEPS, done: Number(q.get('done') ?? 2) }
    if (q.get('edited') === '1') {
      const k = PACKAGE[1].key
      const alt = PACKAGE[1].candidates[1]
      s.leave = { ...s.leave, choice: { ...s.leave.choice, [k]: 'sub' }, override: { [k]: alt.id }, edited: { [k]: true } }
    }
    // Trạng thái mới: trả lại tổ trưởng, duyệt một phần, xin hủy, giấy khám, rút đơn, nghỉ buổi sáng, ngày khác
    if (q.get('ret') === '1') s.leave.returned = 'Tiết 3 lớp 9B nên xếp người đúng môn Văn.'
    if (q.get('held') === '1') s.leave.held = PACKAGE.filter((p) => isException(effectivePlan(s, p.key))).map((p) => p.key)
    if (q.get('cancel') === '1') s.leave.cancelReq = true
    if (q.get('cert') === '1') s.leave.cert = 'giay-kham.pdf'
    if (q.get('withdrawn') === '1') s.leave.withdrawn = true
    if (q.get('half') === 'am') s.leave.off = PACKAGE.filter((p) => p.cell.period > 5).map((p) => p.key)
    if (q.get('day')) s.leave.day = Number(q.get('day')) as Day
    if (q.get('mk')) { const k = PACKAGE[PACKAGE.length - 1].key; s.leave.choice = { ...s.leave.choice, [k]: 'makeup' }; if (q.get('mk') === 'open') s.leave.makeupAt = { ...s.leave.makeupAt, [k]: 'none' } } // tiết cuối dạy bù; mk=open: chưa có giờ
    if (q.get('handover') === 'draft') { s.leave.handoverDraft = true; s.leave.handover = Object.fromEntries(PACKAGE.map((p) => [p.key, HANDOVER_SAMPLE(p.cell.class)])) }
  }
  if (q.get('ask') === '1') s.asks = { coverReq: 'gv01' }
  if (q.get('login') === '1') s.authed = false
  if (q.get('noshow') === '1') s.noshow = { [TODAY_PKG[0].key]: true }
  if (q.get('change') === 'proposed' || q.get('change') === 'applied') s.dataChange = q.get('change') as State['dataChange']
  if (q.get('confirm') === 'submit') s.confirm = { act: 'submit', text: '' }
  if (q.get('mem') === '0') s.memory = { ...s.memory, [s.role]: [] }
  if (q.get('seen') === '1') s.seen = { result: true }
  if (q.get('peek')) s.tt = { ...s.tt, peek: q.get('peek') }
  // Yêu cầu dạy thay gửi tới giáo viên: ?cover=pending|accepted|declined|asking (flow=cover cũ vẫn mở được)
  const cv = q.get('cover') ?? (flow === 'cover' ? ({ notif: 'pending', today: 'accepted', decline: 'asking', done: 'declined' } as Record<string, string>)[step ?? 'notif'] : null)
  if (cv) {
    if (flow === 'cover') { s.role = 'teacher'; s.view = 'overview' }
    s.cover = { reply: cv === 'asking' ? 'pending' : (['pending', 'accepted', 'declined', 'exempt'].includes(cv) ? cv : 'pending') as CoverReply, asking: cv === 'asking', reason: cv === 'declined' || cv === 'exempt' ? 'Việc gia đình đột xuất' : '' }
  }
  if (flow === 'import') {
    s.role = 'admin'; s.view = 'import'
    const ph = (step as ImportPhase) ?? 'idle'
    s.imp = { ...s.imp, phase: ph, progress: ph === 'reading' ? 0.6 : ph === 'idle' ? 0 : 1, files: ph === 'idle' ? 0 : 3 }
    if (ph === 'applied') s.imp.answers = { all: 'done' }
  }
  const pm = q.get('plans'); if (pm === 'flat' || pm === 'cover') s.plans = pm
  const ui = q.get('state') as UiState; if (['normal', 'loading', 'empty', 'agentError', 'conflict'].includes(ui)) s.ui = ui
  if (q.get('chat') === '1') s.chatOpen = true
  if (q.get('sel') === 'coverReq') s.inboxSel = 'coverReq'
  if (q.get('picked') === '1') s.picks = Object.fromEntries(TODAY_PKG.filter((p) => !TODAY_COMMITTED.has(p.key)).map((p) => [p.key, p.candidates[0]?.id ?? '']))
  const tm = q.get('mode'); if (tm === 'teacher' || tm === 'class') s.tt = { ...s.tt, mode: tm, subject: tm === 'teacher' ? TODAY_ABSENT : TODAY_PKG[0].cell.class }
  if (q.get('week')) s.tt = { ...s.tt, week: Number(q.get('week')) }
  return s
}
// Bước trợ lý làm khi giáo viên xin nghỉ: KHÔNG nói tới người dạy thay (người xin nghỉ không cần biết trước khi duyệt).
export const AGENT_STEPS = ['Đang đọc thời khóa biểu…', 'Tìm thấy 4 tiết bị ảnh hưởng', 'Đang đối chiếu quy chế nghỉ phép…', 'Đang tìm giờ bạn và lớp cùng trống để dạy bù…', 'Đã soạn đơn']

const Ctx = createContext<{ s: State; d: Dispatch<Action> } | null>(null)
export function StoreProvider({ children }: { children: ReactNode }) {
  const [s, d] = useReducer(reducer, undefined, fromUrl)
  const v = useMemo(() => ({ s, d }), [s])
  return <Ctx.Provider value={v}>{children}</Ctx.Provider>
}
export function useStore() {
  const c = useContext(Ctx)
  if (!c) throw new Error('StoreProvider')
  return c
}
