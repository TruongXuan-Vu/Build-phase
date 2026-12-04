import type { paths } from './schema.ts'
import { readSse, type SseEvent } from './sse.ts'
import type { LoginResponse } from './types.ts'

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

type Verb = 'get' | 'post' | 'put' | 'patch' | 'delete'
export type Op<P extends keyof paths, V extends Verb> = paths[P][V]
export type PathsWith<V extends Verb> = { [P in keyof paths]: paths[P][V] extends { responses: unknown } ? P : never }[keyof paths]
type Json<R> = R extends { content: { 'application/json': infer T } } ? T : undefined
export type Ok<O> = O extends { responses: infer R } ? (R extends { 200: infer A } ? Json<A> : R extends { 201: infer B } ? Json<B> : undefined) : never
export type Opts<O> = { signal?: AbortSignal; headers?: Record<string, string> } & (O extends { parameters: { path: infer X } } ? { path: X } : unknown) &
  (O extends { parameters: { query?: infer Q } } ? { query?: Q } : unknown) &
  (O extends { requestBody: { content: { 'application/json': infer B } } } ? { json: B } : unknown)
export type OptArg<O> = object extends Opts<O> ? [opts?: Opts<O>] : [opts: Opts<O>]

interface Send {
  path?: object
  query?: object
  json?: unknown
  raw?: Blob
  headers?: Record<string, string>
  signal?: AbortSignal
  accept?: string
  anonymous?: boolean
}

const AUTH = '/api/v1/auth'
const APP_HEADER = { 'X-Requested-With': 'p069-web' }

function urlFor(path: string, o: Send) {
  const params = (o.path ?? {}) as Record<string, unknown>
  const filled = path.replace(/\{(\w+)\}/g, (_, k: string) => encodeURIComponent(String(params[k])))
  const q = new URLSearchParams()
  for (const [k, v] of Object.entries(o.query ?? {})) if (v !== undefined && v !== null && v !== '') q.set(k, String(v))
  return q.size ? `${filled}?${q}` : filled
}

async function failure(res: Response): Promise<ApiError> {
  const body = (await res.json().catch(() => null)) as { error?: { code: string; message: string; fields?: string[] }; detail?: unknown } | null
  if (body?.error) return new ApiError(res.status, body.error.code, body.error.message, body.error.fields)
  if (typeof body?.detail === 'string') return new ApiError(res.status, 'http_error', body.detail)
  return new ApiError(res.status, 'http_error', res.status >= 500 ? 'Máy chủ đang gặp lỗi. Bạn thử lại sau ít phút.' : `Máy chủ từ chối yêu cầu (${res.status}).`)
}

export function createClient(doFetch: typeof fetch) {
  let token: string | null = null
  let renewing: Promise<LoginResponse | null> | null = null
  let onSession: (s: LoginResponse | null) => void = () => {}

  const accept = (s: LoginResponse | null) => {
    token = s?.access_token ?? null
    onSession(s)
  }

  async function raw(method: string, path: string, o: Send): Promise<{ res: Response; used: string | null }> {
    const used = o.anonymous ? null : token
    try {
      const res = await doFetch(urlFor(path, o), {
        method,
        headers: {
          Accept: o.accept ?? 'application/json',
          ...(o.json !== undefined ? { 'Content-Type': 'application/json' } : {}),
          ...(used ? { Authorization: `Bearer ${used}` } : {}),
          ...(path.startsWith(AUTH) ? APP_HEADER : {}),
          ...o.headers,
        },
        body: o.raw ?? (o.json === undefined ? undefined : JSON.stringify(o.json)),
        signal: o.signal,
      })
      return { res, used }
    } catch (e) {
      if (o.signal?.aborted) throw e
      throw new ApiError(0, 'network_error', 'Không kết nối được máy chủ. Bạn kiểm tra mạng rồi thử lại.')
    }
  }

  function renew(): Promise<LoginResponse | null> {
    renewing ??= (async () => {
      try {
        const { res } = await raw('POST', `${AUTH}/refresh`, { anonymous: true })
        if (res.status === 401) {
          accept(null)
          return null
        }
        if (!res.ok) throw await failure(res)
        const s = (await res.json()) as LoginResponse
        accept(s)
        return s
      } finally {
        renewing = null
      }
    })()
    return renewing
  }

  async function send(method: string, path: string, o: Send = {}): Promise<Response> {
    const first = await raw(method, path, o)
    let res = first.res
    if (res.status === 401 && first.used) {
      const replaced = token !== first.used ? token : (await renew())?.access_token
      if (!replaced) throw await failure(res)
      res = (await raw(method, path, o)).res
    }
    if (!res.ok) throw await failure(res)
    return res
  }

  async function json(method: string, path: string, o: Send = {}): Promise<unknown> {
    const text = await (await send(method, path, o)).text()
    return text ? JSON.parse(text) : undefined
  }

  const typed =
    <V extends Verb>(v: V) =>
    <P extends PathsWith<V>>(path: P, ...[opts]: OptArg<Op<P, V>>) =>
      json(v.toUpperCase(), path, (opts ?? {}) as Send) as Promise<Ok<Op<P, V>>>

  const signIn = async (path: string, body: object, anonymous: boolean) => {
    const s = (await json('POST', `${AUTH}/${path}`, { json: body, anonymous })) as LoginResponse
    accept(s)
    return s
  }

  return {
    get: typed('get'),
    post: typed('post'),
    put: typed('put'),
    patch: typed('patch'),
    delete: typed('delete'),
    json,
    renew,
    login: (email: string, password: string) => signIn('login', { email, password }, true),
    changePassword: (current_password: string, new_password: string) => signIn('change-password', { current_password, new_password }, false),
    switchRole: (role: string) => signIn('switch-role', { role }, false),
    async logout() {
      await raw('POST', `${AUTH}/logout`, { anonymous: true }).catch(() => undefined)
      accept(null)
    },
    onSession(f: (s: LoginResponse | null) => void) {
      onSession = f
    },
    async stream(path: PathsWith<'post'>, body: unknown, signal: AbortSignal): Promise<AsyncGenerator<SseEvent>> {
      const res = await send('POST', path, { json: body, signal, accept: 'text/event-stream' })
      return readSse(res.body!)
    },
    async download(path: PathsWith<'get'>, query: object): Promise<{ name: string; blob: Blob }> {
      const res = await send('GET', path, { query, accept: '*/*' })
      const name = /filename="?([^";]+)"?/.exec(res.headers.get('Content-Disposition') ?? '')?.[1] ?? 'du-lieu.csv'
      return { name, blob: await res.blob() }
    },
  }
}

export const api = createClient((input, init) => fetch(input, init))
