/**
 * Backend giả chạy trong trình duyệt (VITE_USE_MOCK=true hoặc `npm run dev:mock`): không cần FastAPI.
 * Theo QUY TRÌNH V2 (ý kiến thành viên nhóm, chưa kiểm chứng với trường): duyệt MỘT bước theo cơ sở (hiệu trưởng,
 * hoặc BGH được ủy quyền hiệu lực cho cơ sở của đơn), tổ trưởng không duyệt, hiệu trưởng không tạo đơn, người thay
 * không từ chối tùy ý (báo hoàn thành hoặc xin miễn), người điều phối xử lý xin miễn bằng giữ/đổi người/dạy bù.
 * Hình dạng response, mã lỗi {"error": {code, message, fields?}}, quy tắc quyền xem và khóa version khớp backend thật
 * (nhánh feature/case-fsm, docs/api-contract.md). Dữ liệu nằm trong bộ nhớ, tải lại trang là về ban đầu.
 * Bố trí dạy thay THEO TỪNG TIẾT: khi duyệt, ca sinh tiết từ thời khóa biểu mẫu (TIMETABLE) của người nghỉ; không có
 * thì một tiết đại diện. Trạng thái ca tổng hợp từ các tiết (deriveCaseState); trùng lịch báo 400.
 * CHỈ để dev và demo, không phải bản mô phỏng đầy đủ (không có audit, PATCH, thông báo, lọc theo ngày lễ).
 *
 * Tài khoản mẫu (mật khẩu chung MOCK_PASSWORD, là dữ liệu dev công khai, KHÔNG phải mật khẩu thật):
 *   teacher@demo.vn, teacher2@demo.vn (Toán, cơ sở A), teacher_van@demo.vn (Văn, A), teacher_b@demo.vn (Toán, B),
 *   dept_head@demo.vn (Toán, A), dept_head_van@demo.vn (Văn, A), bgh@demo.vn (A, có ủy quyền), bgh_b@demo.vn (B, chưa có),
 *   principal@demo.vn, admin@demo.vn
 */
import type {
  ApprovalStep,
  Case,
  CaseDetail,
  CasePeriod,
  Delegation,
  DecisionAction,
  PeriodStatus,
  SubstituteProposal,
  User,
} from '../types/api.ts'

import { mockAssistant } from './mockCards.ts'

export const MOCK_PASSWORD = 'dev-only-password'
const TENANT = 'demo-school'
const CAMPUS_A = 'campus-a'
const CAMPUS_B = 'campus-b'

type MockUser = Omit<User, 'tenant_id'>
const USERS: User[] = (
  [
    { id: 'u-teacher', email: 'teacher@demo.vn', name: 'Giáo viên Mẫu (Toán, A)', role: 'teacher', teacher_id: 't-001', department: 'Toán', campus_id: CAMPUS_A },
    { id: 'u-teacher2', email: 'teacher2@demo.vn', name: 'Giáo viên Toán 2 (A)', role: 'teacher', teacher_id: 't-002', department: 'Toán', campus_id: CAMPUS_A },
    { id: 'u-teacher-van', email: 'teacher_van@demo.vn', name: 'Giáo viên Văn (A)', role: 'teacher', teacher_id: 't-003', department: 'Văn', campus_id: CAMPUS_A },
    { id: 'u-teacher-b', email: 'teacher_b@demo.vn', name: 'Giáo viên Toán (B)', role: 'teacher', teacher_id: 't-004', department: 'Toán', campus_id: CAMPUS_B },
    { id: 'u-dept-head', email: 'dept_head@demo.vn', name: 'Tổ trưởng Toán', role: 'dept_head', teacher_id: 't-010', department: 'Toán', campus_id: CAMPUS_A },
    { id: 'u-dept-head-van', email: 'dept_head_van@demo.vn', name: 'Tổ trưởng Văn', role: 'dept_head', teacher_id: 't-011', department: 'Văn', campus_id: CAMPUS_A },
    { id: 'u-principal', email: 'principal@demo.vn', name: 'Hiệu trưởng Mẫu', role: 'principal', teacher_id: null, department: null, campus_id: null },
    { id: 'u-bgh', email: 'bgh@demo.vn', name: 'BGH Cơ sở A', role: 'bgh', teacher_id: null, department: null, campus_id: CAMPUS_A },
    { id: 'u-bgh-b', email: 'bgh_b@demo.vn', name: 'BGH Cơ sở B (chưa ủy quyền)', role: 'bgh', teacher_id: null, department: null, campus_id: CAMPUS_B },
    { id: 'u-admin', email: 'admin@demo.vn', name: 'Điều phối viên Mẫu', role: 'admin', teacher_id: null, department: null, campus_id: null },
  ] satisfies MockUser[]
).map((u) => ({ ...u, tenant_id: TENANT }))

/** Thời khóa biểu mẫu (giống DEV_TIMETABLE ở scripts/seed_dev_users.py): weekday 1 = T2 ... 6 = T7. */
const TIMETABLE = [
  { teacher: 'u-teacher', class_id: '6A', subject: 'Toán', weekday: 1, period: 1 },
  { teacher: 'u-teacher', class_id: '7A', subject: 'Toán', weekday: 1, period: 3 },
  { teacher: 'u-teacher', class_id: '6A', subject: 'Toán', weekday: 3, period: 2 },
  { teacher: 'u-teacher', class_id: '7A', subject: 'Toán', weekday: 5, period: 4 },
  { teacher: 'u-teacher2', class_id: '8A', subject: 'Toán', weekday: 1, period: 1 },
  { teacher: 'u-teacher2', class_id: '8B', subject: 'Toán', weekday: 2, period: 2 },
  { teacher: 'u-teacher-van', class_id: '6A', subject: 'Văn', weekday: 1, period: 2 },
  { teacher: 'u-teacher-van', class_id: '7A', subject: 'Văn', weekday: 4, period: 1 },
  { teacher: 'u-teacher-b', class_id: '6C', subject: 'Toán', weekday: 1, period: 1 },
]

// Cấu hình mẫu của backend (DEFAULT_PACK): ai tạo/gửi đơn, ai điều phối, ai được bố trí dạy thay.
const APPROVER_ROLE = 'principal'
const DELEGATE_ROLE = 'bgh'
const REQUESTER_ROLES = ['teacher', 'dept_head', 'bgh']
const COORDINATOR_ROLES = ['dept_head', 'principal', 'bgh']
const SUBSTITUTE_ROLES = ['teacher', 'dept_head']
const VIEW_ALL_ROLES = [APPROVER_ROLE, 'admin']

let mockToday: string | null = null

/** Đặt "hôm nay" của mock (YYYY-MM-DD) để thử báo hoàn thành theo ngày; null = ngày thật. Chỉ dùng trong test và demo. */
export function setMockToday(iso: string | null): void {
  mockToday = iso
}

function todayIso(offsetDays = 0): string {
  const d = mockToday ? new Date(`${mockToday}T00:00:00Z`) : new Date()
  d.setDate(d.getDate() + offsetDays)
  return d.toISOString().slice(0, 10)
}

/** Người đang gọi API (đặt ở mockFetch); dùng để ẩn lý do xin miễn với người xin nghỉ và tính exemptions_left. */
let viewer: User | null = null

/** Số lần xin miễn tối đa của một người thay trong một ca (giống DEFAULT_PACK: substitute.max_exemption_requests = 1). */
const MAX_EXEMPTION_REQUESTS = 1

const campusOf = (userId: string) => USERS.find((u) => u.id === userId)?.campus_id ?? null

function makeCase(id: string, requester: string, state: string, version: number, days: number, extra: Partial<Case> = {}): Case {
  const to = String(22 + days).padStart(2, '0') // 2026-11-23 là thứ Hai: days ngày làm việc liên tiếp (tối đa 5)
  return {
    id,
    tenant_id: TENANT,
    requester_id: requester,
    campus_id: campusOf(requester),
    leave_type: 'annual',
    date_from: '2026-11-23',
    date_to: `2026-11-${to}`,
    working_days: days,
    reason: 'Việc gia đình',
    urgent: false,
    state,
    version,
    created_at: '2026-11-17T09:29:37.132257Z',
    ...extra,
  }
}

/** Tiết lưu trong DB mock (teacher_id, proposal_id, exemption_reason suy ra từ bản ghi bố trí khi trả ra). */
type MockPeriod = Omit<CasePeriod, 'teacher_id' | 'proposal_id' | 'exemption_reason' | 'exemptions_left'>

interface Db {
  cases: Case[]
  /** Số lần xin miễn đã dùng, khóa `${caseId}|${userId}` (mỗi yêu cầu tính một lần dù gồm nhiều tiết). */
  exemptionUses: Record<string, number>
  steps: Record<string, ApprovalStep[]>
  periods: Record<string, MockPeriod[]>
  proposals: Record<string, SubstituteProposal[]>
  delegations: Delegation[]
}

function initialDb(): Db {
  const approve = (approver: string): ApprovalStep => ({
    level: 1,
    approver_id: approver,
    decision: 'approve',
    note: null,
    decided_at: '2026-11-17T09:30:00.000000Z',
  })
  const proposal = (caseId: string, periodId: string, teacher: string, status: SubstituteProposal['status'], reason: string | null = null): SubstituteProposal => ({
    id: `p-${periodId}-1`,
    case_id: caseId,
    case_period_id: periodId,
    teacher_id: teacher,
    rank: 1,
    reason: null,
    violations: [],
    status,
    exemption_reason: reason,
    created_at: '2026-11-17T09:31:00.000000Z',
  })
  const cases = [
      makeCase('c-draft', 'u-teacher', 'draft', 1, 2),
      makeCase('c-wait', 'u-teacher', 'awaiting_approval', 2, 2),
      makeCase('c-wait-van', 'u-teacher-van', 'awaiting_approval', 2, 2),
      makeCase('c-wait-b', 'u-teacher-b', 'awaiting_approval', 2, 2),
      makeCase('c-await', 'u-teacher', 'awaiting_substitute', 3, 2),
      makeCase('c-assigned', 'u-teacher2', 'substitute_assigned', 4, 2),
      makeCase('c-exempt', 'u-teacher', 'exemption_requested', 5, 2),
      makeCase('c-makeup', 'u-teacher-van', 'makeup_pending', 4, 2),
  ]
  // Tiết của các ca mẫu đã duyệt (sinh từ TIMETABLE; trạng thái chỉnh cho khớp trạng thái ca)
  const periods: Record<string, MockPeriod[]> = {}
  for (const c of cases.filter((x) => ['c-await', 'c-assigned', 'c-exempt', 'c-makeup'].includes(x.id))) generatePeriods(c, periods)
  periods['c-assigned'].forEach((p) => (p.status = 'assigned'))
  periods['c-exempt'][0].status = 'assigned'
  periods['c-exempt'][1].status = 'exemption_requested'
  periods['c-makeup'].forEach((p) => {
    p.status = 'makeup'
    p.makeup_date = '2026-12-02'
  })
  return {
    cases,
    periods,
    exemptionUses: {},
    steps: {
      'c-await': [approve('u-principal')],
      'c-assigned': [approve('u-principal')],
      'c-exempt': [approve('u-bgh')],
      'c-makeup': [approve('u-principal')],
    },
    proposals: {
      'c-assigned': periods['c-assigned'].map((p) => proposal('c-assigned', p.id, 'u-teacher-van', 'assigned')),
      'c-exempt': [
        proposal('c-exempt', periods['c-exempt'][0].id, 'u-dept-head', 'assigned'),
        proposal('c-exempt', periods['c-exempt'][1].id, 'u-teacher2', 'exemption_requested', 'Trùng lịch họp phụ huynh'),
      ],
    },
    delegations: [
      {
        id: 'd-seed',
        tenant_id: TENANT,
        principal_id: 'u-principal',
        delegate_id: 'u-bgh',
        campus_id: CAMPUS_A,
        valid_from: todayIso(),
        valid_to: todayIso(365),
        revoked_at: null,
        active: true,
      },
    ],
  }
}

let db = initialDb()

/** Đưa dữ liệu mock về ban đầu (dùng trong test). */
export function resetMock(): void {
  db = initialDb()
  mockToday = null
  viewer = null
}

// ---------- tiện ích response ----------

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

function err(status: number, code: string, message: string, fields?: string[]): Response {
  return json({ error: { code, message, ...(fields ? { fields } : {}) } }, status)
}

const userById = (id: string) => USERS.find((u) => u.id === id)

function userFromAuth(headers: Headers): User | null {
  const m = /^Bearer mock\.(.+)$/.exec(headers.get('Authorization') ?? '')
  return (m && userById(m[1])) || null
}

// ---------- ủy quyền ----------

function isEffective(d: Delegation, today = todayIso()): boolean {
  return d.revoked_at === null && d.valid_from <= today && today <= d.valid_to
}

/** {campus_id: principal_id} các ủy quyền đang hiệu lực của người này. */
function delegatedCampuses(user: User): Record<string, string> {
  const out: Record<string, string> = {}
  for (const d of db.delegations) {
    if (d.delegate_id === user.id && isEffective(d)) out[d.campus_id] ??= d.principal_id
  }
  return out
}

const hasAnyDelegation = (user: User, campus: string | null) =>
  campus !== null && db.delegations.some((d) => d.delegate_id === user.id && d.campus_id === campus)

const withActive = (d: Delegation): Delegation => ({ ...d, active: isEffective(d) })

// ---------- quyền xem (giống backend _scoped_cases) ----------

function canView(user: User, c: Case): boolean {
  if (VIEW_ALL_ROLES.includes(user.role)) return true
  if (c.requester_id === user.id) return true
  if ((db.proposals[c.id] ?? []).some((p) => p.teacher_id === user.id && p.status !== 'released')) return true
  if (user.role === DELEGATE_ROLE) return c.campus_id !== null && c.campus_id in delegatedCampuses(user)
  if (COORDINATOR_ROLES.includes(user.role)) {
    return user.department !== null && userById(c.requester_id)?.department === user.department
  }
  return false
}

function detail(c: Case): CaseDetail {
  return {
    ...c,
    approval_steps: db.steps[c.id] ?? [],
    periods: periodsOut(c),
    substitutes: substitutesOut(c),
    impact: null,
    citations: [],
  }
}

function bump(c: Case, patch: Partial<Case>): void {
  Object.assign(c, patch, { version: c.version + 1 })
}

// ---------- quyền thao tác (giống engine) ----------

interface Ctx {
  user: User | null
  body: Record<string, unknown>
  query: URLSearchParams
  headers: Headers
  id?: string
}

const roleGate = (user: User, roles: string[], denied: Record<string, string> = {}): Response | null =>
  roles.includes(user.role) ? null : err(403, 'forbidden', denied[user.role] ?? 'Vai trò không được phép thực hiện thao tác này')

const NO_PRINCIPAL = { principal: 'Hiệu trưởng xin nghỉ ngoài hệ thống, không tạo hay gửi đơn trong hệ thống' }

/** Tìm ca để thao tác: ngoài phạm vi xem là 404, trừ BGH từng được ủy quyền cho cơ sở thì 403 nêu lý do. */
function caseForAction(user: User, id: string | undefined): Case | Response {
  const c = db.cases.find((x) => x.id === id)
  if (c && canView(user, c)) return c
  if (c && user.role === DELEGATE_ROLE && hasAnyDelegation(user, c.campus_id)) {
    return err(403, 'forbidden', 'Ủy quyền cho cơ sở của đơn này đã hết hạn hoặc bị thu hồi')
  }
  return err(404, 'not_found', 'Không tìm thấy ca nghỉ')
}

function versionError(c: Case, body: Record<string, unknown>): Response | null {
  if (typeof body.version !== 'number') return err(400, 'validation_failed', 'Thiếu hoặc sai trường: version', ['version'])
  if (body.version !== c.version) {
    return err(409, 'version_conflict', `Phiên bản đã đổi (hiện tại ${c.version}, bạn gửi ${body.version}); tải lại rồi thử lại`)
  }
  return null
}

/** Quyền duyệt một bước; trả acting_for (hiệu trưởng ủy quyền) hoặc lỗi. */
function approvalAuthority(user: User, c: Case): { actingFor: string | null } | Response {
  if (c.requester_id === user.id) return err(403, 'forbidden', 'Không được tự duyệt đơn của chính mình')
  if (user.role === APPROVER_ROLE) return { actingFor: null }
  if (user.role === DELEGATE_ROLE) {
    if (userById(c.requester_id)?.role === DELEGATE_ROLE) {
      return err(403, 'forbidden', `Đơn của vai trò '${DELEGATE_ROLE}' chỉ do '${APPROVER_ROLE}' duyệt`)
    }
    const principal = c.campus_id ? delegatedCampuses(user)[c.campus_id] : undefined
    if (principal) return { actingFor: principal }
    return err(403, 'forbidden', 'Chưa có ủy quyền còn hiệu lực cho cơ sở của đơn này')
  }
  return err(403, 'forbidden', `Chỉ '${APPROVER_ROLE}' hoặc '${DELEGATE_ROLE}' được ủy quyền mới duyệt được đơn`)
}

/** Quyền bố trí/xử lý xin miễn/xếp dạy bù: hiệu trưởng; BGH ủy quyền cho cơ sở; tổ trưởng cùng tổ. */
function coordinatorAuthority(user: User, c: Case): Response | null {
  if (c.requester_id === user.id) return err(403, 'forbidden', 'Người xin nghỉ không tự bố trí hay xử lý đơn của chính mình')
  if (user.role === APPROVER_ROLE) return null
  if (user.role === DELEGATE_ROLE) {
    return c.campus_id && delegatedCampuses(user)[c.campus_id]
      ? null
      : err(403, 'forbidden', 'Chưa có ủy quyền còn hiệu lực cho cơ sở của đơn này')
  }
  if (user.department === null || user.department !== userById(c.requester_id)?.department) {
    return err(403, 'forbidden', 'Chỉ người cùng tổ với người xin nghỉ mới được bố trí hay xử lý đơn này')
  }
  return null
}

// ---------- xử lý từng route ----------

function login({ body }: Ctx): Response {
  const missing = ['email', 'password'].filter((k) => typeof body[k] !== 'string' || !body[k])
  if (missing.length) return err(400, 'validation_failed', `Thiếu hoặc sai trường: ${missing.join(', ')}`, missing)
  const user = USERS.find((u) => u.email === String(body.email).trim().toLowerCase())
  if (!user || body.password !== MOCK_PASSWORD) return err(401, 'unauthenticated', 'Email hoặc mật khẩu không đúng')
  return json({ access_token: `mock.${user.id}`, user: { ...user } })
}

function listCases({ user, query }: Ctx): Response {
  const state = query.get('state')
  const from = query.get('from')
  const to = query.get('to')
  const rows = db.cases
    .filter((c) => canView(user!, c))
    .filter((c) => !state || c.state === state)
    .filter((c) => !from || c.date_to >= from)
    .filter((c) => !to || c.date_from <= to)
  return json(rows)
}

function getCase({ user, id }: Ctx): Response {
  const c = db.cases.find((x) => x.id === id)
  if (!c || !canView(user!, c)) return err(404, 'not_found', 'Không tìm thấy ca nghỉ')
  return json(detail(c))
}

function createCase({ user, body }: Ctx): Response {
  const denied = roleGate(user!, REQUESTER_ROLES, NO_PRINCIPAL)
  if (denied) return denied
  const missing = ['leave_type', 'date_from', 'date_to', 'reason'].filter((k) => typeof body[k] !== 'string' || !body[k])
  if (missing.length) return err(400, 'validation_failed', `Thiếu hoặc sai trường: ${missing.join(', ')}`, missing)
  const c = makeCase(`c-${db.cases.length + 1}`, user!.id, 'draft', 1, 1, {
    leave_type: String(body.leave_type),
    date_from: String(body.date_from),
    date_to: String(body.date_to),
    reason: String(body.reason),
    urgent: body.urgent === true,
  })
  db.cases.unshift(c)
  return json(c, 201)
}

function submitCase({ user, id, body }: Ctx): Response {
  const denied = roleGate(user!, REQUESTER_ROLES, NO_PRINCIPAL)
  if (denied) return denied
  const c = caseForAction(user!, id)
  if (c instanceof Response) return c
  const bad = versionError(c, body)
  if (bad) return bad
  if (c.requester_id !== user!.id) return err(403, 'forbidden', 'Chỉ người tạo đơn mới được gửi duyệt')
  if (c.state !== 'draft' && c.state !== 'changes_requested') {
    return err(409, 'invalid_transition', `Không thể gửi duyệt khi ca ở '${c.state}' (chỉ draft hoặc changes_requested)`)
  }
  bump(c, { state: 'awaiting_approval' }) // định tuyến ngay: một bước duyệt
  return json(c)
}

function cancelCase({ user, id, headers }: Ctx): Response {
  const denied = roleGate(user!, REQUESTER_ROLES, NO_PRINCIPAL)
  if (denied) return denied
  const c = caseForAction(user!, id)
  if (c instanceof Response) return c
  const raw = headers.get('If-Match')
  if (!raw || !/^"?\d+"?$/.test(raw.trim())) return err(400, 'validation_failed', 'Thiếu hoặc sai header If-Match', ['If-Match'])
  const bad = versionError(c, { version: Number(raw.replace(/"/g, '')) })
  if (bad) return bad
  if (c.requester_id !== user!.id) return err(403, 'forbidden', 'Chỉ người tạo đơn mới được hủy đơn')
  if (!['draft', 'submitted', 'changes_requested', 'awaiting_approval'].includes(c.state)) {
    return err(409, 'invalid_transition', 'Hủy ca đã duyệt cần cả người tạo và người duyệt (PRD §5), chưa hỗ trợ')
  }
  bump(c, { state: 'cancelled' })
  return json(c)
}

function decision({ user, id, body }: Ctx): Response {
  const denied = roleGate(user!, [APPROVER_ROLE, DELEGATE_ROLE], {
    dept_head: 'Tổ trưởng không duyệt đơn; chỉ hiệu trưởng hoặc BGH được ủy quyền',
  })
  if (denied) return denied
  const c = caseForAction(user!, id)
  if (c instanceof Response) return c

  const action = body.action as DecisionAction
  const note = typeof body.note === 'string' ? body.note.trim() : ''
  if (!['approve', 'reject', 'request_changes'].includes(action)) {
    return err(400, 'validation_failed', 'action phải là approve, reject hoặc request_changes', ['action'])
  }
  if (action === 'request_changes' && !note) {
    return err(400, 'validation_failed', 'Yêu cầu sửa phải kèm ghi chú cho giáo viên', ['note'])
  }
  const bad = versionError(c, body)
  if (bad) return bad
  if (c.state !== 'awaiting_approval') {
    return err(409, 'invalid_transition', `Không thể '${action}' khi ca ở '${c.state}' (không còn chờ duyệt)`)
  }
  const authority = approvalAuthority(user!, c)
  if (authority instanceof Response) return authority

  const to = action === 'approve' ? 'awaiting_substitute' : action === 'reject' ? 'rejected' : 'changes_requested'
  ;(db.steps[c.id] ??= []).push({
    level: 1,
    approver_id: user!.id,
    decision: action,
    note: note || null,
    decided_at: new Date().toISOString(),
  })
  bump(c, { state: to })
  if (action === 'approve') generatePeriods(c)
  return json(c)
}

// ---------- bố trí theo từng tiết (giống src/core/period_fsm.py và src/services/cases.py) ----------

type PAction = 'assign' | 'schedule_makeup' | 'report_done' | 'request_exemption' | 'resolve_exemption'

/** Trạng thái tiết mà mỗi hành động áp dụng được. */
const APPLICABLE: Record<PAction, PeriodStatus[]> = {
  assign: ['open'],
  schedule_makeup: ['open'],
  report_done: ['assigned', 'makeup'],
  request_exemption: ['assigned'],
  resolve_exemption: ['exemption_requested'],
}

const POST_APPROVAL = ['awaiting_substitute', 'substitute_assigned', 'exemption_requested', 'makeup_pending']

const ACTIVE: SubstituteProposal['status'][] = ['assigned', 'exemption_requested']

const proposalsOfPeriod = (p: MockPeriod) => (db.proposals[p.case_id] ?? []).filter((x) => x.case_period_id === p.id)
const holderOf = (p: MockPeriod) => proposalsOfPeriod(p).filter((x) => ACTIVE.includes(x.status)).at(-1)

/** Trạng thái ca tổng hợp từ các tiết (ưu tiên: open, exemption_requested, assigned, makeup, done). */
export function deriveCaseState(statuses: PeriodStatus[]): string {
  if (statuses.includes('open')) return 'awaiting_substitute'
  if (statuses.includes('exemption_requested')) return 'exemption_requested'
  if (statuses.includes('assigned')) return 'substitute_assigned'
  if (statuses.includes('makeup')) return 'makeup_pending'
  return 'completed'
}

function isoWeekday(iso: string): number {
  const d = new Date(`${iso}T00:00:00Z`).getUTCDay()
  return d === 0 ? 7 : d
}

/** Sinh tiết khi duyệt: thời khóa biểu của người nghỉ x ngày trong khoảng nghỉ (T2 đến T7); không có thì một tiết đại diện. */
function generatePeriods(c: Case, store: Record<string, MockPeriod[]> = db.periods): void {
  if ((store[c.id] ?? []).length) return
  const mine = TIMETABLE.filter((s) => s.teacher === c.requester_id)
  const out: MockPeriod[] = []
  for (let day = c.date_from; day <= c.date_to; day = addDays(day, 1)) {
    const wd = isoWeekday(day)
    if (wd > 6) continue
    for (const s of mine.filter((x) => x.weekday === wd)) {
      out.push({
        id: `cp-${c.id}-${out.length + 1}`,
        case_id: c.id,
        date: day,
        slot_id: `slot-${s.teacher}-${s.weekday}-${s.period}`,
        class_id: s.class_id,
        subject: s.subject,
        period: s.period,
        status: 'open',
        makeup_date: null,
      })
    }
  }
  if (!out.length) {
    out.push({ id: `cp-${c.id}-1`, case_id: c.id, date: c.date_from, slot_id: null, class_id: null, subject: null, period: null, status: 'open', makeup_date: null })
  }
  store[c.id] = out
}

function addDays(iso: string, n: number): string {
  const d = new Date(`${iso}T00:00:00Z`)
  d.setUTCDate(d.getUTCDate() + n)
  return d.toISOString().slice(0, 10)
}

const exemptionsUsed = (caseId: string, userId: string) => db.exemptionUses[`${caseId}|${userId}`] ?? 0

/** Người xin nghỉ không thấy lý do xin miễn của người thay. */
const hideReason = (c: Case) => viewer !== null && viewer.id === c.requester_id

function periodOut(p: MockPeriod, c: Case): CasePeriod {
  const current = proposalsOfPeriod(p)
    .filter((x) => x.status === 'assigned' || x.status === 'exemption_requested' || x.status === 'done')
    .at(-1)
  const me = viewer
  const mine = me !== null && current?.teacher_id === me.id && ACTIVE.includes(current.status)
  return {
    ...p,
    teacher_id: current?.teacher_id ?? null,
    proposal_id: current?.id ?? null,
    exemption_reason: p.status === 'exemption_requested' && !hideReason(c) ? (current?.exemption_reason ?? null) : null,
    exemptions_left: mine && me ? Math.max(MAX_EXEMPTION_REQUESTS - exemptionsUsed(c.id, me.id), 0) : null,
  }
}

const periodsOut = (c: Case) => (db.periods[c.id] ?? []).map((p) => periodOut(p, c))

const substitutesOut = (c: Case): SubstituteProposal[] =>
  (db.proposals[c.id] ?? []).map((x) => (hideReason(c) ? { ...x, exemption_reason: null } : x))

function slotClash(p: MockPeriod, teacherId: string): string | null {
  // Người đó đang nghỉ (ca khác không phải draft/rejected/cancelled bao ngày của tiết)
  const leave = db.cases.find(
    (x) =>
      x.requester_id === teacherId &&
      x.id !== p.case_id &&
      !['draft', 'rejected', 'cancelled'].includes(x.state) &&
      x.date_from <= p.date &&
      p.date <= x.date_to,
  )
  if (leave) {
    return `đang nghỉ từ ${leave.date_from} đến ${leave.date_to} (ca ${leave.id}), trùng ${p.period === null ? 'ngày' : `tiết ${p.period} ngày`} ${p.date}`
  }
  if (p.period === null) return null
  const label = `tiết ${p.period} ngày ${p.date}`
  if (TIMETABLE.some((s) => s.teacher === teacherId && s.weekday === isoWeekday(p.date) && s.period === p.period)) {
    return `đã có tiết dạy của mình vào ${label}`
  }
  for (const list of Object.values(db.periods)) {
    for (const q of list) {
      if (q.id !== p.id && q.date === p.date && q.period === p.period && proposalsOfPeriod(q).some((x) => x.teacher_id === teacherId && ACTIVE.includes(x.status))) {
        return `đã nhận dạy thay một tiết khác vào ${label}`
      }
    }
  }
  return null
}

function newProposal(c: Case, p: MockPeriod, teacherId: string): SubstituteProposal {
  const list = (db.proposals[c.id] ??= [])
  proposalsOfPeriod(p).forEach((x) => {
    if (ACTIVE.includes(x.status)) x.status = 'released'
  })
  const rank = proposalsOfPeriod(p).length + 1
  const created: SubstituteProposal = {
    id: `p-${p.id}-${rank}`,
    case_id: c.id,
    case_period_id: p.id,
    teacher_id: teacherId,
    rank,
    reason: null,
    violations: [],
    status: 'assigned',
    exemption_reason: null,
    created_at: new Date().toISOString(),
  }
  list.push(created)
  return created
}

function validSubstitute(c: Case, teacherId: unknown, field: string, currentIds: string[] = []): Response | null {
  const teacher = typeof teacherId === 'string' ? userById(teacherId) : undefined
  if (!teacher || !SUBSTITUTE_ROLES.includes(teacher.role) || teacher.id === c.requester_id) {
    return err(400, 'validation_failed', 'Giáo viên không hợp lệ để dạy thay', [field])
  }
  if (currentIds.includes(teacher.id)) {
    return err(400, 'validation_failed', 'Phải chọn một giáo viên khác với người hiện được bố trí', [field])
  }
  return null
}

interface Step {
  p: MockPeriod
  action: PAction
  to: PeriodStatus
  teacher?: string
  makeupDate?: string | null
}

/** Quy tắc của engine theo tiết: kiểm trạng thái tiết trước, kiểm người sau. Trả trạng thái mới hoặc lỗi. */
function periodEngine(user: User, c: Case, p: MockPeriod, action: PAction, option?: string): PeriodStatus | Response {
  if (!APPLICABLE[action].includes(p.status)) {
    return err(409, 'invalid_transition', `Chỉ '${action}' khi tiết ở '${APPLICABLE[action].join("' hoặc '")}', tiết đang ở '${p.status}'`)
  }
  const substituteOnly = (): Response | null => {
    const h = holderOf(p)
    if (!h) return err(409, 'invalid_transition', 'Chưa có người dạy thay nào được bố trí cho tiết này')
    return h.teacher_id === user.id ? null : err(403, 'forbidden', 'Chỉ người được bố trí dạy thay tiết này mới thực hiện được thao tác này')
  }
  switch (action) {
    case 'assign':
    case 'schedule_makeup':
      return coordinatorAuthority(user, c) ?? (action === 'assign' ? 'assigned' : 'makeup')
    case 'request_exemption':
      return substituteOnly() ?? 'exemption_requested'
    case 'resolve_exemption': {
      const auth = coordinatorAuthority(user, c)
      if (auth) return auth
      if (option !== 'keep' && option !== 'replace' && option !== 'makeup') {
        return err(409, 'invalid_transition', `Cách xử lý xin miễn phải là một trong ['keep', 'replace', 'makeup'], nhận '${String(option)}'`)
      }
      return option === 'makeup' ? 'makeup' : 'assigned'
    }
    case 'report_done':
      if (p.status === 'assigned') {
        const denied = substituteOnly()
        if (denied) return denied
        if (p.date > todayIso()) {
          return err(409, 'invalid_transition', `Chưa báo hoàn thành được ${p.period === null ? 'tiết' : `tiết ${p.period}`} ngày ${p.date}: tiết dạy vào ngày ${p.date}, hôm nay mới là ${todayIso()}`)
        }
        return 'done'
      }
      return coordinatorAuthority(user, c) ?? 'done'
  }
}

interface ActionOpts {
  periodIds?: unknown
  assignments?: unknown
  teacherId?: unknown
  option?: string
  reason?: string
  makeupDate?: string | null
}

/** Chạy một hành động sau duyệt trên một hay nhiều tiết, nguyên tử: một tiết sai là cả yêu cầu thất bại. */
function runPeriodAction(user: User, c: Case, action: PAction, opts: ActionOpts = {}): Response {
  if (!POST_APPROVAL.includes(c.state)) {
    return err(409, 'invalid_transition', ['completed', 'rejected', 'cancelled'].includes(c.state) ? `Ca đã ở trạng thái cuối '${c.state}', không thể '${action}'` : `Chỉ thao tác theo tiết sau khi ca được duyệt, ca đang ở '${c.state}'`)
  }
  const all = db.periods[c.id] ?? []
  const byId = new Map(all.map((p) => [p.id, p]))
  const explicit = (ids: unknown, field: string): MockPeriod[] | Response => {
    const list = Array.isArray(ids) ? ids.map(String) : []
    if (new Set(list).size !== list.length || !list.every((i) => byId.has(i))) {
      return err(400, 'validation_failed', 'Có tiết không thuộc ca này hoặc bị lặp', [field])
    }
    return list.map((i) => byId.get(i)!)
  }
  const steps: Step[] = []
  let teacherField = 'teacher_id'
  const push = (p: MockPeriod, act: PAction, teacher?: string, makeupDate?: string | null): Response | null => {
    const to = periodEngine(user, c, p, act, opts.option)
    if (to instanceof Response) return to
    steps.push({ p, action: act, to, teacher, makeupDate })
    return null
  }
  const choose = (act: PAction, teacher?: string, makeupDate?: string | null): Response | null => {
    if (Array.isArray(opts.periodIds) && opts.periodIds.length) {
      const ps = explicit(opts.periodIds, 'period_ids')
      if (ps instanceof Response) return ps
      for (const p of ps) {
        const bad = push(p, act, teacher, makeupDate)
        if (bad) return bad
      }
      return null
    }
    const candidates = all.filter((p) => APPLICABLE[act].includes(p.status))
    if (!candidates.length) {
      return err(409, 'invalid_transition', `Không có tiết nào ở trạng thái ${JSON.stringify(APPLICABLE[act])} để '${act}'`)
    }
    let denied: Response | null = null
    let early: Response | null = null
    const before = steps.length
    for (const p of candidates) {
      const bad = push(p, act, teacher, makeupDate)
      if (bad && bad.status === 403) denied ??= bad
      else if (bad) early ??= bad // tiết chưa tới ngày báo hoàn thành
    }
    return steps.length === before ? (denied ?? early) : null
  }

  if (action === 'assign' && opts.assignments !== undefined) {
    teacherField = 'assignments'
    const items = Array.isArray(opts.assignments) ? (opts.assignments as Array<Record<string, unknown>>) : []
    if (!items.length) return err(400, 'validation_failed', 'assignments không được rỗng', ['assignments'])
    const ps = explicit(items.map((i) => i.period_id), 'assignments')
    if (ps instanceof Response) return ps
    for (const [i, item] of items.entries()) {
      const teacher = typeof item.teacher_id === 'string' && item.teacher_id ? item.teacher_id : undefined
      const makeupDate = typeof item.makeup_date === 'string' ? item.makeup_date : null
      if (teacher && makeupDate) return err(400, 'validation_failed', 'makeup_date chỉ dùng khi xếp dạy bù (không có teacher_id)', ['assignments'])
      const bad = push(ps[i], teacher ? 'assign' : 'schedule_makeup', teacher, makeupDate)
      if (bad) return bad
    }
  } else {
    const teacher = action === 'assign' ? String(opts.teacherId) : opts.option === 'replace' ? String(opts.teacherId) : undefined
    const makeupDate = action === 'schedule_makeup' || opts.option === 'makeup' ? (opts.makeupDate ?? null) : null
    const bad = choose(action, teacher, makeupDate)
    if (bad) return bad
  }

  if (action === 'request_exemption' && exemptionsUsed(c.id, user.id) >= MAX_EXEMPTION_REQUESTS) {
    return err(409, 'invalid_transition', `Bạn đã xin miễn ${exemptionsUsed(c.id, user.id)}/${MAX_EXEMPTION_REQUESTS} lần trong ca này, không xin thêm được; liên hệ người điều phối`)
  }
  if (action === 'report_done') {
    for (const st of steps.filter((x) => x.p.status === 'makeup')) {
      const chosen = opts.makeupDate ?? st.p.makeup_date
      if (!chosen) return err(400, 'validation_failed', `Xác nhận dạy bù ${st.p.period === null ? 'tiết' : `tiết ${st.p.period}`} ngày ${st.p.date} phải có makeup_date (ngày đã dạy bù)`, ['makeup_date'])
      if (chosen < st.p.date) return err(400, 'validation_failed', `makeup_date ${chosen} sớm hơn ngày của tiết (${st.p.date})`, ['makeup_date'])
      st.makeupDate = chosen
    }
  }

  // Kiểm tra người thay (sau engine): hợp lệ, không trùng lịch, không đang nghỉ
  const booked = new Set<string>()
  for (const st of steps) {
    if (!st.teacher) continue
    const h = holderOf(st.p)
    const invalid = validSubstitute(c, st.teacher, teacherField, h ? [h.teacher_id] : [])
    if (invalid) return invalid
    let clash = slotClash(st.p, st.teacher)
    if (st.p.period !== null) {
      const key = `${st.teacher}|${st.p.date}|${st.p.period}`
      if (!clash && booked.has(key)) clash = `được bố trí hai tiết cùng lúc (tiết ${st.p.period} ngày ${st.p.date})`
      booked.add(key)
    }
    if (clash) {
      return err(400, 'validation_failed', `Giáo viên ${st.teacher} không dạy thay được: ${clash}`, [action === 'assign' ? 'assignments' : 'teacher_id'])
    }
  }

  const next = new Map(all.map((p) => [p.id, p.status] as const))
  steps.forEach((st) => next.set(st.p.id, st.to))
  for (const st of steps) {
    const { p } = st
    if (st.to === 'assigned' && st.teacher) newProposal(c, p, st.teacher)
    else if (st.to === 'makeup') {
      const h = holderOf(p)
      if (p.status === 'exemption_requested' && h) h.status = 'released'
      p.makeup_date = st.makeupDate ?? null
    } else if (action === 'request_exemption') {
      const h = holderOf(p)
      if (h) {
        h.status = 'exemption_requested'
        h.exemption_reason = opts.reason ?? null
      }
    } else if (action === 'resolve_exemption') {
      const h = holderOf(p)
      if (h) {
        h.status = 'assigned'
        h.exemption_reason = null
      }
    } else if (action === 'report_done' && p.status === 'assigned') {
      const h = holderOf(p)
      if (h) h.status = 'done'
    } else if (action === 'report_done' && p.status === 'makeup') {
      p.makeup_date = st.makeupDate ?? p.makeup_date
    }
    p.status = st.to
  }
  if (action === 'request_exemption') db.exemptionUses[`${c.id}|${user.id}`] = exemptionsUsed(c.id, user.id) + 1
  bump(c, { state: deriveCaseState([...next.values()]) })
  return json(detail(c))
}

function assignment({ user, id, body }: Ctx): Response {
  const denied = roleGate(user!, COORDINATOR_ROLES)
  if (denied) return denied
  const hasTeacher = typeof body.teacher_id === 'string' && body.teacher_id !== ''
  if (body.assignments !== undefined && body.assignments !== null && hasTeacher) {
    return err(400, 'validation_failed', 'Chỉ dùng một trong teacher_id hoặc assignments', ['teacher_id', 'assignments'])
  }
  const perPeriod = body.assignments !== undefined && body.assignments !== null
  if (!perPeriod && !hasTeacher) return err(400, 'validation_failed', 'Thiếu teacher_id (hoặc assignments)', ['teacher_id'])
  const c = caseForAction(user!, id)
  if (c instanceof Response) return c
  const bad = versionError(c, body)
  if (bad) return bad
  return runPeriodAction(user!, c, 'assign', perPeriod ? { assignments: body.assignments } : { teacherId: body.teacher_id })
}

function reportDone({ user, id, body }: Ctx): Response {
  const c = caseForAction(user!, id)
  if (c instanceof Response) return c
  const bad = versionError(c, body)
  if (bad) return bad
  return runPeriodAction(user!, c, 'report_done', { periodIds: body.period_ids, makeupDate: typeof body.makeup_date === 'string' ? body.makeup_date : null })
}

function requestExemption({ user, id, body }: Ctx): Response {
  const c = caseForAction(user!, id)
  if (c instanceof Response) return c
  const reason = typeof body.reason === 'string' ? body.reason.trim() : ''
  if (!reason) return err(400, 'validation_failed', 'Xin miễn phải kèm lý do', ['reason'])
  const bad = versionError(c, body)
  if (bad) return bad
  return runPeriodAction(user!, c, 'request_exemption', { periodIds: body.period_ids, reason })
}

function resolveExemption({ user, id, body }: Ctx): Response {
  const denied = roleGate(user!, COORDINATOR_ROLES)
  if (denied) return denied
  const c = caseForAction(user!, id)
  if (c instanceof Response) return c
  const option = body.option
  if (option !== 'keep' && option !== 'replace' && option !== 'makeup') {
    return err(400, 'validation_failed', "option phải là một trong ['keep', 'replace', 'makeup']", ['option'])
  }
  if (option === 'replace' && !body.teacher_id) {
    return err(400, 'validation_failed', 'Đổi người phải nêu teacher_id của giáo viên thay thế', ['teacher_id'])
  }
  const bad = versionError(c, body)
  if (bad) return bad
  return runPeriodAction(user!, c, 'resolve_exemption', {
    periodIds: body.period_ids,
    option,
    teacherId: body.teacher_id,
    makeupDate: typeof body.makeup_date === 'string' ? body.makeup_date : null,
  })
}

function scheduleMakeup({ user, id, body }: Ctx): Response {
  const denied = roleGate(user!, COORDINATOR_ROLES)
  if (denied) return denied
  const c = caseForAction(user!, id)
  if (c instanceof Response) return c
  const bad = versionError(c, body)
  if (bad) return bad
  return runPeriodAction(user!, c, 'schedule_makeup', { makeupDate: typeof body.makeup_date === 'string' ? body.makeup_date : null })
}

function listPeriods({ user, id }: Ctx): Response {
  const c = db.cases.find((x) => x.id === id)
  if (!c || !canView(user!, c)) return err(404, 'not_found', 'Không tìm thấy ca nghỉ')
  return json(periodsOut(c))
}

function listSubstitutes({ user, id }: Ctx): Response {
  const denied = roleGate(user!, COORDINATOR_ROLES)
  if (denied) return denied
  const c = db.cases.find((x) => x.id === id)
  if (!c || !canView(user!, c)) return err(404, 'not_found', 'Không tìm thấy ca nghỉ')
  return json(substitutesOut(c))
}

// ---------- ủy quyền duyệt ----------

function listDelegations({ user, query }: Ctx): Response {
  const u = user!
  let rows = db.delegations
  if (u.role === DELEGATE_ROLE) rows = rows.filter((d) => d.delegate_id === u.id)
  else if (u.role !== APPROVER_ROLE) return err(403, 'forbidden', 'Vai trò không được phép thực hiện thao tác này')
  const active = query.get('active')
  const out = rows.map(withActive).filter((d) => active === null || String(d.active) === active)
  return json(out)
}

function createDelegation({ user, body }: Ctx): Response {
  const denied = roleGate(user!, [APPROVER_ROLE])
  if (denied) return denied
  const missing = ['delegate_id', 'campus_id', 'valid_from', 'valid_to'].filter((k) => typeof body[k] !== 'string' || !body[k])
  if (missing.length) return err(400, 'validation_failed', `Thiếu hoặc sai trường: ${missing.join(', ')}`, missing)
  const delegate = userById(String(body.delegate_id))
  if (!delegate || delegate.role !== DELEGATE_ROLE) {
    return err(400, 'validation_failed', `Chỉ ủy quyền được cho thành viên có vai trò '${DELEGATE_ROLE}' của trường`, ['delegate_id'])
  }
  if (![CAMPUS_A, CAMPUS_B].includes(String(body.campus_id))) return err(400, 'validation_failed', 'Cơ sở không tồn tại', ['campus_id'])
  if (String(body.valid_to) < String(body.valid_from)) {
    return err(400, 'validation_failed', 'valid_to phải không trước valid_from', ['valid_to'])
  }
  const d: Delegation = {
    id: `d-${db.delegations.length + 1}`,
    tenant_id: TENANT,
    principal_id: user!.id,
    delegate_id: delegate.id,
    campus_id: String(body.campus_id),
    valid_from: String(body.valid_from),
    valid_to: String(body.valid_to),
    revoked_at: null,
    active: true,
  }
  db.delegations.push(d)
  return json(withActive(d), 201)
}

function revokeDelegation({ user, id }: Ctx): Response {
  const denied = roleGate(user!, [APPROVER_ROLE])
  if (denied) return denied
  const d = db.delegations.find((x) => x.id === id)
  if (!d) return err(404, 'not_found', 'Không tìm thấy ủy quyền')
  if (d.revoked_at !== null) return err(409, 'invalid_transition', 'Ủy quyền này đã được thu hồi')
  d.revoked_at = new Date().toISOString()
  return json(withActive(d))
}

type Handler = (ctx: Ctx) => Response
const ROUTES: Array<{ method: string; pattern: RegExp; auth: boolean; handler: Handler }> = [
  { method: 'POST', pattern: /^\/auth\/login$/, auth: false, handler: login },
  { method: 'GET', pattern: /^\/me$/, auth: true, handler: ({ user }) => json({ ...user! }) },
  { method: 'GET', pattern: /^\/cases$/, auth: true, handler: listCases },
  { method: 'POST', pattern: /^\/cases$/, auth: true, handler: createCase },
  { method: 'GET', pattern: /^\/cases\/([^/]+)$/, auth: true, handler: getCase },
  { method: 'DELETE', pattern: /^\/cases\/([^/]+)$/, auth: true, handler: cancelCase },
  { method: 'POST', pattern: /^\/cases\/([^/]+)\/submit$/, auth: true, handler: submitCase },
  { method: 'POST', pattern: /^\/cases\/([^/]+)\/decision$/, auth: true, handler: decision },
  { method: 'POST', pattern: /^\/cases\/([^/]+)\/assignment$/, auth: true, handler: assignment },
  { method: 'POST', pattern: /^\/cases\/([^/]+)\/report-done$/, auth: true, handler: reportDone },
  { method: 'POST', pattern: /^\/cases\/([^/]+)\/exemption$/, auth: true, handler: requestExemption },
  { method: 'POST', pattern: /^\/cases\/([^/]+)\/exemption\/resolve$/, auth: true, handler: resolveExemption },
  { method: 'POST', pattern: /^\/cases\/([^/]+)\/makeup$/, auth: true, handler: scheduleMakeup },
  { method: 'GET', pattern: /^\/cases\/([^/]+)\/periods$/, auth: true, handler: listPeriods },
  { method: 'GET', pattern: /^\/cases\/([^/]+)\/substitutes$/, auth: true, handler: listSubstitutes },
  { method: 'GET', pattern: /^\/delegations$/, auth: true, handler: listDelegations },
  { method: 'POST', pattern: /^\/delegations$/, auth: true, handler: createDelegation },
  { method: 'DELETE', pattern: /^\/delegations\/([^/]+)$/, auth: true, handler: revokeDelegation },
]

/** Thay cho fetch: nhận cùng đối số, trả Response như server thật. */
export async function mockFetch(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
  const url = new URL(typeof input === 'string' ? input : input instanceof URL ? input.href : input.url)
  const path = url.pathname.replace(/^\/api\/v1/, '')
  const method = (init?.method ?? 'GET').toUpperCase()
  const headers = new Headers(init?.headers)
  let body: Record<string, unknown> = {}
  if (typeof init?.body === 'string' && init.body) {
    try {
      body = JSON.parse(init.body)
    } catch {
      return err(400, 'validation_failed', 'Dữ liệu không hợp lệ')
    }
  }

  const viewerNow = userFromAuth(headers)
  const assistant = mockAssistant(method, path, viewerNow, body, url.searchParams, USERS)
  if (assistant) return assistant
  // Mock không có cookie làm mới: tải lại trang là đăng nhập lại (dữ liệu mock cũng về ban đầu khi tải lại).
  if (method === 'POST' && path === '/auth/refresh') return err(401, 'unauthenticated', 'Chưa đăng nhập')
  if (method === 'POST' && path === '/auth/logout') return new Response(null, { status: 204 })
  if (method === 'POST' && path === '/auth/switch-role') {
    if (!viewerNow) return err(401, 'unauthenticated', 'Thiếu token đăng nhập')
    if (body.role !== viewerNow.role) return err(403, 'forbidden', 'Bạn không có vai trò này')
    return json({ access_token: headers.get('Authorization')!.slice(7), user: viewerNow })
  }

  for (const r of ROUTES) {
    const m = r.pattern.exec(path)
    if (r.method !== method || !m) continue
    const user = userFromAuth(headers)
    viewer = user
    if (r.auth && !user) return err(401, 'unauthenticated', headers.get('Authorization') ? 'Token không hợp lệ' : 'Thiếu token đăng nhập')
    return r.handler({ user, body, query: url.searchParams, headers, id: m[1] ? decodeURIComponent(m[1]) : undefined })
  }
  return err(404, 'not_found', `Mock chưa hỗ trợ ${method} ${path}`)
}
