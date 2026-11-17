import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { clearSession, getToken } from '../lib/session.ts'
import { DEPT_HEAD, PRINCIPAL, TEACHER, errRes, jsonRes, loginRoutes, renderApp, stubBackend } from '../test/helpers.tsx'

async function fillAndSubmit(email: string, password: string) {
  const user = userEvent.setup()
  if (email) await user.type(screen.getByLabelText('Email'), email)
  if (password) await user.type(screen.getByLabelText('Mật khẩu'), password)
  await user.click(screen.getByRole('button', { name: 'Đăng nhập' }))
  return user
}

describe('Màn Đăng nhập (S0)', () => {
  beforeEach(() => clearSession())
  afterEach(() => vi.unstubAllGlobals())

  it('bỏ trống thì báo lỗi và không gọi API', async () => {
    const fetchMock = stubBackend(loginRoutes(TEACHER))
    renderApp('/login')
    await fillAndSubmit('', '')
    expect(await screen.findByRole('alert')).toHaveTextContent('Nhập email và mật khẩu')
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('đăng nhập đúng: gọi /auth/login rồi /me, vào trang chủ với tên người dùng từ /me', async () => {
    const fetchMock = stubBackend(loginRoutes(TEACHER))
    renderApp('/login')
    await fillAndSubmit('teacher@demo.vn', 'mat-khau')

    expect(await screen.findByTestId('current-user')).toHaveTextContent('Giáo viên Mẫu (teacher · tổ Toán)')
    expect(screen.getByRole('heading', { level: 1, name: 'P-069 Absence Agent' })).toBeInTheDocument()

    const [loginCall, meCall] = fetchMock.mock.calls
    expect(JSON.parse(String(loginCall[1]?.body))).toEqual({ email: 'teacher@demo.vn', password: 'mat-khau' })
    expect((meCall[1]?.headers as Record<string, string>).Authorization).toBe('Bearer tok-u-teacher')
    expect(getToken()).toBe('tok-u-teacher')
    // token chỉ ở bộ nhớ, không rò vào storage (rủi ro XSS)
    expect(JSON.stringify({ ...localStorage, ...sessionStorage })).not.toContain('tok-u-teacher')
  })

  it('sai mật khẩu: hiện thông báo của server, ở lại màn đăng nhập, không có phiên', async () => {
    stubBackend({
      ...loginRoutes(TEACHER),
      'POST /auth/login': () => errRes(401, 'unauthenticated', 'Email hoặc mật khẩu không đúng'),
    })
    renderApp('/login')
    await fillAndSubmit('teacher@demo.vn', 'sai')
    expect(await screen.findByRole('alert')).toHaveTextContent('Email hoặc mật khẩu không đúng')
    expect(screen.getByRole('heading', { name: 'Đăng nhập' })).toBeInTheDocument()
    expect(getToken()).toBeNull()
  })

  it('lỗi mạng: hiện thông báo không kết nối được', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    renderApp('/login')
    await fillAndSubmit('a@x.vn', 'pw')
    expect(await screen.findByRole('alert')).toHaveTextContent('Không kết nối được máy chủ')
  })

  it('/me lỗi sau khi đăng nhập thì xóa phiên và báo lỗi', async () => {
    stubBackend({ ...loginRoutes(TEACHER), 'GET /me': () => errRes(403, 'forbidden', 'Sai tenant') })
    renderApp('/login')
    await fillAndSubmit('a@x.vn', 'pw')
    expect(await screen.findByRole('alert')).toHaveTextContent('Sai tenant')
    expect(getToken()).toBeNull()
  })

  it('đang vào trang bị chặn thì sau khi đăng nhập quay lại đúng trang đó', async () => {
    stubBackend(loginRoutes(PRINCIPAL))
    renderApp('/approvals')
    expect(await screen.findByRole('heading', { name: 'Đăng nhập' })).toBeInTheDocument()
    await fillAndSubmit('principal@demo.vn', 'pw')
    expect(await screen.findByRole('heading', { name: 'Duyệt đơn' })).toBeInTheDocument()
  })

  it('tổ trưởng đăng nhập vào trang duyệt thì bị 403 (tổ trưởng không duyệt), còn trang điều phối thì vào được', async () => {
    stubBackend(loginRoutes(DEPT_HEAD))
    renderApp('/approvals')
    await fillAndSubmit('dept_head@demo.vn', 'pw')
    expect(await screen.findByRole('alert')).toHaveTextContent('403')
    const nav = within(screen.getByRole('navigation'))
    expect(nav.queryByRole('link', { name: 'Duyệt đơn' })).not.toBeInTheDocument()
    await userEvent.setup().click(nav.getByRole('link', { name: 'Điều phối dạy thay' }))
    expect(await screen.findByRole('heading', { name: 'Điều phối dạy thay' })).toBeInTheDocument()
  })

  it('hiệu trưởng không có trang tạo đơn (xin nghỉ ngoài hệ thống)', async () => {
    stubBackend(loginRoutes(PRINCIPAL))
    renderApp('/login')
    await fillAndSubmit('principal@demo.vn', 'pw')
    await screen.findByTestId('current-user')
    expect(within(screen.getByRole('navigation')).queryByRole('link', { name: 'Đơn của tôi' })).not.toBeInTheDocument()
  })

  it('đăng xuất xóa phiên và về màn Đăng nhập', async () => {
    stubBackend(loginRoutes(TEACHER))
    renderApp('/login')
    const user = await fillAndSubmit('teacher@demo.vn', 'pw')
    await screen.findByTestId('current-user')
    await user.click(screen.getByRole('button', { name: 'Đăng xuất' }))
    expect(await screen.findByRole('heading', { name: 'Đăng nhập' })).toBeInTheDocument()
    expect(getToken()).toBeNull()
    expect(screen.queryByTestId('current-user')).not.toBeInTheDocument()
  })

  it('server trả 401 khi đang dùng (token hết hạn): xóa phiên, về /login kèm thông báo hết hạn', async () => {
    stubBackend(
      loginRoutes(TEACHER, {
        'GET /cases': () => errRes(401, 'unauthenticated', 'Token đã hết hạn'),
      }),
    )
    renderApp('/login')
    const user = await fillAndSubmit('teacher@demo.vn', 'pw')
    await screen.findByTestId('current-user')
    await user.click(within(screen.getByRole('navigation')).getByRole('link', { name: 'Đơn của tôi' }))
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Đăng nhập' })).toBeInTheDocument())
    expect(screen.getByRole('status')).toHaveTextContent('hết hạn')
    expect(getToken()).toBeNull()
  })

  it('danh sách ca lấy từ GET /cases hiện ở trang theo vai trò', async () => {
    stubBackend(
      loginRoutes(TEACHER, {
        'GET /cases': () =>
          jsonRes([
            {
              id: 'abcdef1234567890',
              tenant_id: 'demo-school',
              requester_id: 'u-teacher',
              leave_type: 'annual',
              date_from: '2026-11-23',
              date_to: '2026-11-27',
              working_days: 5,
              reason: 'x',
              urgent: false,
              state: 'L1_review',
              version: 2,
              created_at: '2026-11-17T09:29:37Z',
            },
          ]),
      }),
    )
    renderApp('/login')
    const user = await fillAndSubmit('teacher@demo.vn', 'pw')
    await screen.findByTestId('current-user')
    await user.click(within(screen.getByRole('navigation')).getByRole('link', { name: 'Đơn của tôi' }))
    expect(await screen.findByText('L1_review')).toBeInTheDocument()
    expect(screen.getByText('v2')).toBeInTheDocument()
  })
})
