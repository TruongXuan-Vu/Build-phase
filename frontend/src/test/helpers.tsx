import { render } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { vi } from 'vitest'
import App from '../App.tsx'
import AuthProvider from '../auth/AuthProvider.tsx'
import type { User } from '../types/api.ts'

export function jsonRes(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

export function errRes(status: number, code: string, message: string, fields?: string[]): Response {
  return jsonRes({ error: { code, message, ...(fields ? { fields } : {}) } }, status)
}

export const TEACHER: User = {
  id: 'u-teacher',
  tenant_id: 'demo-school',
  email: 'teacher@demo.vn',
  name: 'Giáo viên Mẫu',
  role: 'teacher',
  teacher_id: 't-001',
  department: 'Toán',
  campus_id: 'campus-a',
}
export const DEPT_HEAD: User = { ...TEACHER, id: 'u-dept-head', name: 'Tổ trưởng Toán', role: 'dept_head', teacher_id: null }
export const BGH: User = { ...TEACHER, id: 'u-bgh', name: 'BGH Cơ sở A', role: 'bgh', teacher_id: null, department: null }
export const PRINCIPAL: User = {
  ...TEACHER,
  id: 'u-principal',
  name: 'Hiệu trưởng Mẫu',
  role: 'principal',
  teacher_id: null,
  department: null,
  campus_id: null,
}
export const ADMIN: User = { ...TEACHER, id: 'u-admin', name: 'Admin', role: 'admin', teacher_id: null, department: null, campus_id: null }

type Handler = (init: RequestInit | undefined) => Response | Promise<Response>

/** Thay fetch toàn cục bằng bảng "METHOD /đường-dẫn" -> hàm trả Response. Trả về mock để kiểm tra các lời gọi. */
export function stubBackend(routes: Record<string, Handler>) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const key = `${init?.method ?? 'GET'} ${url.pathname.replace('/api/v1', '')}`
    const handler = routes[key]
    if (!handler) return errRes(404, 'not_found', `chưa stub ${key}`)
    return handler(init)
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

/** Backend giả cho đăng nhập thành công với `user`; các route khác truyền thêm vào `extra`. */
export function loginRoutes(user: User, extra: Record<string, Handler> = {}): Record<string, Handler> {
  return {
    'POST /auth/login': () => jsonRes({ access_token: `tok-${user.id}`, user }),
    'GET /me': () => jsonRes(user),
    'GET /cases': () => jsonRes([]),
    'GET /threads': () => jsonRes([]),
    ...extra,
  }
}

export function renderApp(path = '/') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <App />
      </AuthProvider>
    </MemoryRouter>,
  )
}
