import { beforeEach, describe, expect, it } from 'vitest'
import { ApiError, createApi } from './api.ts'
import { MOCK_PASSWORD, mockFetch, resetMock, setMockToday } from './mock.ts'

// Dùng đúng lớp API thật, chỉ thay fetch bằng mockFetch: kiểm tra hình dạng response và lỗi chuẩn (Quy trình v2).
let token: string | null = null
const api = createApi({
  fetch: mockFetch,
  getBaseUrl: () => 'http://localhost:8000',
  getToken: () => token,
  onUnauthorized: () => {
    token = null
  },
})

async function loginAs(email: string) {
  const res = await api.login(email, MOCK_PASSWORD)
  token = res.access_token
  return res
}

const ids = async (email: string, params = {}) => {
  await loginAs(email)
  return (await api.listCases(params)).map((c) => c.id).sort()
}

describe('mock backend (Quy trình v2): xác thực', () => {
  beforeEach(() => {
    resetMock()
    token = null
  })

  it('/auth/login trả {access_token, user} có department và campus_id; sai mật khẩu và email lạ cùng thông điệp', async () => {
    const res = await loginAs('bgh@demo.vn')
    expect(res.access_token).toMatch(/^mock\./)
    expect(res.user).toMatchObject({ role: 'bgh', campus_id: 'campus-a', department: null, tenant_id: 'demo-school' })
    const bad = await api.login('bgh@demo.vn', 'sai').catch((e: unknown) => e)
    const unknown = await api.login('khong-co@demo.vn', MOCK_PASSWORD).catch((e: unknown) => e)
    expect(bad).toMatchObject({ status: 401, code: 'unauthenticated' })
    expect((unknown as ApiError).message).toBe((bad as ApiError).message)
    await expect(api.login('a@x.vn', '')).rejects.toMatchObject({ status: 400, fields: ['password'] })
  })

  it('/me cần token', async () => {
    await expect(api.me()).rejects.toMatchObject({ status: 401 })
    await loginAs('dept_head@demo.vn')
    expect(await api.me()).toMatchObject({ id: 'u-dept-head', role: 'dept_head', department: 'Toán', campus_id: 'campus-a' })
  })

  it('không còn tài khoản giáo vụ (registrar)', async () => {
    await expect(api.login('registrar@demo.vn', MOCK_PASSWORD)).rejects.toMatchObject({ status: 401 })
  })
})

describe('mock backend (Quy trình v2): phạm vi xem', () => {
  beforeEach(() => {
    resetMock()
    token = null
  })

  it('giáo viên: đơn của mình và ca được bố trí; tổ trưởng: cùng tổ; hiệu trưởng và admin: cả trường', async () => {
    expect(await ids('teacher@demo.vn')).toEqual(['c-await', 'c-draft', 'c-exempt', 'c-wait'])
    expect(await ids('teacher2@demo.vn')).toEqual(['c-assigned', 'c-exempt']) // đơn của mình + ca mình được bố trí
    expect(await ids('dept_head@demo.vn')).toEqual(['c-assigned', 'c-await', 'c-draft', 'c-exempt', 'c-wait', 'c-wait-b'])
    expect(await ids('dept_head_van@demo.vn')).toEqual(['c-makeup', 'c-wait-van'])
    expect(await ids('principal@demo.vn')).toHaveLength(8)
    expect(await ids('admin@demo.vn')).toHaveLength(8)
  })

  it('BGH chỉ thấy cơ sở đang được ủy quyền; chưa ủy quyền thì không thấy ca nào', async () => {
    const a = await ids('bgh@demo.vn')
    expect(a).not.toContain('c-wait-b')
    expect(a).toContain('c-wait')
    expect(await ids('bgh_b@demo.vn')).toEqual([])
  })

  it('lọc theo state; ca ngoài phạm vi là 404', async () => {
    expect(await ids('principal@demo.vn', { state: 'awaiting_approval' })).toEqual(['c-wait', 'c-wait-b', 'c-wait-van'])
    await loginAs('dept_head@demo.vn')
    await expect(api.getCase('c-wait-van')).rejects.toMatchObject({ status: 404, code: 'not_found' })
    const d = await api.getCase('c-assigned')
    expect(d).toMatchObject({ state: 'substitute_assigned', impact: null, citations: [] })
    expect(d.substitutes[0]).toMatchObject({ status: 'assigned', exemption_reason: null })
  })
})

describe('mock backend (Quy trình v2): tạo đơn và duyệt một bước', () => {
  beforeEach(() => {
    resetMock()
    token = null
  })

  it('giáo viên, tổ trưởng và BGH tạo và gửi đơn; hiệu trưởng bị chặn với thông điệp rõ', async () => {
    const body = { leave_type: 'annual', date_from: '2026-11-23', date_to: '2026-11-24', reason: 'x' }
    for (const email of ['teacher@demo.vn', 'dept_head@demo.vn', 'bgh@demo.vn']) {
      await loginAs(email)
      const c = await api.createCase(body)
      expect(c).toMatchObject({ state: 'draft', version: 1 })
      expect((await api.submitCase(c.id, 1)).state).toBe('awaiting_approval')
    }
    await loginAs('principal@demo.vn')
    await expect(api.createCase(body)).rejects.toMatchObject({ status: 403 })
    await expect(api.createCase(body)).rejects.toThrow(/ngoài hệ thống/)
  })

  it('hiệu trưởng duyệt một bước: đủ sang awaiting_substitute, version tăng, một bước duyệt', async () => {
    await loginAs('principal@demo.vn')
    const c = await api.decide('c-wait-b', { action: 'approve', note: 'OK', version: 2 })
    expect(c).toMatchObject({ state: 'awaiting_substitute', version: 3 })
    expect((await api.getCase('c-wait-b')).approval_steps).toMatchObject([{ level: 1, approver_id: 'u-principal' }])
  })

  it('BGH có ủy quyền duyệt cơ sở A; đơn cơ sở B thì không thấy (404)', async () => {
    await loginAs('bgh@demo.vn')
    expect((await api.decide('c-wait-van', { action: 'approve', version: 2 })).state).toBe('awaiting_substitute')
    await expect(api.decide('c-wait-b', { action: 'approve', version: 2 })).rejects.toMatchObject({ status: 404 })
  })

  it('tổ trưởng và giáo viên không duyệt được (403); người đến sau nhận 409', async () => {
    await loginAs('dept_head@demo.vn')
    const err = await api.decide('c-wait', { action: 'approve', version: 2 }).catch((e: unknown) => e)
    expect(err).toMatchObject({ status: 403, code: 'forbidden' })
    expect((err as ApiError).message).toMatch(/Tổ trưởng không duyệt/)
    await loginAs('teacher@demo.vn')
    await expect(api.decide('c-wait', { action: 'approve', version: 2 })).rejects.toMatchObject({ status: 403 })

    await loginAs('principal@demo.vn')
    await api.decide('c-wait', { action: 'approve', version: 2 })
    await expect(api.decide('c-wait', { action: 'approve', version: 2 })).rejects.toMatchObject({ status: 409, code: 'version_conflict' })
    await expect(api.decide('c-wait', { action: 'approve', version: 3 })).rejects.toMatchObject({ status: 409, code: 'invalid_transition' })
  })

  it('lỗi nhập: request_changes thiếu note, action lạ', async () => {
    await loginAs('principal@demo.vn')
    await expect(api.decide('c-wait', { action: 'request_changes', version: 2 })).rejects.toMatchObject({ status: 400, fields: ['note'] })
    await expect(api.decide('c-wait', { action: 'explode' as never, version: 2 })).rejects.toMatchObject({ status: 400, fields: ['action'] })
  })

  it('hủy trước khi duyệt xong dùng If-Match; sau duyệt 409', async () => {
    await loginAs('teacher@demo.vn')
    expect((await api.cancelCase('c-wait', 2)).state).toBe('cancelled')
    await expect(api.cancelCase('c-await', 3)).rejects.toMatchObject({ status: 409 })
  })
})

describe('mock backend (Quy trình v2): ủy quyền', () => {
  beforeEach(() => {
    resetMock()
    token = null
  })

  it('hiệu trưởng xem tất cả; BGH chỉ xem của mình; vai trò khác 403', async () => {
    await loginAs('principal@demo.vn')
    expect(await api.listDelegations()).toMatchObject([{ delegate_id: 'u-bgh', campus_id: 'campus-a', active: true, revoked_at: null }])
    await loginAs('bgh@demo.vn')
    expect(await api.listDelegations()).toHaveLength(1)
    await loginAs('bgh_b@demo.vn')
    expect(await api.listDelegations()).toEqual([])
    await loginAs('dept_head@demo.vn')
    await expect(api.listDelegations()).rejects.toMatchObject({ status: 403 })
  })

  it('tạo ủy quyền cho bgh_b thì bgh_b duyệt được cơ sở B; thu hồi thì 403 nêu rõ', async () => {
    await loginAs('principal@demo.vn')
    const d = await api.createDelegation({ delegate_id: 'u-bgh-b', campus_id: 'campus-b', valid_from: '2020-01-01', valid_to: '2999-12-31' })
    expect(d).toMatchObject({ active: true, principal_id: 'u-principal' })
    await loginAs('bgh_b@demo.vn')
    expect((await api.getCase('c-wait-b')).id).toBe('c-wait-b')

    await loginAs('principal@demo.vn')
    const revoked = await api.revokeDelegation(d.id)
    expect(revoked.active).toBe(false)
    await expect(api.revokeDelegation(d.id)).rejects.toMatchObject({ status: 409 })

    await loginAs('bgh_b@demo.vn')
    const err = await api.decide('c-wait-b', { action: 'approve', version: 2 }).catch((e: unknown) => e)
    expect(err).toMatchObject({ status: 403 })
    expect((err as ApiError).message).toMatch(/hết hạn hoặc bị thu hồi/)
  })

  it('ủy quyền hết hạn không có hiệu lực; chỉ hiệu trưởng tạo; delegate phải là bgh', async () => {
    await loginAs('principal@demo.vn')
    const old = await api.createDelegation({ delegate_id: 'u-bgh-b', campus_id: 'campus-b', valid_from: '2020-01-01', valid_to: '2020-12-31' })
    expect(old.active).toBe(false)
    await expect(api.createDelegation({ delegate_id: 'u-teacher', campus_id: 'campus-a', valid_from: '2026-01-01', valid_to: '2026-02-01' })).rejects.toMatchObject({ status: 400, fields: ['delegate_id'] })
    await expect(api.createDelegation({ delegate_id: 'u-bgh', campus_id: 'campus-a', valid_from: '2026-02-01', valid_to: '2026-01-01' })).rejects.toMatchObject({ status: 400, fields: ['valid_to'] })
    await loginAs('bgh@demo.vn')
    await expect(api.createDelegation({ delegate_id: 'u-bgh-b', campus_id: 'campus-b', valid_from: '2026-01-01', valid_to: '2026-02-01' })).rejects.toMatchObject({ status: 403 })
  })
})

describe('mock backend (Quy trình v2): bố trí, xin miễn, dạy bù', () => {
  beforeEach(() => {
    resetMock()
    setMockToday('2026-12-31') // sau mọi ngày mẫu: người thay báo xong được
    token = null
  })

  it('tổ trưởng cùng tổ bố trí người thay: ca sang substitute_assigned, bản ghi assigned', async () => {
    await loginAs('dept_head@demo.vn')
    const res = await api.assign('c-await', { teacher_id: 'u-dept-head-van', version: 3 }) // dạng cũ: áp cho mọi tiết đang open
    expect(res).toMatchObject({ state: 'substitute_assigned', version: 4 })
    expect(res.periods.map((p) => [p.status, p.teacher_id])).toEqual([['assigned', 'u-dept-head-van'], ['assigned', 'u-dept-head-van']])
    expect(res.substitutes).toMatchObject([
      { teacher_id: 'u-dept-head-van', rank: 1, status: 'assigned', violations: [] },
      { teacher_id: 'u-dept-head-van', rank: 1, status: 'assigned' }, // rank đếm theo từng tiết
    ])
  })

  it('bố trí: tổ trưởng khác tổ 404, giáo viên 403, giáo viên không hợp lệ 400, lệch version 409', async () => {
    await loginAs('dept_head_van@demo.vn')
    await expect(api.assign('c-await', { teacher_id: 'u-teacher2', version: 3 })).rejects.toMatchObject({ status: 404 })
    await loginAs('teacher2@demo.vn')
    await expect(api.assign('c-await', { teacher_id: 'u-teacher2', version: 3 })).rejects.toMatchObject({ status: 403 }) // route chỉ cho người điều phối
    await loginAs('principal@demo.vn')
    await expect(api.assign('c-await', { teacher_id: 'u-teacher', version: 3 })).rejects.toMatchObject({ status: 400, fields: ['teacher_id'] })
    await expect(api.assign('c-await', { teacher_id: 'u-principal', version: 3 })).rejects.toMatchObject({ status: 400 })
    await expect(api.assign('c-await', { teacher_id: 'u-teacher2', version: 1 })).rejects.toMatchObject({ status: 409, code: 'version_conflict' })
    await expect(api.assign('c-wait', { teacher_id: 'u-teacher2', version: 2 })).rejects.toMatchObject({ status: 409, code: 'invalid_transition' })
  })

  it('người thay báo hoàn thành; người khác 403', async () => {
    await loginAs('teacher@demo.vn')
    await expect(api.reportDone('c-assigned', { version: 4 })).rejects.toMatchObject({ status: 404 }) // không thấy ca
    await loginAs('dept_head@demo.vn')
    await expect(api.reportDone('c-assigned', { version: 4 })).rejects.toMatchObject({ status: 403 })
    await loginAs('teacher_van@demo.vn')
    expect(await api.reportDone('c-assigned', { version: 4 })).toMatchObject({ state: 'completed', version: 5 })
  })

  it('người thay xin miễn phải có lý do; không có endpoint từ chối', async () => {
    await loginAs('teacher_van@demo.vn')
    await expect(api.requestExemption('c-assigned', { reason: '  ', version: 4 })).rejects.toMatchObject({ status: 400, fields: ['reason'] })
    const res = await api.requestExemption('c-assigned', { reason: 'Họp phụ huynh', version: 4 })
    expect(res).toMatchObject({ state: 'exemption_requested', version: 5 })
    expect(res.substitutes[0]).toMatchObject({ status: 'exemption_requested', exemption_reason: 'Họp phụ huynh' })
  })

  it('xử lý xin miễn: giữ phân công, đổi người, hoặc xếp dạy bù', async () => {
    await loginAs('dept_head@demo.vn')
    const keep = await api.resolveExemption('c-exempt', { option: 'keep', version: 5 })
    expect(keep).toMatchObject({ state: 'substitute_assigned' })
    expect(keep.substitutes[1]).toMatchObject({ status: 'assigned', exemption_reason: null })

    resetMock()
    await loginAs('dept_head@demo.vn')
    await expect(api.resolveExemption('c-exempt', { option: 'replace', version: 5 })).rejects.toMatchObject({ status: 400, fields: ['teacher_id'] })
    await expect(api.resolveExemption('c-exempt', { option: 'replace', teacher_id: 'u-teacher2', version: 5 })).rejects.toMatchObject({ status: 400, fields: ['teacher_id'] })
    const replaced = await api.resolveExemption('c-exempt', { option: 'replace', teacher_id: 'u-dept-head-van', version: 5 })
    expect(replaced.substitutes.map((p) => [p.teacher_id, p.status])).toEqual([
      ['u-dept-head', 'assigned'], // tiết 1 giữ nguyên
      ['u-teacher2', 'released'],
      ['u-dept-head-van', 'assigned'],
    ])

    resetMock()
    await loginAs('principal@demo.vn')
    const makeup = await api.resolveExemption('c-exempt', { option: 'makeup', version: 5 })
    expect(makeup).toMatchObject({ state: 'substitute_assigned' }) // còn tiết 1 đang assigned
    expect(makeup.periods.map((p) => p.status)).toEqual(['assigned', 'makeup'])
    expect(makeup.substitutes[1].status).toBe('released')
  })

  it('không tìm được người thay: chuyển chờ dạy bù, rồi người điều phối xác nhận đã dạy bù', async () => {
    await loginAs('dept_head@demo.vn')
    expect(await api.scheduleMakeup('c-await', { note: 'Dạy bù thứ Bảy', version: 3 })).toMatchObject({ state: 'makeup_pending', version: 4 })
    await loginAs('dept_head_van@demo.vn')
    expect(await api.reportDone('c-makeup', { version: 4 })).toMatchObject({ state: 'completed' })
    await loginAs('teacher_van@demo.vn')
    await expect(api.reportDone('c-makeup', { version: 5 })).rejects.toMatchObject({ status: 409 })
  })

  it('danh sách bố trí chỉ cho người điều phối', async () => {
    await loginAs('dept_head@demo.vn')
    expect(await api.substitutes('c-assigned')).toHaveLength(2) // hai tiết, mỗi tiết một bản ghi
    await loginAs('teacher@demo.vn')
    await expect(api.substitutes('c-assigned')).rejects.toMatchObject({ status: 403 })
  })

  it('route chưa hỗ trợ trả 404 chuẩn thay vì treo', async () => {
    await loginAs('teacher@demo.vn')
    await expect(api.audit('c-wait')).rejects.toMatchObject({ status: 404, code: 'not_found' })
  })
})

describe('mock backend: bố trí THEO TỪNG TIẾT', () => {
  const put = (period_id: string, teacher_id: string) => ({ period_id, teacher_id })

  beforeEach(() => {
    resetMock()
    setMockToday('2026-12-31') // sau mọi ngày mẫu: người thay báo xong được
    token = null
  })

  /** u-teacher nghỉ T2 đến T6 (23/11 đến 27/11), hiệu trưởng duyệt: 4 tiết từ thời khóa biểu mẫu. */
  async function approvedCase() {
    await loginAs('teacher@demo.vn')
    const created = await api.createCase({ leave_type: 'annual', date_from: '2026-11-23', date_to: '2026-11-27', reason: 'Việc nhà' })
    await api.submitCase(created.id, 1)
    await loginAs('principal@demo.vn')
    await api.decide(created.id, { action: 'approve', version: 2 })
    return api.getCase(created.id)
  }

  it('chưa duyệt thì chưa có tiết', async () => {
    await loginAs('teacher@demo.vn')
    const created = await api.createCase({ leave_type: 'annual', date_from: '2026-11-23', date_to: '2026-11-27', reason: 'x' })
    expect((await api.getCase(created.id)).periods).toEqual([])
    await api.submitCase(created.id, 1)
    expect((await api.getCase(created.id)).periods).toEqual([])
  })

  it('sinh đúng 4 tiết: T2 tiết 1, T2 tiết 3, T4 tiết 2, T6 tiết 4; GET /periods trả cùng danh sách', async () => {
    const detail = await approvedCase()
    expect(detail.state).toBe('awaiting_substitute')
    expect(detail.periods.map((p) => [p.date, p.period, p.class_id, p.status])).toEqual([
      ['2026-11-23', 1, '6A', 'open'],
      ['2026-11-23', 3, '7A', 'open'],
      ['2026-11-25', 2, '6A', 'open'],
      ['2026-11-27', 4, '7A', 'open'],
    ])
    expect(await api.periods(detail.id)).toEqual(detail.periods)
  })

  it('người nghỉ không có thời khóa biểu thì có một tiết đại diện cả ca', async () => {
    await loginAs('bgh@demo.vn')
    const created = await api.createCase({ leave_type: 'annual', date_from: '2026-11-23', date_to: '2026-11-24', reason: 'x' })
    await api.submitCase(created.id, 1)
    await loginAs('principal@demo.vn')
    await api.decide(created.id, { action: 'approve', version: 2 })
    const [only] = (await api.getCase(created.id)).periods
    expect([only.slot_id, only.period, only.class_id, only.date, only.status]).toEqual([null, null, null, '2026-11-23', 'open'])
  })

  it('bố trí một phần giữ awaiting_substitute; trộn bố trí và dạy bù; đủ thì substitute_assigned', async () => {
    const detail = await approvedCase()
    const [a, b, c, d] = detail.periods.map((p) => p.id)
    await loginAs('dept_head@demo.vn')
    const part = await api.assign(detail.id, { assignments: [put(a, 'u-dept-head-van'), { period_id: c, makeup_date: '2026-12-02' }], version: 3 })
    expect(part).toMatchObject({ state: 'awaiting_substitute', version: 4 })
    expect(part.periods.map((p) => p.status)).toEqual(['assigned', 'open', 'makeup', 'open'])
    expect(part.periods[2].makeup_date).toBe('2026-12-02')
    const full = await api.assign(detail.id, { assignments: [put(b, 'u-dept-head-van'), put(d, 'u-dept-head-van')], version: 4 })
    expect(full).toMatchObject({ state: 'substitute_assigned', version: 5 })
  })

  it('trùng lịch 400 (tiết dạy của chính người thay); một tiết sai thì cả yêu cầu thất bại', async () => {
    const detail = await approvedCase()
    const [a, b] = detail.periods.map((p) => p.id)
    await loginAs('dept_head@demo.vn')
    // u-teacher2 đang dạy T2 tiết 1 = tiết a
    await expect(api.assign(detail.id, { assignments: [put(b, 'u-dept-head-van'), put(a, 'u-teacher2')], version: 3 })).rejects.toMatchObject({
      status: 400,
      fields: ['assignments'],
    })
    expect((await api.getCase(detail.id)).periods.every((p) => p.status === 'open')).toBe(true)
    await expect(api.assign(detail.id, { assignments: [put('khong-co', 'u-dept-head-van')], version: 3 })).rejects.toMatchObject({ status: 400, fields: ['assignments'] })
    await expect(api.assign(detail.id, { version: 3 })).rejects.toMatchObject({ status: 400, fields: ['teacher_id'] })
  })

  it('xin miễn một tiết chỉ đổi tiết đó; resolve từng tiết; báo xong từng phần', async () => {
    const detail = await approvedCase()
    const [a, b, c, d] = detail.periods.map((p) => p.id)
    await loginAs('dept_head@demo.vn')
    await api.assign(detail.id, { teacher_id: 'u-dept-head-van', version: 3 })
    await loginAs('dept_head_van@demo.vn')
    const asked = await api.requestExemption(detail.id, { reason: 'Họp phụ huynh', period_ids: [b], version: 4 })
    expect(asked.periods.map((p) => p.status)).toEqual(['assigned', 'exemption_requested', 'assigned', 'assigned'])
    expect(asked.state).toBe('exemption_requested')
    expect(asked.periods[1].exemption_reason).toBe('Họp phụ huynh')

    await loginAs('dept_head@demo.vn')
    const replaced = await api.resolveExemption(detail.id, { option: 'replace', teacher_id: 'u-dept-head', period_ids: [b], version: 5 })
    expect(replaced.periods[1]).toMatchObject({ status: 'assigned', teacher_id: 'u-dept-head' })

    await loginAs('dept_head_van@demo.vn')
    await expect(api.reportDone(detail.id, { period_ids: [b], version: 6 })).rejects.toMatchObject({ status: 403 }) // tiết b của u-dept-head
    const part = await api.reportDone(detail.id, { period_ids: [a], version: 6 })
    expect(part.periods.map((p) => p.status)).toEqual(['done', 'assigned', 'assigned', 'assigned'])
    const rest = await api.reportDone(detail.id, { version: 7 }) // bỏ trống: mọi tiết hợp lệ còn lại của van (c và d)
    expect(rest.periods.map((p) => p.status)).toEqual(['done', 'assigned', 'done', 'done'])
    await loginAs('dept_head@demo.vn')
    expect(await api.reportDone(detail.id, { version: 8 })).toMatchObject({ state: 'completed' })
    expect(c).toBeTruthy()
    expect(d).toBeTruthy()
  })

  it('/makeup chuyển các tiết còn open sang dạy bù; chỉ người điều phối xác nhận đã dạy bù', async () => {
    const detail = await approvedCase()
    const [a] = detail.periods.map((p) => p.id)
    await loginAs('dept_head@demo.vn')
    await api.assign(detail.id, { assignments: [put(a, 'u-dept-head-van')], version: 3 })
    const made = await api.scheduleMakeup(detail.id, { makeup_date: '2026-12-03', version: 4 })
    expect(made.periods.map((p) => p.status)).toEqual(['assigned', 'makeup', 'makeup', 'makeup'])
    expect(made.state).toBe('substitute_assigned')
    await loginAs('dept_head_van@demo.vn')
    await api.reportDone(detail.id, { version: 5 })
    await expect(api.reportDone(detail.id, { version: 6 })).rejects.toMatchObject({ status: 403 }) // người thay không xác nhận dạy bù
    await loginAs('dept_head@demo.vn')
    expect(await api.reportDone(detail.id, { version: 6 })).toMatchObject({ state: 'completed' })
  })

  it('GET /periods: ai xem được ca thì xem được; người lạ 404', async () => {
    const detail = await approvedCase()
    await loginAs('dept_head@demo.vn')
    expect(await api.periods(detail.id)).toHaveLength(4)
    await loginAs('teacher2@demo.vn')
    await expect(api.periods(detail.id)).rejects.toMatchObject({ status: 404 })
  })
})

describe('mock backend: quy tắc bổ sung của bố trí theo tiết', () => {
  const put = (period_id: string, teacher_id: string) => ({ period_id, teacher_id })

  beforeEach(() => {
    resetMock()
    setMockToday('2026-12-31')
    token = null
  })

  async function approvedCase(from = '2026-11-23', to = '2026-11-27') {
    await loginAs('teacher@demo.vn')
    const created = await api.createCase({ leave_type: 'annual', date_from: from, date_to: to, reason: 'Việc nhà' })
    await api.submitCase(created.id, 1)
    await loginAs('principal@demo.vn')
    await api.decide(created.id, { action: 'approve', version: 2 })
    return api.getCase(created.id)
  }

  /** Giao cả 4 tiết cho tổ trưởng Văn (rảnh, không có ca nghỉ). */
  async function assignedToHeadVan() {
    const detail = await approvedCase()
    await loginAs('dept_head@demo.vn')
    const assigned = await api.assign(detail.id, { teacher_id: 'u-dept-head-van', version: 3 })
    return { detail, assigned, ids: detail.periods.map((p) => p.id) }
  }

  it('giới hạn xin miễn: một lần mỗi (ca, người thay); keep không hoàn lại lượt; exemptions_left cho người thay', async () => {
    const { detail, assigned, ids } = await assignedToHeadVan()
    await loginAs('dept_head_van@demo.vn')
    expect((await api.periods(detail.id)).map((p) => p.exemptions_left)).toEqual([1, 1, 1, 1])
    const asked = await api.requestExemption(detail.id, { reason: 'Họp', period_ids: [ids[0], ids[1]], version: assigned.version })
    expect(asked.periods.map((p) => p.exemptions_left)).toEqual([0, 0, 0, 0]) // một yêu cầu hai tiết = một lượt
    await loginAs('dept_head@demo.vn')
    const kept = await api.resolveExemption(detail.id, { option: 'keep', version: asked.version })
    await loginAs('dept_head_van@demo.vn')
    await expect(api.requestExemption(detail.id, { reason: 'Lại', period_ids: [ids[2]], version: kept.version })).rejects.toMatchObject({
      status: 409,
      code: 'invalid_transition',
    })
    await loginAs('dept_head@demo.vn')
    expect((await api.periods(detail.id)).every((p) => p.exemptions_left === null)).toBe(true) // người khác không thấy số lượt
  })

  it('người xin nghỉ không thấy lý do xin miễn; người điều phối thấy', async () => {
    const { detail, assigned, ids } = await assignedToHeadVan()
    await loginAs('dept_head_van@demo.vn')
    await api.requestExemption(detail.id, { reason: 'Việc riêng kín', period_ids: [ids[0]], version: assigned.version })
    await loginAs('teacher@demo.vn')
    const mine = await api.getCase(detail.id)
    expect(JSON.stringify(mine)).not.toContain('Việc riêng kín')
    expect((await api.periods(detail.id)).map((p) => p.exemption_reason)).toEqual([null, null, null, null])
    await loginAs('dept_head@demo.vn')
    expect(JSON.stringify(await api.periods(detail.id))).toContain('Việc riêng kín')
    expect(JSON.stringify(await api.substitutes(detail.id))).toContain('Việc riêng kín')
  })

  it('người thay bị đổi (released) không còn thấy ca', async () => {
    const { detail, assigned } = await assignedToHeadVan()
    await loginAs('dept_head_van@demo.vn')
    const asked = await api.requestExemption(detail.id, { reason: 'Họp', version: assigned.version })
    await loginAs('dept_head@demo.vn')
    await api.resolveExemption(detail.id, { option: 'makeup', makeup_date: '2026-12-02', version: asked.version })
    await loginAs('dept_head_van@demo.vn')
    await expect(api.getCase(detail.id)).rejects.toMatchObject({ status: 404 })
  })

  it('người thay đang nghỉ (ca khác còn sống) bị từ chối 400; ca nháp thì không chặn', async () => {
    const detail = await approvedCase()
    await loginAs('dept_head@demo.vn')
    const [a] = detail.periods.map((p) => p.id)
    // u-teacher-van có ca c-wait-van (chờ duyệt, 23 đến 24/11); u-teacher có c-draft nhưng đó là người xin nghỉ
    await expect(api.assign(detail.id, { assignments: [put(a, 'u-teacher-van')], version: 3 })).rejects.toMatchObject({
      status: 400,
      fields: ['assignments'],
    })
  })

  it('báo hoàn thành sớm hơn ngày dạy: 409; đúng ngày thì được', async () => {
    const { detail, assigned } = await assignedToHeadVan() // tiết 23/11, 23/11, 25/11, 27/11
    await loginAs('dept_head_van@demo.vn')
    setMockToday('2026-11-22')
    await expect(api.reportDone(detail.id, { version: assigned.version })).rejects.toMatchObject({ status: 409, code: 'invalid_transition' })
    setMockToday('2026-11-23')
    const part = await api.reportDone(detail.id, { version: assigned.version })
    expect(part.periods.map((p) => p.status)).toEqual(['done', 'done', 'assigned', 'assigned'])
  })

  it('xác nhận dạy bù cần makeup_date không sớm hơn ngày tiết gốc', async () => {
    const detail = await approvedCase('2026-11-23', '2026-11-23')
    await loginAs('dept_head@demo.vn')
    const made = await api.scheduleMakeup(detail.id, { version: 3 }) // chưa chọn ngày dạy bù
    await expect(api.reportDone(detail.id, { version: made.version })).rejects.toMatchObject({ status: 400, fields: ['makeup_date'] })
    await expect(api.reportDone(detail.id, { makeup_date: '2026-11-20', version: made.version })).rejects.toMatchObject({
      status: 400,
      fields: ['makeup_date'],
    })
    const done = await api.reportDone(detail.id, { makeup_date: '2026-11-24', version: made.version })
    expect(done).toMatchObject({ state: 'completed' })
    expect(done.periods.map((p) => p.makeup_date)).toEqual(['2026-11-24', '2026-11-24'])
  })
})
