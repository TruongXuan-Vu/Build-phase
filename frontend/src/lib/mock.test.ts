import { beforeEach, describe, expect, it } from 'vitest'
import { createApi, ApiError } from './api.ts'
import { MOCK_PASSWORD, mockFetch, resetMock } from './mock.ts'

// Dùng đúng lớp API thật, chỉ thay fetch bằng mockFetch: kiểm tra hình dạng response và lỗi chuẩn.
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

describe('mock backend', () => {
  beforeEach(() => {
    resetMock()
    token = null
  })

  it('/auth/login trả {access_token, user} có department; sai mật khẩu 401 cùng thông điệp với email lạ', async () => {
    const res = await loginAs('dept_head@demo.vn')
    expect(res.access_token).toMatch(/^mock\./)
    expect(res.user).toMatchObject({ role: 'dept_head', department: 'Toán', tenant_id: 'demo-school', teacher_id: null })
    const bad = await api.login('dept_head@demo.vn', 'sai').catch((e: unknown) => e)
    const unknown = await api.login('khong-co@demo.vn', MOCK_PASSWORD).catch((e: unknown) => e)
    expect(bad).toMatchObject({ status: 401, code: 'unauthenticated' })
    expect((unknown as ApiError).message).toBe((bad as ApiError).message)
    await expect(api.login('a@x.vn', '')).rejects.toMatchObject({ status: 400, code: 'validation_failed', fields: ['password'] })
  })

  it('/me cần token: không token 401, có token trả người dùng', async () => {
    await expect(api.me()).rejects.toMatchObject({ status: 401 })
    await loginAs('teacher@demo.vn')
    expect(await api.me()).toMatchObject({ id: 'u-teacher', role: 'teacher', department: 'Toán' })
  })

  it('/cases lọc theo vai trò: giáo viên đơn của mình, tổ trưởng cùng tổ, hiệu trưởng và giáo vụ cả trường', async () => {
    const ids = async (email: string, params = {}) => {
      await loginAs(email)
      return (await api.listCases(params)).map((c) => c.id).sort()
    }
    expect(await ids('teacher@demo.vn')).toEqual(['c-await', 'c-draft', 'c-l1'])
    expect(await ids('dept_head@demo.vn')).toEqual(['c-await', 'c-draft', 'c-l1', 'c-l2'])
    expect(await ids('dept_head_van@demo.vn')).toEqual(['c-van'])
    expect(await ids('principal@demo.vn')).toHaveLength(5)
    expect(await ids('registrar@demo.vn', { state: 'L1_review' })).toEqual(['c-l1', 'c-van'])
  })

  it('/cases/{id}: chi tiết có approval_steps, substitutes, impact null, citations rỗng; ca ngoài phạm vi 404', async () => {
    await loginAs('dept_head@demo.vn')
    const d = await api.getCase('c-l2')
    expect(d).toMatchObject({ state: 'L2_review', version: 3, working_days: 5, impact: null, citations: [], substitutes: [] })
    expect(d.approval_steps).toHaveLength(1)
    await expect(api.getCase('c-van')).rejects.toMatchObject({ status: 404, code: 'not_found' })
  })

  it('/decision: duyệt cấp 1 đơn 5 ngày sang cấp 2; cấp 2 duyệt xong sang awaiting_substitute; version tăng', async () => {
    await loginAs('dept_head_van@demo.vn')
    const afterL1 = await api.decide('c-van', { action: 'approve', note: 'OK', version: 2 })
    expect(afterL1).toMatchObject({ state: 'awaiting_substitute', version: 3 }) // đơn 2 ngày: chỉ cấp 1

    await loginAs('principal@demo.vn')
    const l2 = await api.decide('c-l2', { action: 'approve', version: 3 })
    expect(l2).toMatchObject({ state: 'awaiting_substitute', version: 4 })
    expect((await api.getCase('c-l2')).approval_steps.map((s) => s.level)).toEqual([1, 2])
  })

  it('/decision: lỗi chuẩn 409 version, 403 sai cấp/vai trò, 404 khác tổ, 400 thiếu note', async () => {
    await loginAs('dept_head@demo.vn')
    await expect(api.decide('c-l1', { action: 'approve', version: 1 })).rejects.toMatchObject({ status: 409, code: 'version_conflict' })
    await expect(api.decide('c-l2', { action: 'approve', version: 3 })).rejects.toMatchObject({ status: 403, code: 'forbidden' })
    await expect(api.decide('c-van', { action: 'approve', version: 2 })).rejects.toMatchObject({ status: 404 })
    await expect(api.decide('c-l1', { action: 'request_changes', version: 2 })).rejects.toMatchObject({
      status: 400,
      fields: ['note'],
    })
    await expect(api.decide('c-draft', { action: 'approve', version: 1 })).rejects.toMatchObject({ status: 409, code: 'invalid_transition' })
    await loginAs('teacher@demo.vn')
    await expect(api.decide('c-l1', { action: 'approve', version: 2 })).rejects.toMatchObject({ status: 403 })
  })

  it('/assignment: giáo vụ chốt người thay, ca vẫn awaiting_substitute, version tăng, có đề nghị proposed', async () => {
    await loginAs('registrar@demo.vn')
    const res = await api.assign('c-await', { teacher_id: 'u-teacher2', version: 3 })
    expect(res).toMatchObject({ state: 'awaiting_substitute', version: 4 })
    expect(res.substitutes).toMatchObject([{ teacher_id: 'u-teacher2', rank: 1, status: 'proposed', violations: [] }])
    const again = await api.assign('c-await', { teacher_id: 'u-teacher-van', version: 4 })
    expect(again.substitutes.map((p) => p.status)).toEqual(['expired', 'proposed'])
  })

  it('/assignment: lỗi 403, 409, 400', async () => {
    await loginAs('teacher@demo.vn')
    await expect(api.assign('c-await', { teacher_id: 'u-teacher2', version: 3 })).rejects.toMatchObject({ status: 403 })
    await loginAs('registrar@demo.vn')
    await expect(api.assign('c-await', { teacher_id: 'u-teacher2', version: 1 })).rejects.toMatchObject({ status: 409, code: 'version_conflict' })
    await expect(api.assign('c-l1', { teacher_id: 'u-teacher2', version: 2 })).rejects.toMatchObject({ status: 409, code: 'invalid_transition' })
    await expect(api.assign('c-await', { teacher_id: 'u-teacher', version: 3 })).rejects.toMatchObject({ status: 400, fields: ['teacher_id'] })
    await expect(api.assign('c-await', { teacher_id: 'u-dept-head', version: 3 })).rejects.toMatchObject({ status: 400 })
  })

  it('route chưa hỗ trợ trả 404 chuẩn thay vì treo', async () => {
    await loginAs('teacher@demo.vn')
    await expect(api.submitCase('c-draft', 1)).rejects.toMatchObject({ status: 404, code: 'not_found' })
  })
})
