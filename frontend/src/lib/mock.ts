/**
 * Backend giả chạy trong trình duyệt (VITE_USE_MOCK=true hoặc `npm run dev:mock`): không cần FastAPI.
 * Hình dạng response khớp backend thật (nhánh feature/case-fsm, docs/api-contract.md): cùng trường, cùng mã lỗi
 * {"error": {code, message, fields?}}, cùng quy tắc quyền xem (giáo viên: đơn của mình; tổ trưởng: cùng tổ) và khóa version.
 * Dữ liệu nằm trong bộ nhớ, tải lại trang là về ban đầu. CHỈ để dev và demo, không phải bản mô phỏng đầy đủ.
 *
 * Tài khoản mẫu (mật khẩu chung MOCK_PASSWORD, là dữ liệu dev công khai, KHÔNG phải mật khẩu thật):
 *   teacher@demo.vn, teacher2@demo.vn (Toán), teacher_van@demo.vn (Văn), dept_head@demo.vn (Toán),
 *   dept_head_van@demo.vn (Văn), principal@demo.vn, registrar@demo.vn, admin@demo.vn
 */
import type {
  ApprovalStep,
  Case,
  CaseDetail,
  DecisionAction,
  SubstituteProposal,
  User,
} from '../types/api.ts'

export const MOCK_PASSWORD = 'dev-only-password'
const TENANT = 'demo-school'

const USERS: User[] = [
  { id: 'u-teacher', email: 'teacher@demo.vn', name: 'Giáo viên Mẫu (Toán)', role: 'teacher', teacher_id: 't-001', department: 'Toán' },
  { id: 'u-teacher2', email: 'teacher2@demo.vn', name: 'Giáo viên Toán 2', role: 'teacher', teacher_id: 't-002', department: 'Toán' },
  { id: 'u-teacher-van', email: 'teacher_van@demo.vn', name: 'Giáo viên Văn', role: 'teacher', teacher_id: 't-003', department: 'Văn' },
  { id: 'u-registrar', email: 'registrar@demo.vn', name: 'Giáo vụ Mẫu', role: 'registrar', teacher_id: null, department: null },
  { id: 'u-dept-head', email: 'dept_head@demo.vn', name: 'Tổ trưởng Toán', role: 'dept_head', teacher_id: null, department: 'Toán' },
  { id: 'u-dept-head-van', email: 'dept_head_van@demo.vn', name: 'Tổ trưởng Văn', role: 'dept_head', teacher_id: null, department: 'Văn' },
  { id: 'u-principal', email: 'principal@demo.vn', name: 'Hiệu trưởng Mẫu', role: 'principal', teacher_id: null, department: null },
  { id: 'u-admin', email: 'admin@demo.vn', name: 'Điều phối viên Mẫu', role: 'admin', teacher_id: null, department: null },
].map((u) => ({ ...u, tenant_id: TENANT }))

// Cấu hình duyệt mặc định của backend (pack mẫu): cấp 1 tổ trưởng, cấp 2 hiệu trưởng khi vượt 3 ngày làm việc.
const LEVELS = [
  { level: 1, role: 'dept_head', over: null as number | null },
  { level: 2, role: 'principal', over: 3 },
]

function makeCase(id: string, requester: string, state: string, version: number, days: number, extra: Partial<Case> = {}): Case {
  const to = String(22 + days).padStart(2, '0') // 2026-11-23 là thứ Hai: days ngày làm việc liên tiếp (tối đa 5)
  return {
    id,
    tenant_id: TENANT,
    requester_id: requester,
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
}

function initialDb(): Db {
  const step = (level: number, approver: string, note: string | null = null): ApprovalStep => ({
    level,
    approver_id: approver,
    decision: 'approve',
    note,
    decided_at: '2026-11-17T09:30:00.000000Z',
  })
  return {
    cases: [
      makeCase('c-draft', 'u-teacher', 'draft', 1, 2),
      makeCase('c-l1', 'u-teacher', 'L1_review', 2, 2),
      makeCase('c-l2', 'u-teacher2', 'L2_review', 3, 5),
      makeCase('c-van', 'u-teacher-van', 'L1_review', 2, 2),
      makeCase('c-await', 'u-teacher', 'awaiting_substitute', 3, 2),
    ],
    steps: { 'c-l2': [step(1, 'u-dept-head', 'Đồng ý')], 'c-await': [step(1, 'u-dept-head')] },
    proposals: {},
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

const stripId = (u: User): User => ({ ...u })

function userFromAuth(headers: Headers): User | null {
  const m = /^Bearer mock\.(.+)$/.exec(headers.get('Authorization') ?? '')
  return (m && USERS.find((u) => u.id === m[1])) || null
}

// ---------- quyền xem (giống backend: _scoped_cases) ----------

function canView(user: User, c: Case): boolean {
  if (user.role === 'registrar' || user.role === 'admin' || user.role === 'principal') return true
  if (user.role === 'dept_head') {
    if (!user.department) return false
    return USERS.find((u) => u.id === c.requester_id)?.department === user.department
  }
  const proposed = (db.proposals[c.id] ?? []).some((p) => p.teacher_id === user.id)
  return c.requester_id === user.id || proposed
}

function detail(c: Case): CaseDetail {
  return { ...c, approval_steps: db.steps[c.id] ?? [], substitutes: db.proposals[c.id] ?? [], impact: null, citations: [] }
}

function bump(c: Case, patch: Partial<Case>): void {
  Object.assign(c, patch, { version: c.version + 1 })
}

// ---------- xử lý từng route ----------

interface Ctx {
  user: User | null
  body: Record<string, unknown>
  query: URLSearchParams
  id?: string
}

function login({ body }: Ctx): Response {
  const missing = ['email', 'password'].filter((k) => typeof body[k] !== 'string' || !body[k])
  if (missing.length) return err(400, 'validation_failed', `Thiếu hoặc sai trường: ${missing.join(', ')}`, missing)
  const user = USERS.find((u) => u.email === String(body.email).trim().toLowerCase())
  if (!user || body.password !== MOCK_PASSWORD) return err(401, 'unauthenticated', 'Email hoặc mật khẩu không đúng')
  return json({ access_token: `mock.${user.id}`, user: stripId(user) })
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

function decision({ user, id, body }: Ctx): Response {
  const u = user!
  if (!['dept_head', 'principal'].includes(u.role)) return err(403, 'forbidden', 'Vai trò không được phép thực hiện thao tác này')
  const c = db.cases.find((x) => x.id === id)
  if (!c || !canView(u, c)) return err(404, 'not_found', 'Không tìm thấy ca nghỉ')

  const action = body.action as DecisionAction
  const note = typeof body.note === 'string' ? body.note.trim() : ''
  if (!['approve', 'reject', 'request_changes'].includes(action)) {
    return err(400, 'validation_failed', 'action phải là approve, reject hoặc request_changes', ['action'])
  }
  if (action === 'request_changes' && !note) {
    return err(400, 'validation_failed', 'Yêu cầu sửa phải kèm ghi chú cho giáo viên', ['note'])
  }
  if (typeof body.version !== 'number') return err(400, 'validation_failed', 'Thiếu hoặc sai trường: version', ['version'])
  if (body.version !== c.version) {
    return err(409, 'version_conflict', `Phiên bản đã đổi (hiện tại ${c.version}, bạn gửi ${body.version}); tải lại rồi thử lại`)
  }
  const level = /^L(\d+)_review$/.exec(c.state)?.[1]
  const lv = LEVELS.find((l) => l.level === Number(level))
  if (!lv) return err(409, 'invalid_transition', `Không thể '${action}' khi ca ở '${c.state}' (chưa ở bước duyệt)`)
  if (u.role !== lv.role) return err(403, 'forbidden', `Cấp ${lv.level} do vai trò '${lv.role}' duyệt, không phải '${u.role}'`)
  if (c.requester_id === u.id) return err(403, 'forbidden', 'Không được tự duyệt đơn của chính mình')

  let to: string
  if (action === 'reject') to = 'rejected'
  else if (action === 'request_changes') to = 'changes_requested'
  else {
    const next = LEVELS.find((l) => l.level > lv.level && (l.over === null || c.working_days > l.over))
    to = next ? `L${next.level}_review` : 'awaiting_substitute'
  }
  ;(db.steps[c.id] ??= []).push({
    level: lv.level,
    approver_id: u.id,
    decision: action,
    note: note || null,
    decided_at: new Date().toISOString(),
  })
  bump(c, { state: to })
  return json(c)
}

function assignment({ user, id, body }: Ctx): Response {
  const u = user!
  if (u.role !== 'registrar') return err(403, 'forbidden', 'Vai trò không được phép thực hiện thao tác này')
  const c = db.cases.find((x) => x.id === id)
  if (!c || !canView(u, c)) return err(404, 'not_found', 'Không tìm thấy ca nghỉ')
  if (typeof body.teacher_id !== 'string' || typeof body.version !== 'number') {
    return err(400, 'validation_failed', 'Thiếu hoặc sai trường: teacher_id, version', ['teacher_id', 'version'])
  }
  if (body.version !== c.version) {
    return err(409, 'version_conflict', `Phiên bản đã đổi (hiện tại ${c.version}, bạn gửi ${body.version}); tải lại rồi thử lại`)
  }
  if (c.state !== 'awaiting_substitute') {
    return err(409, 'invalid_transition', `Chỉ chốt người dạy thay khi ca ở awaiting_substitute, ca đang ở '${c.state}'`)
  }
  const teacher = USERS.find((x) => x.id === body.teacher_id)
  if (!teacher || teacher.role !== 'teacher' || teacher.id === c.requester_id) {
    return err(400, 'validation_failed', 'Giáo viên không hợp lệ để dạy thay', ['teacher_id'])
  }
  const list = (db.proposals[c.id] ??= [])
  list.forEach((p) => {
    if (p.status === 'proposed') p.status = 'expired'
  })
  list.push({
    id: `p-${c.id}-${list.length + 1}`,
    case_id: c.id,
    teacher_id: teacher.id,
    rank: list.length + 1,
    reason: null,
    violations: [],
    status: 'proposed',
    created_at: new Date().toISOString(),
  })
  bump(c, {})
  return json(detail(c))
}

type Handler = (ctx: Ctx) => Response
const ROUTES: Array<{ method: string; pattern: RegExp; auth: boolean; handler: Handler }> = [
  { method: 'POST', pattern: /^\/auth\/login$/, auth: false, handler: login },
  { method: 'GET', pattern: /^\/me$/, auth: true, handler: ({ user }) => json(stripId(user!)) },
  { method: 'GET', pattern: /^\/cases$/, auth: true, handler: listCases },
  { method: 'GET', pattern: /^\/cases\/([^/]+)$/, auth: true, handler: getCase },
  { method: 'POST', pattern: /^\/cases\/([^/]+)\/decision$/, auth: true, handler: decision },
  { method: 'POST', pattern: /^\/cases\/([^/]+)\/assignment$/, auth: true, handler: assignment },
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
    return r.handler({ user, body, query: url.searchParams, id: m[1] ? decodeURIComponent(m[1]) : undefined })
  }
  return err(404, 'not_found', `Mock chưa hỗ trợ ${method} ${path}`)
}
