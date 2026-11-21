// Phần mock cho màn Trợ lý (chỉ chạy ở `npm run dev:mock`): luồng và thẻ lấy từ fixture dùng chung với backend
// (tests/fixtures/cards), stream chat trả lời bằng vài luật đơn giản, nhật ký và danh bạ mẫu. KHÔNG tự suy quyền: thẻ nào
// có nút gì là như fixture. Bấm một nút của thẻ fixture thì luồng đó được đánh dấu "đã lưu" (mất nút, có dấu) để thấy
// được luồng khóa nút và tải lại; dữ liệu ca thật của mock (mock.ts) không đổi.

import { cardFixtures } from '../cards/fixtures.ts'
import type { Card, ThreadDetail, ThreadSummary } from '../cards/types.ts'
import type { AuditFeedEntry, Campus, DirectoryUser, User } from '../types/api.ts'

/** Fixture nào hiện cho vai trò nào (mỗi fixture dựng cho một người xem cụ thể). */
const BY_ROLE: Record<string, string[]> = {
  teacher: ['own_request_draft', 'own_request_awaiting_approval', 'assigned_to_me_ready', 'assigned_to_me_too_early'],
  dept_head: ['period_plan_no_suggestions', 'pending_approval_dept_head_locked', 'makeup_pending_coordinator', 'own_request_approved'],
  principal: [
    'pending_approval_principal',
    'period_plan_with_suggestions',
    'replan_principal',
    'delegation_draft_principal_expiring',
    'delegation_draft_principal_revoked',
  ],
  bgh: ['pending_approval_decided_by_other', 'delegation_draft_delegate_readonly'],
  admin: ['period_plan_admin_locked', 'replan_admin_locked', 'makeup_pending_admin_locked'],
}

const saved: Record<string, string> = {} // fixture -> nhãn nút đã bấm
let lastOpened: string | null = null

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

/** Đổi id luồng của fixture thành id riêng (mọi fixture dùng chung case-1) để sidebar phân biệt được. */
function retag(name: string, d: ThreadDetail): ThreadDetail {
  const id = `${d.thread.id.split(':')[0]}:${name}`
  const label = saved[name]
  const cards: Card[] = d.cards.map((c) => ({
    ...c,
    id: `${id}/${c.type}`,
    thread_id: id,
    actions: label ? [] : c.actions,
    stamp: label ? { text: `Bạn đã bấm "${label}" (mock, không đổi dữ liệu)`, at: null, actor_id: null } : c.stamp,
  }))
  return {
    thread: { ...d.thread, id, group: label ? 'done' : d.thread.group, subtitle: label ? 'Đã lưu (mock)' : d.thread.subtitle },
    cards,
  }
}

function threadsFor(user: User): ThreadSummary[] {
  return (BY_ROLE[user.role] ?? []).filter((n) => cardFixtures[n]).map((n) => retag(n, structuredClone(cardFixtures[n])).thread)
}

const CITE = {
  id: 'PACK-LEAVE-SICK',
  source: 'Pack của trường',
  title: 'Nghỉ ốm',
  text: 'Nghỉ ốm cần kèm giấy tờ theo quy chế (ngưỡng ngày chờ trường xác nhận).',
}

function sse(events: [string, unknown][]): Response {
  const text = events.map(([e, d]) => `event: ${e}\ndata: ${JSON.stringify(d)}\n\n`).join('')
  return new Response(text, { status: 200, headers: { 'Content-Type': 'text/event-stream' } })
}

function fold(s: string): string {
  return s
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .replace(/đ/g, 'd')
    .toLowerCase()
}

function chatStream(user: User, body: Record<string, unknown>): Response {
  const msg = String(body.message ?? '')
  const f = fold(msg)
  const sid = typeof body.session_id === 'string' ? body.session_id : `mock-${Date.now().toString(36)}`
  const head: [string, unknown][] = [
    ['meta', { session_id: sid }],
    ['status', { text: 'Đang hiểu câu hỏi' }],
    ['status', { text: 'Tra cứu thông tin: dữ liệu mẫu (chế độ mock)', step: true }],
    ['status', { text: 'Đang soạn câu trả lời' }],
  ]
  if (f.includes('loi') && f.includes('thu')) return sse([...head, ['error', { code: 'llm_unavailable', message: 'Trợ lý tạm thời không trả lời được. Thẻ và nút vẫn dùng được.' }]])
  if (/(duyet|bo tri|huy) giup/.test(f))
    return sse([...head, ['done', { session_id: sid, response: 'Trợ lý không tự duyệt, bố trí, gửi hay hủy. Mở luồng của ca ở thanh bên và bấm nút trên thẻ.', citations: [] }]])
  if (/(xin nghi|nghi om|nghi phep)/.test(f) && !msg.includes('?')) {
    const draft = structuredClone(cardFixtures[/\d/.test(msg) ? 'leave_draft_ready' : 'leave_draft_missing_fields'].cards[0])
    draft.id = `chat:${sid}/leave_draft`
    draft.thread_id = `chat:${sid}`
    return sse([
      ...head,
      ['card', { card: draft }],
      ['done', { session_id: sid, response: 'Đã soạn bản nháp đơn (chưa gửi, chưa lưu). Bấm "Tạo đơn nháp" trên thẻ để lưu.', citations: [] }],
    ])
  }
  if (f.includes('?') || /(quy dinh|giay|ai duyet|ai dieu phoi)/.test(f))
    return sse([...head, ['done', { session_id: sid, response: `${CITE.text} [${CITE.id}]`, citations: [CITE] }]])
  const mine = threadsFor(user)
  return sse([
    ...head,
    [
      'done',
      {
        session_id: sid,
        response: mine.length
          ? `Bạn có ${mine.length} việc ở thanh bên; việc cần bạn xử lý xếp trên cùng.`
          : 'Tôi giúp được: soạn đơn xin nghỉ, xem đơn của bạn, xem tiết dạy thay, tra quy chế.',
        citations: [],
      },
    ],
  ])
}

const CAMPUSES: Campus[] = [
  { id: 'campus-a', name: 'Cơ sở A' },
  { id: 'campus-b', name: 'Cơ sở B' },
]

function directory(users: User[], query: URLSearchParams): DirectoryUser[] {
  const role = query.get('role')
  const q = fold(query.get('q') ?? '')
  return users
    .filter((u) => !role || u.role === role)
    .filter((u) => !q || fold(u.name).includes(q))
    .map((u) => ({
      id: u.id,
      name: u.name,
      role: u.role,
      roles: [u.role],
      role_labels: [u.role],
      department: u.department,
      campus_id: u.campus_id,
      campus_name: CAMPUSES.find((c) => c.id === u.campus_id)?.name ?? null,
    }))
}

const AUDIT: AuditFeedEntry[] = [
  { id: 6, at: '2026-11-18T01:07:00Z', action: 'case.assign', action_label: 'Bố trí người thay', actor_id: 'u-dept-head', actor_name: 'Tổ trưởng Toán', case_id: 'case-1', requester_name: 'Giáo viên Mẫu', tool_result: { from: 'awaiting_substitute', to: 'substitute_assigned' } },
  { id: 5, at: '2026-11-18T01:05:00Z', action: 'case.approve', action_label: 'Duyệt đơn', actor_id: 'u-principal', actor_name: 'Hiệu trưởng Mẫu', case_id: 'case-1', requester_name: 'Giáo viên Mẫu', tool_result: { from: 'awaiting_approval', to: 'awaiting_substitute' } },
  { id: 4, at: '2026-11-18T00:52:00Z', action: 'delegation.create', action_label: 'Ủy quyền duyệt', actor_id: 'u-principal', actor_name: 'Hiệu trưởng Mẫu', case_id: null, requester_name: null, tool_result: null },
  { id: 3, at: '2026-11-17T09:10:00Z', action: 'case.submit', action_label: 'Gửi duyệt', actor_id: 'u-teacher', actor_name: 'Giáo viên Mẫu', case_id: 'case-1', requester_name: 'Giáo viên Mẫu', tool_result: { from: 'draft', to: 'awaiting_approval' } },
  { id: 2, at: '2026-11-17T09:00:00Z', action: 'case.create', action_label: 'Tạo đơn', actor_id: 'u-teacher', actor_name: 'Giáo viên Mẫu', case_id: 'case-1', requester_name: 'Giáo viên Mẫu', tool_result: null },
]

function auditFeed(query: URLSearchParams): AuditFeedEntry[] {
  const action = query.get('action') ?? ''
  const caseId = query.get('case_id') ?? ''
  const q = fold(query.get('q') ?? '')
  return AUDIT.filter((e) => e.action.startsWith(action))
    .filter((e) => !caseId || e.case_id === caseId)
    .filter((e) => !q || fold(`${e.actor_name} ${e.requester_name} ${e.case_id} ${e.action_label}`).includes(q))
}

/** Trả Response nếu yêu cầu thuộc phần Trợ lý; null để mock.ts xử lý tiếp. */
export function mockAssistant(
  method: string,
  path: string,
  user: User | null,
  body: Record<string, unknown>,
  query: URLSearchParams,
  users: User[],
): Response | null {
  if (!user) return null
  if (method === 'GET' && path === '/threads') return json(threadsFor(user))
  const t = /^\/threads\/(.+)$/.exec(path)
  if (method === 'GET' && t) {
    const name = decodeURIComponent(t[1]).split(':')[1]
    if (!name || !cardFixtures[name] || !(BY_ROLE[user.role] ?? []).includes(name))
      return json({ error: { code: 'not_found', message: 'Không tìm thấy luồng' } }, 404)
    lastOpened = name
    return json(retag(name, structuredClone(cardFixtures[name])))
  }
  if (method === 'POST' && path === '/chat/stream') return chatStream(user, body)
  if (method === 'POST' && path === '/chat/resume') return json({ session_id: body.session_id, response: 'Đã ghi nhận.' })
  if (method === 'GET' && path === '/campuses') return json(CAMPUSES)
  if (method === 'GET' && path === '/users') return json(directory(users, query))
  if (method === 'GET' && path === '/audit') {
    if (!['principal', 'bgh', 'admin'].includes(user.role))
      return json({ error: { code: 'forbidden', message: 'Nhật ký toàn trường chỉ dành cho hiệu trưởng, quản trị và người được ủy quyền duyệt' } }, 403)
    return json({ items: auditFeed(query), next_before_id: null })
  }
  // nút của thẻ fixture (ca "case-1", ủy quyền "del-1"): đánh dấu luồng đang mở là đã lưu
  if (method !== 'GET' && lastOpened && (/^\/cases\/case-1(\/|$)/.test(path) || /^\/delegations\/del-1$/.test(path))) {
    const card = cardFixtures[lastOpened]?.cards.flatMap((c) => c.actions).find((a) => a.path === `/api/v1${path}` && a.method === method)
    saved[lastOpened] = card?.label ?? 'Lưu'
    return json({ ok: true })
  }
  return null
}
