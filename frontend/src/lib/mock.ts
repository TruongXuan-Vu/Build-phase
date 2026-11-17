/**
 * Backend giả chạy trong trình duyệt (VITE_USE_MOCK=true hoặc `npm run dev:mock`): không cần FastAPI.
 * Theo QUY TRÌNH V2 (ý kiến thành viên nhóm, chưa kiểm chứng với trường): duyệt MỘT bước theo cơ sở (hiệu trưởng,
 * hoặc BGH được ủy quyền hiệu lực cho cơ sở của đơn), tổ trưởng không duyệt, hiệu trưởng không tạo đơn, người thay
 * không từ chối tùy ý (báo hoàn thành hoặc xin miễn), người điều phối xử lý xin miễn bằng giữ/đổi người/dạy bù.
 * Hình dạng response, mã lỗi {"error": {code, message, fields?}}, quy tắc quyền xem và khóa version khớp backend thật
 * (nhánh feature/case-fsm, docs/api-contract.md). Dữ liệu nằm trong bộ nhớ, tải lại trang là về ban đầu.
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
  Delegation,
  DecisionAction,
  SubstituteProposal,
  User,
} from '../types/api.ts'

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

// Cấu hình mẫu của backend (DEFAULT_PACK): ai tạo/gửi đơn, ai điều phối, ai được bố trí dạy thay.
const APPROVER_ROLE = 'principal'
const DELEGATE_ROLE = 'bgh'
const REQUESTER_ROLES = ['teacher', 'dept_head', 'bgh']
const COORDINATOR_ROLES = ['dept_head', 'principal', 'bgh']
const SUBSTITUTE_ROLES = ['teacher', 'dept_head']
const VIEW_ALL_ROLES = [APPROVER_ROLE, 'admin']

function todayIso(offsetDays = 0): string {
  const d = new Date()
  d.setDate(d.getDate() + offsetDays)
  return d.toISOString().slice(0, 10)
}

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

interface Db {
  cases: Case[]
  steps: Record<string, ApprovalStep[]>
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
  const proposal = (caseId: string, teacher: string, status: SubstituteProposal['status'], reason: string | null = null): SubstituteProposal => ({
    id: `p-${caseId}-1`,
    case_id: caseId,
    teacher_id: teacher,
    rank: 1,
    reason: null,
    violations: [],
    status,
    exemption_reason: reason,
    created_at: '2026-11-17T09:31:00.000000Z',
  })
  return {
    cases: [
      makeCase('c-draft', 'u-teacher', 'draft', 1, 2),
      makeCase('c-wait', 'u-teacher', 'awaiting_approval', 2, 2),
      makeCase('c-wait-van', 'u-teacher-van', 'awaiting_approval', 2, 2),
      makeCase('c-wait-b', 'u-teacher-b', 'awaiting_approval', 2, 2),
      makeCase('c-await', 'u-teacher', 'awaiting_substitute', 3, 2),
      makeCase('c-assigned', 'u-teacher2', 'substitute_assigned', 4, 2),
      makeCase('c-exempt', 'u-teacher', 'exemption_requested', 5, 2),
      makeCase('c-makeup', 'u-teacher-van', 'makeup_pending', 4, 2),
    ],
    steps: {
      'c-await': [approve('u-principal')],
      'c-assigned': [approve('u-principal')],
      'c-exempt': [approve('u-bgh')],
      'c-makeup': [approve('u-principal')],
    },
    proposals: {
      'c-assigned': [proposal('c-assigned', 'u-teacher-van', 'assigned')],
      'c-exempt': [proposal('c-exempt', 'u-teacher2', 'exemption_requested', 'Trùng lịch họp phụ huynh')],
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
  if ((db.proposals[c.id] ?? []).some((p) => p.teacher_id === user.id)) return true
  if (user.role === DELEGATE_ROLE) return c.campus_id !== null && c.campus_id in delegatedCampuses(user)
  if (COORDINATOR_ROLES.includes(user.role)) {
    return user.department !== null && userById(c.requester_id)?.department === user.department
  }
  return false
}

function detail(c: Case): CaseDetail {
  return { ...c, approval_steps: db.steps[c.id] ?? [], substitutes: db.proposals[c.id] ?? [], impact: null, citations: [] }
}

function bump(c: Case, patch: Partial<Case>): void {
  Object.assign(c, patch, { version: c.version + 1 })
}

const activeProposal = (c: Case) =>
  (db.proposals[c.id] ?? []).filter((p) => p.status === 'assigned' || p.status === 'exemption_requested').at(-1)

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

const wrongState = (what: string, need: string, c: Case) =>
  err(409, 'invalid_transition', `Chỉ ${what} khi ca ở '${need}', ca đang ở '${c.state}'`)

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
  return json(c)
}

function newProposal(c: Case, teacherId: string): SubstituteProposal {
  const list = (db.proposals[c.id] ??= [])
  list.forEach((p) => {
    if (p.status === 'assigned' || p.status === 'exemption_requested') p.status = 'released'
  })
  const p: SubstituteProposal = {
    id: `p-${c.id}-${list.length + 1}`,
    case_id: c.id,
    teacher_id: teacherId,
    rank: list.length + 1,
    reason: null,
    violations: [],
    status: 'assigned',
    exemption_reason: null,
    created_at: new Date().toISOString(),
  }
  list.push(p)
  return p
}

function validSubstitute(c: Case, teacherId: unknown, current?: string): Response | null {
  const teacher = typeof teacherId === 'string' ? userById(teacherId) : undefined
  if (!teacher || !SUBSTITUTE_ROLES.includes(teacher.role) || teacher.id === c.requester_id) {
    return err(400, 'validation_failed', 'Giáo viên không hợp lệ để dạy thay', ['teacher_id'])
  }
  if (current && teacher.id === current) {
    return err(400, 'validation_failed', 'Phải chọn một giáo viên khác với người hiện được bố trí', ['teacher_id'])
  }
  return null
}

function assignment({ user, id, body }: Ctx): Response {
  const denied = roleGate(user!, COORDINATOR_ROLES)
  if (denied) return denied
  const c = caseForAction(user!, id)
  if (c instanceof Response) return c
  if (typeof body.teacher_id !== 'string') return err(400, 'validation_failed', 'Thiếu hoặc sai trường: teacher_id', ['teacher_id'])
  const bad = versionError(c, body)
  if (bad) return bad
  if (c.state !== 'awaiting_substitute') return wrongState('bố trí người dạy thay', 'awaiting_substitute', c)
  const auth = coordinatorAuthority(user!, c)
  if (auth) return auth
  const invalid = validSubstitute(c, body.teacher_id)
  if (invalid) return invalid
  newProposal(c, body.teacher_id)
  bump(c, { state: 'substitute_assigned' })
  return json(detail(c))
}

function reportDone({ user, id, body }: Ctx): Response {
  const c = caseForAction(user!, id)
  if (c instanceof Response) return c
  const bad = versionError(c, body)
  if (bad) return bad
  if (c.state === 'substitute_assigned') {
    const active = activeProposal(c)
    if (!active) return err(409, 'invalid_transition', 'Chưa có người dạy thay nào được bố trí cho ca này')
    if (active.teacher_id !== user!.id) return err(403, 'forbidden', 'Chỉ người được bố trí dạy thay mới thực hiện được thao tác này')
    active.status = 'done'
  } else if (c.state === 'makeup_pending') {
    const auth = coordinatorAuthority(user!, c)
    if (auth) return auth
  } else {
    return err(409, 'invalid_transition', `Chỉ báo hoàn thành khi ca ở 'substitute_assigned' hoặc 'makeup_pending', ca đang ở '${c.state}'`)
  }
  bump(c, { state: 'completed' })
  return json(detail(c))
}

function requestExemption({ user, id, body }: Ctx): Response {
  const c = caseForAction(user!, id)
  if (c instanceof Response) return c
  const reason = typeof body.reason === 'string' ? body.reason.trim() : ''
  if (!reason) return err(400, 'validation_failed', 'Xin miễn phải kèm lý do', ['reason'])
  const bad = versionError(c, body)
  if (bad) return bad
  if (c.state !== 'substitute_assigned') return wrongState('xin miễn', 'substitute_assigned', c)
  const active = activeProposal(c)
  if (!active) return err(409, 'invalid_transition', 'Chưa có người dạy thay nào được bố trí cho ca này')
  if (active.teacher_id !== user!.id) return err(403, 'forbidden', 'Chỉ người được bố trí dạy thay mới thực hiện được thao tác này')
  active.status = 'exemption_requested'
  active.exemption_reason = reason
  bump(c, { state: 'exemption_requested' })
  return json(detail(c))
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
  if (c.state !== 'exemption_requested') return wrongState('xử lý xin miễn', 'exemption_requested', c)
  const auth = coordinatorAuthority(user!, c)
  if (auth) return auth
  const active = activeProposal(c)
  if (option === 'replace') {
    const invalid = validSubstitute(c, body.teacher_id, active?.teacher_id)
    if (invalid) return invalid
    newProposal(c, String(body.teacher_id))
    bump(c, { state: 'substitute_assigned' })
  } else if (option === 'keep') {
    if (active) {
      active.status = 'assigned'
      active.exemption_reason = null
    }
    bump(c, { state: 'substitute_assigned' })
  } else {
    if (active) active.status = 'released'
    bump(c, { state: 'makeup_pending' })
  }
  return json(detail(c))
}

function scheduleMakeup({ user, id, body }: Ctx): Response {
  const denied = roleGate(user!, COORDINATOR_ROLES)
  if (denied) return denied
  const c = caseForAction(user!, id)
  if (c instanceof Response) return c
  const bad = versionError(c, body)
  if (bad) return bad
  if (c.state !== 'awaiting_substitute') return wrongState('chuyển ca sang chờ dạy bù', 'awaiting_substitute', c)
  const auth = coordinatorAuthority(user!, c)
  if (auth) return auth
  bump(c, { state: 'makeup_pending' })
  return json(detail(c))
}

function listSubstitutes({ user, id }: Ctx): Response {
  const denied = roleGate(user!, COORDINATOR_ROLES)
  if (denied) return denied
  const c = db.cases.find((x) => x.id === id)
  if (!c || !canView(user!, c)) return err(404, 'not_found', 'Không tìm thấy ca nghỉ')
  return json(db.proposals[c.id] ?? [])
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

  for (const r of ROUTES) {
    const m = r.pattern.exec(path)
    if (r.method !== method || !m) continue
    const user = userFromAuth(headers)
    if (r.auth && !user) return err(401, 'unauthenticated', headers.get('Authorization') ? 'Token không hợp lệ' : 'Thiếu token đăng nhập')
    return r.handler({ user, body, query: url.searchParams, headers, id: m[1] ? decodeURIComponent(m[1]) : undefined })
  }
  return err(404, 'not_found', `Mock chưa hỗ trợ ${method} ${path}`)
}
