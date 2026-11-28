import type { CardAction, ThreadDetail, ThreadGroup, ThreadSummary } from '../cards/types.ts'
import type {
  ApiErrorBody,
  AuditFeedPage,
  AuditFeedQuery,
  Campus,
  DirectoryQuery,
  DirectoryUser,
  AssignmentRequest,
  AuditEntry,
  Case,
  CaseCreate,
  CaseDetail,
  CaseListParams,
  CasePatch,
  DecisionRequest,
  Delegation,
  DelegationCreate,
  ExemptionRequest,
  LoginResponse,
  CasePeriod,
  MakeupRequest,
  ReportDoneRequest,
  ResolveExemptionRequest,
  SubstituteProposal,
  User,
} from '../types/api.ts'
import { getApiUrl } from './config.ts'
import { getToken, handleUnauthorized, setToken } from './session.ts'
import { readSse, type SseEvent } from './sse.ts'

/** Lỗi chuẩn của backend ({"error": {"code", "message", "fields?"}}) hoặc lỗi mạng (status 0). */
export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly fields: string[]

  constructor(status: number, code: string, message: string, fields: string[] = []) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.fields = fields
  }
}

export interface ApiDeps {
  fetch: typeof fetch
  getBaseUrl: () => string
  getToken: () => string | null
  /** Gọi khi một lời gọi có đăng nhập nhận 401 (token sai/hết hạn): xóa phiên và về trang đăng nhập. */
  onUnauthorized: () => void
  /**
   * Nhận access token mới khi lớp API tự làm mới bằng cookie (POST /auth/refresh). Có hàm này thì một lời gọi nhận 401
   * sẽ thử làm mới rồi gọi lại MỘT lần trước khi coi là hết phiên; không có thì 401 xử lý như trước.
   */
  setToken?: (token: string) => void
}

interface RequestOptions {
  method?: string
  body?: unknown
  headers?: Record<string, string>
  query?: Record<string, string | undefined>
  /** false cho lời gọi chưa đăng nhập (login): không gắn token, 401 không xóa phiên. */
  auth?: boolean
  /** true cho các lời gọi /auth cần gửi hoặc nhận cookie làm mới (httpOnly); lời gọi khác không mang cookie. */
  cookies?: boolean
  signal?: AbortSignal
}

const PREFIX = '/api/v1'
/** Endpoint xác thực bằng cookie chỉ nhận lời gọi có header này (server dùng để chống CSRF). */
const APP_HEADER = { 'X-Requested-With': 'p069-web' }

function isErrorBody(value: unknown): value is ApiErrorBody {
  const err = (value as ApiErrorBody | null)?.error
  return typeof err === 'object' && err !== null && typeof err.code === 'string' && typeof err.message === 'string'
}

export function createApi(deps: ApiDeps) {
  // Token đã bị server từ chối (401) và đã báo giao diện. Nhiều lời gọi chạy song song cùng dùng token hết hạn
  // chỉ báo MỘT lần; token mới (đăng nhập lại) khác giá trị nên tự động hết hiệu lực của cờ này.
  let expiredToken: string | null = null

  /** `path` đã có /api/v1 (đường dẫn của nút trên thẻ) thì không thêm tiền tố lần nữa. */
  function urlFor(path: string): URL {
    // Gốc là trang hiện tại: VITE_API_URL=/ (API cùng địa chỉ với giao diện, image Docker) cho đường dẫn tương đối,
    // mà new URL() không nhận đường dẫn tương đối khi thiếu gốc. Địa chỉ tuyệt đối (dev: http://localhost:8000) bỏ qua gốc.
    const base = typeof window === 'undefined' ? 'http://localhost' : window.location.href
    return new URL(`${deps.getBaseUrl()}${path.startsWith(`${PREFIX}/`) ? '' : PREFIX}${path}`, base)
  }

  async function send(path: string, opts: RequestOptions, accept: string): Promise<{ res: Response; token: string | null }> {
    const auth = opts.auth !== false
    const url = urlFor(path)
    for (const [key, value] of Object.entries(opts.query ?? {})) {
      if (value) url.searchParams.set(key, value)
    }

    const headers: Record<string, string> = { Accept: accept, ...opts.headers }
    if (opts.body !== undefined) headers['Content-Type'] = 'application/json'
    const token = auth ? deps.getToken() : null
    if (token) headers.Authorization = `Bearer ${token}`
    if (token !== expiredToken) expiredToken = null // đã có token khác: bắt đầu phiên mới

    let res: Response
    try {
      res = await deps.fetch(url.toString(), {
        method: opts.method ?? 'GET',
        headers,
        body: opts.body === undefined ? undefined : JSON.stringify(opts.body),
        signal: opts.signal,
        ...(opts.cookies ? { credentials: 'include' as const } : {}),
      })
    } catch {
      throw new ApiError(0, 'network_error', 'Không kết nối được máy chủ')
    }
    return { res, token }
  }

  const refreshOptions: RequestOptions = { method: 'POST', auth: false, cookies: true, headers: APP_HEADER }
  let renewing: Promise<string | null> | null = null

  /** Lấy access token mới bằng cookie làm mới. Nhiều lời gọi cùng nhận 401 dùng chung MỘT lần làm mới; thất bại trả null. */
  function renew(): Promise<string | null> {
    renewing ??= (async () => {
      try {
        const { res } = await send('/auth/refresh', refreshOptions, 'application/json')
        if (!res.ok) return null
        const data = (await res.json()) as Partial<LoginResponse> | null
        if (typeof data?.access_token !== 'string') return null
        deps.setToken?.(data.access_token)
        return data.access_token
      } catch {
        return null
      } finally {
        renewing = null
      }
    })()
    return renewing
  }

  /**
   * Gửi một lời gọi; nếu access token bị từ chối (401, vd hết hạn sau 60 phút) thì làm mới bằng cookie và gọi lại một
   * lần, để người dùng không bị đẩy về trang đăng nhập giữa chừng. 401 nghĩa là server chưa làm gì nên gọi lại an toàn.
   */
  async function sendRenewing(path: string, opts: RequestOptions, accept: string): Promise<{ res: Response; token: string | null }> {
    const first = await send(path, opts, accept)
    if (first.res.status !== 401 || opts.auth === false || first.token === null || !deps.setToken) return first
    // Token đã được thay trong lúc chờ (lời gọi khác vừa làm mới, hoặc người dùng đăng nhập lại): dùng luôn token đó.
    const current = deps.getToken()
    const fresh = current !== first.token ? current : await renew()
    return fresh ? send(path, opts, accept) : first
  }

  async function failure(res: Response, token: string | null, auth: boolean): Promise<ApiError> {
    let data: unknown = null
    const text = await res.text()
    if (text) {
      try {
        data = JSON.parse(text)
      } catch {
        data = null
      }
    }
    if (res.status === 401 && auth) {
      // Bỏ qua 401 muộn của lời gọi dùng token cũ khi người dùng đã đăng nhập lại (không được xóa phiên mới),
      // và 401 trùng của cùng một token đã báo rồi.
      const stale = token !== null && deps.getToken() !== token
      const duplicate = token !== null && token === expiredToken
      if (!stale && !duplicate) {
        expiredToken = token
        deps.onUnauthorized()
      }
    }
    if (isErrorBody(data)) return new ApiError(res.status, data.error.code, data.error.message, data.error.fields ?? [])
    return new ApiError(res.status, 'http_error', `Lỗi máy chủ (${res.status})`)
  }

  async function request<T>(path: string, opts: RequestOptions = {}): Promise<T> {
    const auth = opts.auth !== false
    const { res, token } = await sendRenewing(path, opts, 'application/json')
    if (!res.ok) throw await failure(res, token, auth)

    let data: unknown = null
    const text = await res.text()
    if (text) {
      try {
        data = JSON.parse(text)
      } catch {
        data = null
      }
    }

    if (data === null && text) throw new ApiError(res.status, 'invalid_response', 'Phản hồi không đúng định dạng')
    return data as T
  }

  /** Mở stream SSE (POST): lỗi trước khi stream bắt đầu (401/404/400) ném ApiError như request thường. */
  async function stream(path: string, body: unknown, signal?: AbortSignal): Promise<AsyncGenerator<SseEvent>> {
    const { res, token } = await sendRenewing(path, { method: 'POST', body, signal }, 'text/event-stream')
    if (!res.ok) throw await failure(res, token, true)
    if (!res.body) throw new ApiError(res.status, 'invalid_response', 'Phản hồi không đúng định dạng')
    return readSse(res.body)
  }

  const caseUrl = (id: string) => `/cases/${encodeURIComponent(id)}`

  return {
    request,
    login: (email: string, password: string, role?: string) =>
      request<LoginResponse>('/auth/login', {
        method: 'POST',
        body: role ? { email, password, role } : { email, password },
        auth: false,
        cookies: true, // server đặt cookie làm mới (httpOnly) để tải lại trang không phải đăng nhập lại
      }),
    /** Đổi vai trò đang dùng (người có nhiều vai trò, T-046): cấp token mới, không cần mật khẩu. Cookie làm mới đổi theo. */
    switchRole: (role: string) =>
      request<LoginResponse>('/auth/switch-role', { method: 'POST', body: { role }, cookies: true }),
    /** Khôi phục phiên sau khi tải lại trang: cookie làm mới còn hạn thì nhận access token mới; không thì ApiError 401. */
    refresh: () => request<LoginResponse>('/auth/refresh', refreshOptions),
    /** Xóa cookie làm mới ở server (đăng xuất thật, tải lại trang không vào lại được). */
    logout: () => request<null>('/auth/logout', refreshOptions),
    me: () => request<User>('/me'),

    /** Luồng ở sidebar Trợ lý (docs/card-schema.md mục 6). */
    threads: (group?: ThreadGroup) => request<ThreadSummary[]>('/threads', { query: { group } }),
    thread: (id: string) => request<ThreadDetail>(`/threads/${encodeURIComponent(id)}`),
    /** Bấm một nút trên thẻ: đúng method + path + headers server trả, body đã điền theo mục 4.1. */
    cardAction: (action: CardAction, body: Record<string, unknown> | null) =>
      request<unknown>(action.path, {
        method: action.method,
        headers: action.headers ?? undefined,
        body: body ?? undefined,
      }),
    /**
     * `viewingThreadId`: luồng đang mở khi nhắn (vd "case:<id>"), để Trợ lý hiểu "ca này", "đơn này". Server tự kiểm
     * tra quyền xem và bỏ qua nếu không hợp lệ.
     */
    chatStream: (message: string, sessionId: string | null, viewingThreadId?: string | null, signal?: AbortSignal) =>
      stream(
        '/chat/stream',
        {
          message,
          ...(sessionId ? { session_id: sessionId } : {}),
          ...(viewingThreadId ? { viewing_thread_id: viewingThreadId } : {}),
        },
        signal,
      ),
    chatResume: (sessionId: string, resume: 'approve' | 'reject') =>
      request<{ session_id: string; response?: string }>('/chat/resume', { method: 'POST', body: { session_id: sessionId, resume } }),

    campuses: () => request<Campus[]>('/campuses'),
    users: (q: DirectoryQuery = {}) =>
      request<DirectoryUser[]>('/users', {
        query: { ...q, limit: q.limit === undefined ? undefined : String(q.limit) } as Record<string, string | undefined>,
      }),
    auditFeed: (q: AuditFeedQuery = {}) =>
      request<AuditFeedPage>('/audit', {
        query: Object.fromEntries(Object.entries(q).map(([k, v]) => [k, v === undefined ? undefined : String(v)])),
      }),

    listCases: (params: CaseListParams = {}) => request<Case[]>('/cases', { query: { ...params } }),
    getCase: (id: string) => request<CaseDetail>(caseUrl(id)),
    createCase: (body: CaseCreate) => request<Case>('/cases', { method: 'POST', body }),
    /** Mọi thao tác ghi gửi kèm `version`; lệch thì ApiError code 'version_conflict' (409). */
    patchCase: (id: string, version: number, fields: CasePatch) =>
      request<Case>(caseUrl(id), { method: 'PATCH', body: { ...fields, version } }),
    submitCase: (id: string, version: number) =>
      request<Case>(`${caseUrl(id)}/submit`, { method: 'POST', body: { version } }),
    decide: (id: string, body: DecisionRequest) =>
      request<Case>(`${caseUrl(id)}/decision`, { method: 'POST', body }),
    /** Hủy ca: version đi trong header If-Match, không phải body. */
    cancelCase: (id: string, version: number) =>
      request<Case>(caseUrl(id), { method: 'DELETE', headers: { 'If-Match': String(version) } }),

    assign: (id: string, body: AssignmentRequest) =>
      request<CaseDetail>(`${caseUrl(id)}/assignment`, { method: 'POST', body }),
    /** Người thay báo xong các tiết của mình; hoặc người điều phối xác nhận các tiết dạy bù. period_ids bỏ trống = mọi tiết hợp lệ. */
    reportDone: (id: string, body: ReportDoneRequest) =>
      request<CaseDetail>(`${caseUrl(id)}/report-done`, { method: 'POST', body }),
    /** Người thay xin miễn/đổi kèm lý do chính đáng (người thay không được từ chối tùy ý). */
    requestExemption: (id: string, body: ExemptionRequest) =>
      request<CaseDetail>(`${caseUrl(id)}/exemption`, { method: 'POST', body }),
    /** Người điều phối xử lý xin miễn: giữ phân công, đổi người hoặc xếp dạy bù. */
    resolveExemption: (id: string, body: ResolveExemptionRequest) =>
      request<CaseDetail>(`${caseUrl(id)}/exemption/resolve`, { method: 'POST', body }),
    /** Không tìm được người thay: chuyển ca sang chờ dạy bù. */
    scheduleMakeup: (id: string, body: MakeupRequest) =>
      request<CaseDetail>(`${caseUrl(id)}/makeup`, { method: 'POST', body }),
    /** Các tiết của ca (sinh khi duyệt) kèm trạng thái, người thay hiện tại và ngày dạy bù. */
    periods: (id: string) => request<CasePeriod[]>(`${caseUrl(id)}/periods`),
    substitutes: (id: string) => request<SubstituteProposal[]>(`${caseUrl(id)}/substitutes`),
    audit: (id: string) => request<AuditEntry[]>(`${caseUrl(id)}/audit`),

    /** Ủy quyền duyệt: hiệu trưởng tạo/thu hồi/xem tất cả; BGH xem của mình. */
    listDelegations: (params: { active?: boolean } = {}) =>
      request<Delegation[]>('/delegations', {
        query: { active: params.active === undefined ? undefined : String(params.active) },
      }),
    createDelegation: (body: DelegationCreate) => request<Delegation>('/delegations', { method: 'POST', body }),
    revokeDelegation: (id: string) =>
      request<Delegation>(`/delegations/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  }
}

export type Api = ReturnType<typeof createApi>

// Chế độ mock chạy không cần backend. Điều kiện viết thẳng với import.meta.env để Vite thay bằng hằng số
// lúc build và loại hẳn chunk mock khỏi bản build thường (cùng điều kiện với config.USE_MOCK).
const selectedFetch: typeof fetch = async (input, init) => {
  if (import.meta.env.VITE_USE_MOCK === 'true' || import.meta.env.MODE === 'mock') {
    const { mockFetch } = await import('./mock.ts')
    return mockFetch(input, init)
  }
  return fetch(input, init)
}

export const api = createApi({
  fetch: selectedFetch,
  getBaseUrl: getApiUrl,
  getToken,
  onUnauthorized: handleUnauthorized,
  setToken,
})
