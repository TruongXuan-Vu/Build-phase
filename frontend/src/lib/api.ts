import type {
  ApiErrorBody,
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
import { getToken, handleUnauthorized } from './session.ts'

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
}

interface RequestOptions {
  method?: string
  body?: unknown
  headers?: Record<string, string>
  query?: Record<string, string | undefined>
  /** false cho lời gọi chưa đăng nhập (login): không gắn token, 401 không xóa phiên. */
  auth?: boolean
}

const PREFIX = '/api/v1'

function isErrorBody(value: unknown): value is ApiErrorBody {
  const err = (value as ApiErrorBody | null)?.error
  return typeof err === 'object' && err !== null && typeof err.code === 'string' && typeof err.message === 'string'
}

export function createApi(deps: ApiDeps) {
  // Token đã bị server từ chối (401) và đã báo giao diện. Nhiều lời gọi chạy song song cùng dùng token hết hạn
  // chỉ báo MỘT lần; token mới (đăng nhập lại) khác giá trị nên tự động hết hiệu lực của cờ này.
  let expiredToken: string | null = null

  async function request<T>(path: string, opts: RequestOptions = {}): Promise<T> {
    const auth = opts.auth !== false
    const url = new URL(`${deps.getBaseUrl()}${PREFIX}${path}`)
    for (const [key, value] of Object.entries(opts.query ?? {})) {
      if (value) url.searchParams.set(key, value)
    }

    const headers: Record<string, string> = { Accept: 'application/json', ...opts.headers }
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
      })
    } catch {
      throw new ApiError(0, 'network_error', 'Không kết nối được máy chủ')
    }

    let data: unknown = null
    const text = await res.text()
    if (text) {
      try {
        data = JSON.parse(text)
      } catch {
        data = null
      }
    }

    if (!res.ok) {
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
      if (isErrorBody(data)) {
        throw new ApiError(res.status, data.error.code, data.error.message, data.error.fields ?? [])
      }
      throw new ApiError(res.status, 'http_error', `Lỗi máy chủ (${res.status})`)
    }
    if (data === null && text) throw new ApiError(res.status, 'invalid_response', 'Phản hồi không đúng định dạng')
    return data as T
  }

  const caseUrl = (id: string) => `/cases/${encodeURIComponent(id)}`

  return {
    request,
    login: (email: string, password: string) =>
      request<LoginResponse>('/auth/login', { method: 'POST', body: { email, password }, auth: false }),
    me: () => request<User>('/me'),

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
})
