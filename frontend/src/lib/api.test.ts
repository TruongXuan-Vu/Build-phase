import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, createApi } from './api.ts'
import { clearSession, getToken, handleUnauthorized, onUnauthorized, setToken } from './session.ts'

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

function setup(responder: () => Response | Promise<Response> = () => jsonResponse({ ok: true })) {
  const fetchMock = vi.fn<typeof fetch>(async () => responder())
  const onUnauthorizedMock = vi.fn()
  let token: string | null = null
  const api = createApi({
    fetch: fetchMock,
    getBaseUrl: () => 'http://api.test',
    getToken: () => token,
    onUnauthorized: onUnauthorizedMock,
  })
  return {
    api,
    fetchMock,
    onUnauthorizedMock,
    setToken: (t: string | null) => {
      token = t
    },
    call: () => {
      const [url, init] = fetchMock.mock.calls[0]
      const headers = (init?.headers ?? {}) as Record<string, string>
      return { url: String(url), method: init?.method, headers, body: init?.body ? JSON.parse(String(init.body)) : undefined }
    },
  }
}

describe('createApi: request', () => {
  it('ghép VITE_API_URL + /api/v1 và gắn Authorization Bearer khi có token', async () => {
    const t = setup()
    t.setToken('tok123')
    await t.api.me()
    const c = t.call()
    expect(c.url).toBe('http://api.test/api/v1/me')
    expect(c.method).toBe('GET')
    expect(c.headers.Authorization).toBe('Bearer tok123')
    expect(c.headers.Accept).toBe('application/json')
  })

  it('không gắn Authorization khi chưa có token', async () => {
    const t = setup()
    await t.api.me()
    expect(t.call().headers.Authorization).toBeUndefined()
  })

  it('login không gắn token dù đang có phiên cũ và gửi email, password trong body', async () => {
    const t = setup()
    t.setToken('old')
    await t.api.login('a@x.vn', 'pw')
    const c = t.call()
    expect(c.url).toBe('http://api.test/api/v1/auth/login')
    expect(c.method).toBe('POST')
    expect(c.headers.Authorization).toBeUndefined()
    expect(c.headers['Content-Type']).toBe('application/json')
    expect(c.body).toEqual({ email: 'a@x.vn', password: 'pw' })
  })

  it('listCases đưa state, from, to lên query và bỏ tham số rỗng', async () => {
    const t = setup(() => jsonResponse([]))
    await t.api.listCases({ state: 'L1_review', from: '2026-11-01', to: undefined })
    expect(t.call().url).toBe('http://api.test/api/v1/cases?state=L1_review&from=2026-11-01')
  })

  it('mã hóa id trong đường dẫn', async () => {
    const t = setup()
    await t.api.getCase('a/b c')
    expect(t.call().url).toBe('http://api.test/api/v1/cases/a%2Fb%20c')
  })
})

describe('createApi: version và If-Match', () => {
  it('submit, patch, decision, assignment, report-done, exemption, resolve, makeup gửi version trong body', async () => {
    const calls: Array<[() => Promise<unknown>, string, Record<string, unknown>]> = []
    const t = setup()
    calls.push([() => t.api.submitCase('c1', 3), '/cases/c1/submit', { version: 3 }])
    calls.push([() => t.api.patchCase('c1', 3, { reason: 'x' }), '/cases/c1', { reason: 'x', version: 3 }])
    calls.push([
      () => t.api.decide('c1', { action: 'approve', note: 'ok', version: 3 }),
      '/cases/c1/decision',
      { action: 'approve', note: 'ok', version: 3 },
    ])
    calls.push([
      () => t.api.assign('c1', { teacher_id: 'u2', version: 3 }),
      '/cases/c1/assignment',
      { teacher_id: 'u2', version: 3 },
    ])
    calls.push([() => t.api.reportDone('c1', { version: 4 }), '/cases/c1/report-done', { version: 4 }])
    calls.push([
      () => t.api.requestExemption('c1', { reason: 'Họp phụ huynh', version: 4 }),
      '/cases/c1/exemption',
      { reason: 'Họp phụ huynh', version: 4 },
    ])
    calls.push([
      () => t.api.resolveExemption('c1', { option: 'replace', teacher_id: 'u3', version: 5 }),
      '/cases/c1/exemption/resolve',
      { option: 'replace', teacher_id: 'u3', version: 5 },
    ])
    calls.push([
      () => t.api.scheduleMakeup('c1', { note: 'Dạy bù thứ Bảy', makeup_date: '2026-12-05', version: 3 }),
      '/cases/c1/makeup',
      { note: 'Dạy bù thứ Bảy', makeup_date: '2026-12-05', version: 3 },
    ])
    for (const [run, path, body] of calls) {
      t.fetchMock.mockClear()
      await run()
      const c = t.call()
      expect(c.url).toBe(`http://api.test/api/v1${path}`)
      expect(c.body).toEqual(body)
    }
  })

  it('không còn endpoint từ chối dạy thay (substitute-response)', () => {
    const t = setup()
    expect('substituteResponse' in t.api).toBe(false)
  })

  it('cancelCase gửi version qua header If-Match, không có body', async () => {
    const t = setup()
    await t.api.cancelCase('c1', 7)
    const c = t.call()
    expect(c.method).toBe('DELETE')
    expect(c.headers['If-Match']).toBe('7')
    expect(c.body).toBeUndefined()
    expect(c.headers['Content-Type']).toBeUndefined()
  })
})

describe('createApi: ủy quyền duyệt', () => {
  it('tạo, liệt kê (lọc active) và thu hồi ủy quyền', async () => {
    const t = setup(() => jsonResponse([]))
    await t.api.listDelegations()
    expect(t.call().url).toBe('http://api.test/api/v1/delegations')
    t.fetchMock.mockClear()
    await t.api.listDelegations({ active: true })
    expect(t.call().url).toBe('http://api.test/api/v1/delegations?active=true')
    t.fetchMock.mockClear()
    await t.api.createDelegation({ delegate_id: 'u-bgh', campus_id: 'campus-a', valid_from: '2026-11-17', valid_to: '2026-12-17' })
    expect(t.call()).toMatchObject({
      url: 'http://api.test/api/v1/delegations',
      method: 'POST',
      body: { delegate_id: 'u-bgh', campus_id: 'campus-a', valid_from: '2026-11-17', valid_to: '2026-12-17' },
    })
    t.fetchMock.mockClear()
    await t.api.revokeDelegation('d/1')
    expect(t.call()).toMatchObject({ url: 'http://api.test/api/v1/delegations/d%2F1', method: 'DELETE' })
  })
})

describe('createApi: lỗi chuẩn', () => {
  it('parse {"error": {code, message, fields}} thành ApiError', async () => {
    const t = setup(() =>
      jsonResponse({ error: { code: 'validation_failed', message: 'Thiếu trường', fields: ['password'] } }, 400),
    )
    const err = await t.api.login('a', '').catch((e: unknown) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect(err).toMatchObject({ status: 400, code: 'validation_failed', message: 'Thiếu trường', fields: ['password'] })
  })

  it('409 version_conflict có code riêng để giao diện xử lý', async () => {
    const t = setup(() => jsonResponse({ error: { code: 'version_conflict', message: 'Phiên bản đã đổi' } }, 409))
    const err = await t.api.submitCase('c1', 1).catch((e: unknown) => e)
    expect(err).toMatchObject({ status: 409, code: 'version_conflict', fields: [] })
  })

  it('phản hồi lỗi không đúng định dạng vẫn thành ApiError', async () => {
    const t = setup(() => new Response('<html>Bad gateway</html>', { status: 502 }))
    const err = await t.api.me().catch((e: unknown) => e)
    expect(err).toMatchObject({ status: 502, code: 'http_error' })
  })

  it('lỗi mạng thành ApiError status 0', async () => {
    const t = setup(() => {
      throw new TypeError('Failed to fetch')
    })
    const err = await t.api.me().catch((e: unknown) => e)
    expect(err).toMatchObject({ status: 0, code: 'network_error' })
  })

  it('phản hồi 200 không phải JSON là lỗi invalid_response', async () => {
    const t = setup(() => new Response('không phải json', { status: 200 }))
    await expect(t.api.me()).rejects.toMatchObject({ code: 'invalid_response' })
  })
})

describe('createApi: 401', () => {
  it('401 trên lời gọi có đăng nhập gọi onUnauthorized đúng một lần và vẫn ném ApiError', async () => {
    const t = setup(() => jsonResponse({ error: { code: 'unauthenticated', message: 'Token đã hết hạn' } }, 401))
    t.setToken('expired')
    await expect(t.api.listCases()).rejects.toMatchObject({ status: 401, code: 'unauthenticated' })
    expect(t.onUnauthorizedMock).toHaveBeenCalledTimes(1)
  })

  it('nhiều lời gọi song song cùng 401 chỉ gọi onUnauthorized một lần', async () => {
    const t = setup(() => jsonResponse({ error: { code: 'unauthenticated', message: 'Token đã hết hạn' } }, 401))
    t.setToken('expired')
    const results = await Promise.allSettled([t.api.listCases(), t.api.me(), t.api.getCase('c1')])
    expect(results.every((r) => r.status === 'rejected' && (r.reason as ApiError).status === 401)).toBe(true)
    expect(t.onUnauthorizedMock).toHaveBeenCalledTimes(1)
  })

  it('đăng nhập lại (token mới) thì 401 sau đó được báo lại', async () => {
    const t = setup(() => jsonResponse({ error: { code: 'unauthenticated', message: 'Token đã hết hạn' } }, 401))
    t.setToken('old')
    await expect(t.api.me()).rejects.toMatchObject({ status: 401 })
    t.setToken('new')
    await expect(t.api.me()).rejects.toMatchObject({ status: 401 })
    expect(t.onUnauthorizedMock).toHaveBeenCalledTimes(2)
  })

  it('401 muộn của lời gọi dùng token cũ không xóa phiên mới sau khi đã đăng nhập lại', async () => {
    let release: (r: Response) => void = () => {}
    const t = setup(() => new Promise<Response>((resolve) => (release = resolve)))
    t.setToken('old')
    const pending = t.api.me()
    t.setToken('new') // người dùng đăng nhập lại trong lúc lời gọi cũ còn treo
    release(jsonResponse({ error: { code: 'unauthenticated', message: 'Token cũ hết hạn' } }, 401))
    await expect(pending).rejects.toMatchObject({ status: 401 })
    expect(t.onUnauthorizedMock).not.toHaveBeenCalled()
  })

  it('đăng nhập sai (401 trên /auth/login) KHÔNG xóa phiên', async () => {
    const t = setup(() => jsonResponse({ error: { code: 'unauthenticated', message: 'Email hoặc mật khẩu không đúng' } }, 401))
    await expect(t.api.login('a@x.vn', 'sai')).rejects.toMatchObject({ code: 'unauthenticated' })
    expect(t.onUnauthorizedMock).not.toHaveBeenCalled()
  })

  it('403 không xóa phiên', async () => {
    const t = setup(() => jsonResponse({ error: { code: 'forbidden', message: 'Sai vai trò' } }, 403))
    t.setToken('ok')
    await expect(t.api.decide('c1', { action: 'approve', version: 1 })).rejects.toMatchObject({ status: 403 })
    expect(t.onUnauthorizedMock).not.toHaveBeenCalled()
  })
})

describe('createApi: tự làm mới access token bằng cookie (POST /auth/refresh)', () => {
  /** Server giả: token 'cu' bị từ chối 401, token 'moi' được nhận; /auth/refresh trả token mới hoặc 401. */
  function renewing(refreshOk: boolean) {
    let token: string | null = 'cu'
    const onUnauthorizedMock = vi.fn()
    const fetchMock = vi.fn<typeof fetch>(async (input, init) => {
      const path = new URL(String(input)).pathname
      const auth = (init?.headers as Record<string, string>).Authorization
      if (path.endsWith('/auth/refresh')) {
        return refreshOk ? jsonResponse({ access_token: 'moi', user: {} }) : jsonResponse({ error: { code: 'unauthenticated', message: 'x' } }, 401)
      }
      if (auth === 'Bearer moi') return jsonResponse({ id: 'u1' })
      return jsonResponse({ error: { code: 'unauthenticated', message: 'Token đã hết hạn' } }, 401)
    })
    const api = createApi({
      fetch: fetchMock,
      getBaseUrl: () => 'http://api.test',
      getToken: () => token,
      onUnauthorized: onUnauthorizedMock,
      setToken: (t) => {
        token = t
      },
    })
    const paths = () => fetchMock.mock.calls.map((c) => new URL(String(c[0])).pathname.replace('/api/v1', ''))
    return { api, fetchMock, onUnauthorizedMock, paths, token: () => token }
  }

  it('401 thì làm mới rồi gọi lại đúng một lần với token mới; không báo hết phiên', async () => {
    const t = renewing(true)
    await expect(t.api.me()).resolves.toEqual({ id: 'u1' })
    expect(t.paths()).toEqual(['/me', '/auth/refresh', '/me'])
    expect(t.token()).toBe('moi')
    expect(t.onUnauthorizedMock).not.toHaveBeenCalled()
    const refresh = t.fetchMock.mock.calls[1][1]
    expect(refresh?.credentials).toBe('include') // gửi cookie httpOnly
    expect((refresh?.headers as Record<string, string>)['X-Requested-With']).toBeTruthy() // server chống CSRF bằng header này
    expect((refresh?.headers as Record<string, string>).Authorization).toBeUndefined()
  })

  it('nhiều lời gọi cùng nhận 401 dùng chung MỘT lần làm mới', async () => {
    const t = renewing(true)
    await Promise.all([t.api.me(), t.api.threads(), t.api.campuses()])
    expect(t.paths().filter((p) => p === '/auth/refresh')).toHaveLength(1)
    expect(t.onUnauthorizedMock).not.toHaveBeenCalled()
  })

  it('cookie cũng hết hạn: không gọi lại, báo hết phiên một lần và ném lỗi 401 gốc', async () => {
    const t = renewing(false)
    await expect(t.api.me()).rejects.toMatchObject({ status: 401, message: 'Token đã hết hạn' })
    expect(t.paths()).toEqual(['/me', '/auth/refresh'])
    expect(t.onUnauthorizedMock).toHaveBeenCalledTimes(1)
  })

  it('lời gọi thường không mang cookie; chỉ các lời gọi /auth mới gửi credentials', async () => {
    const t = renewing(true)
    await t.api.me()
    expect(t.fetchMock.mock.calls[0][1]?.credentials).toBeUndefined()
    await t.api.login('a@x.vn', 'pw').catch(() => {})
    expect(t.fetchMock.mock.calls.at(-1)?.[1]?.credentials).toBe('include')
  })
})

describe('session', () => {
  beforeEach(() => clearSession())

  it('token chỉ nằm trong bộ nhớ, không ghi vào localStorage hay sessionStorage', () => {
    setToken('secret-token')
    expect(getToken()).toBe('secret-token')
    expect(JSON.stringify({ ...localStorage })).not.toContain('secret-token')
    expect(JSON.stringify({ ...sessionStorage })).not.toContain('secret-token')
    expect(document.cookie).not.toContain('secret-token')
  })

  it('handleUnauthorized xóa token và báo cho giao diện khi đang có phiên', () => {
    const handler = vi.fn()
    const off = onUnauthorized(handler)
    setToken('t')
    handleUnauthorized()
    expect(getToken()).toBeNull()
    expect(handler).toHaveBeenCalledTimes(1)
    handleUnauthorized() // không còn phiên: không báo lại
    expect(handler).toHaveBeenCalledTimes(1)
    off()
  })
})
