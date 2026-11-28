import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { clearSession, getToken } from '../lib/session.ts'
import { BGH, PRINCIPAL, TEACHER, errRes, jsonRes, loginRoutes, renderApp, stubBackend } from '../test/helpers.tsx'

/** "METHOD /đường-dẫn" của từng lời gọi, theo thứ tự. */
function paths(fetchMock: ReturnType<typeof stubBackend>): string[] {
  return fetchMock.mock.calls.map((c) => `${c[1]?.method ?? 'GET'} ${new URL(String(c[0])).pathname.replace('/api/v1', '')}`)
}

async function fillAndSubmit(email: string, password: string) {
  const user = userEvent.setup()
  // Trang vừa mở hỏi server còn phiên không (POST /auth/refresh) rồi mới hiện biểu mẫu
  await screen.findByRole('button', { name: 'Đăng nhập' })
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
    expect(paths(fetchMock)).toEqual(['POST /auth/refresh']) // chỉ có lần hỏi phiên lúc mở trang, không gọi đăng nhập
  })

  it('đăng nhập đúng: gọi /auth/login rồi /me, vào trang chủ với tên người dùng từ /me', async () => {
    const fetchMock = stubBackend(loginRoutes(TEACHER))
    renderApp('/login')
    await fillAndSubmit('teacher@demo.vn', 'mat-khau')

    expect(await screen.findByTestId('current-user')).toHaveTextContent('Giáo viên MẫuGiáo viên · Tổ Toán')
    expect(await screen.findByRole('heading', { level: 1, name: 'Trợ lý' })).toBeInTheDocument()

    expect(paths(fetchMock).slice(0, 3)).toEqual(['POST /auth/refresh', 'POST /auth/login', 'GET /me'])
    const [, loginCall, meCall] = fetchMock.mock.calls
    expect(loginCall[1]?.credentials).toBe('include') // để nhận cookie làm mới (httpOnly) server đặt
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
    stubBackend(loginRoutes(PRINCIPAL, { 'GET /audit': () => jsonRes({ items: [], next_before_id: null }) }))
    renderApp('/audit')
    expect(await screen.findByRole('heading', { name: 'Đăng nhập' })).toBeInTheDocument()
    await fillAndSubmit('principal@demo.vn', 'pw')
    expect(await screen.findByRole('heading', { level: 1, name: 'Nhật ký thay đổi' })).toBeInTheDocument()
  })

  it('giáo viên mở trang nhật ký thì bị 403 nói rõ vai trò và trang; menu không có nhật ký', async () => {
    stubBackend(loginRoutes(TEACHER))
    renderApp('/audit')
    await fillAndSubmit('teacher@demo.vn', 'pw')
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Không có quyền truy cập')
    expect(alert).toHaveTextContent('Vai trò teacher không mở được trang Nhật ký thay đổi')
    expect(screen.queryByRole('navigation', { name: 'Trang theo vai trò' })).not.toBeInTheDocument()
  })

  it('người có hai vai trò: đăng nhập xong chọn vai trò, đổi vai trò gọi /auth/switch-role', async () => {
    const both = { ...BGH, roles: [{ role: 'bgh', label: 'Ban Giám hiệu' }, { role: 'teacher', label: 'Giáo viên' }] }
    const asTeacher = { ...both, role: 'teacher' }
    let me = both
    const fetchMock = stubBackend(
      loginRoutes(both, {
        'GET /me': () => jsonRes(me),
        'POST /auth/switch-role': () => {
          me = asTeacher
          return jsonRes({ access_token: 'tok-teacher-role', user: asTeacher })
        },
      }),
    )
    renderApp('/login')
    const user = await fillAndSubmit('bgh@demo.vn', 'pw')
    expect(await screen.findByRole('heading', { name: `Chào ${BGH.name}` })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Giáo viên/ }))
    expect(await screen.findByTestId('current-user')).toHaveTextContent('Giáo viên')
    const call = fetchMock.mock.calls.find((c) => String(c[0]).endsWith('/auth/switch-role'))
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({ role: 'teacher' })
    expect(getToken()).toBe('tok-teacher-role')
  })

  it('hiệu trưởng thấy menu Nhật ký và Ủy quyền', async () => {
    stubBackend(loginRoutes(PRINCIPAL))
    renderApp('/login')
    await fillAndSubmit('principal@demo.vn', 'pw')
    await screen.findByTestId('current-user')
    const nav = within(screen.getByRole('navigation', { name: 'Trang theo vai trò' }))
    expect(nav.getByRole('link', { name: 'Nhật ký thay đổi' })).toBeInTheDocument()
    expect(nav.getByRole('link', { name: 'Ủy quyền duyệt' })).toBeInTheDocument()
  })

  it('đăng xuất xóa phiên và về màn Đăng nhập', async () => {
    const fetchMock = stubBackend(loginRoutes(TEACHER, { 'POST /auth/logout': () => new Response(null, { status: 204 }) }))
    renderApp('/login')
    const user = await fillAndSubmit('teacher@demo.vn', 'pw')
    await screen.findByTestId('current-user')
    await user.click(screen.getByRole('button', { name: 'Đăng xuất' }))
    expect(await screen.findByRole('heading', { name: 'Đăng nhập' })).toBeInTheDocument()
    expect(getToken()).toBeNull()
    expect(screen.queryByTestId('current-user')).not.toBeInTheDocument()
    // server được báo để xóa cookie làm mới: tải lại trang không vào lại được
    const out = fetchMock.mock.calls.find((c) => String(c[0]).endsWith('/auth/logout'))
    expect(out?.[1]?.credentials).toBe('include')
    expect((out?.[1]?.headers as Record<string, string>)['X-Requested-With']).toBeTruthy()
  })

  it('tải lại trang khi cookie làm mới còn hạn: vào thẳng, không hiện màn đăng nhập', async () => {
    const fetchMock = stubBackend(
      loginRoutes(TEACHER, { 'POST /auth/refresh': () => jsonRes({ access_token: 'tok-moi', user: TEACHER }) }),
    )
    renderApp('/')
    expect(screen.getByRole('status')).toHaveTextContent('Đang khôi phục phiên đăng nhập')
    expect(await screen.findByTestId('current-user')).toHaveTextContent('Giáo viên Mẫu')
    expect(screen.queryByRole('heading', { name: 'Đăng nhập' })).not.toBeInTheDocument()
    expect(getToken()).toBe('tok-moi')
    const refresh = fetchMock.mock.calls[0]
    expect(String(refresh[0])).toMatch(/\/auth\/refresh$/)
    expect(refresh[1]?.credentials).toBe('include')
    expect((refresh[1]?.headers as Record<string, string>).Authorization).toBeUndefined()
    expect(JSON.stringify({ ...localStorage, ...sessionStorage })).not.toContain('tok-moi')
  })

  it('access token hết hạn giữa chừng nhưng cookie còn hạn: tự làm mới và gọi lại, không bị đẩy về đăng nhập', async () => {
    let chatCalls = 0
    const fetchMock = stubBackend(
      loginRoutes(TEACHER, {
        'POST /auth/refresh': () =>
          // lần đầu (mở trang) chưa có phiên; lần sau là làm mới khi token cũ bị từ chối
          getToken() === null ? errRes(401, 'unauthenticated', 'Chưa đăng nhập') : jsonRes({ access_token: 'tok-moi', user: TEACHER }),
        'POST /chat/stream': () => {
          chatCalls += 1
          if (chatCalls === 1) return errRes(401, 'unauthenticated', 'Token đã hết hạn')
          const text = `event: done
data: ${JSON.stringify({ session_id: 's1', response: 'Chào bạn', citations: [] })}

`
          return new Response(text, { status: 200, headers: { 'Content-Type': 'text/event-stream' } })
        },
      }),
    )
    renderApp('/login')
    const user = await fillAndSubmit('teacher@demo.vn', 'pw')
    await screen.findByTestId('current-user')
    await user.type(screen.getByLabelText('Nhắn trợ lý'), 'Xin chào{Enter}')
    expect(await screen.findByText('Chào bạn')).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Đăng nhập' })).not.toBeInTheDocument()
    expect(getToken()).toBe('tok-moi')
    const chats = fetchMock.mock.calls.filter((c) => String(c[0]).endsWith('/chat/stream'))
    expect(chats.map((c) => (c[1]?.headers as Record<string, string>).Authorization)).toEqual([
      'Bearer tok-u-teacher',
      'Bearer tok-moi',
    ])
  })

  it('server trả 401 khi đang dùng (token hết hạn): xóa phiên, về /login kèm thông báo hết hạn', async () => {
    let calls = 0
    stubBackend(
      loginRoutes(TEACHER, {
        'GET /threads': () => (++calls > 1 ? errRes(401, 'unauthenticated', 'Token đã hết hạn') : jsonRes([])),
        'POST /chat/stream': () => errRes(401, 'unauthenticated', 'Token đã hết hạn'),
      }),
    )
    renderApp('/login')
    const user = await fillAndSubmit('teacher@demo.vn', 'pw')
    await screen.findByTestId('current-user')
    await user.type(screen.getByLabelText('Nhắn trợ lý'), 'Xin chào{Enter}')
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Đăng nhập' })).toBeInTheDocument())
    expect(screen.getByRole('status')).toHaveTextContent('hết hạn')
    expect(getToken()).toBeNull()
  })
})
