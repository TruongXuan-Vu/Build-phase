import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { describe, expect, it } from 'vitest'
import { ADMIN, BGH, DEPT_HEAD, PRINCIPAL, TEACHER } from '../test/helpers.tsx'
import type { User } from '../types/api.ts'
import { AuthContext } from './AuthContext.ts'
import RequireRole from './RequireRole.tsx'
import { PAGES, canAccess, pagesFor } from './access.ts'

function renderGuard(user: User | null, roles: readonly string[] | null) {
  const value = { user, expired: false, login: async () => {}, logout: () => {} }
  return render(
    <MemoryRouter initialEntries={['/secret']}>
      <AuthContext.Provider value={value}>
        <Routes>
          <Route path="/login" element={<h1>Màn đăng nhập</h1>} />
          <Route
            path="/secret"
            element={
              <RequireRole roles={roles}>
                <h1>Nội dung bảo vệ</h1>
              </RequireRole>
            }
          />
        </Routes>
      </AuthContext.Provider>
    </MemoryRouter>,
  )
}

describe('RequireRole', () => {
  it('chưa đăng nhập thì chuyển về /login', () => {
    renderGuard(null, ['teacher'])
    expect(screen.getByRole('heading', { name: 'Màn đăng nhập' })).toBeInTheDocument()
    expect(screen.queryByText('Nội dung bảo vệ')).not.toBeInTheDocument()
  })

  it('đúng vai trò thì thấy nội dung', () => {
    renderGuard(TEACHER, ['teacher'])
    expect(screen.getByRole('heading', { name: 'Nội dung bảo vệ' })).toBeInTheDocument()
  })

  it('sai vai trò thì hiện 403 và không lộ nội dung', () => {
    renderGuard(TEACHER, ['principal', 'bgh'])
    expect(screen.getByRole('alert')).toHaveTextContent('403')
    expect(screen.queryByText('Nội dung bảo vệ')).not.toBeInTheDocument()
  })

  it('roles = null: mọi người dùng đã đăng nhập đều vào được', () => {
    renderGuard(ADMIN, null)
    expect(screen.getByRole('heading', { name: 'Nội dung bảo vệ' })).toBeInTheDocument()
  })

  it('vai trò là chuỗi tự do: một vai trò chưa từng có vẫn dùng được khi được khai báo', () => {
    const lab: User = { ...TEACHER, role: 'truong_phong_thi_nghiem' }
    renderGuard(lab, ['truong_phong_thi_nghiem'])
    expect(screen.getByRole('heading', { name: 'Nội dung bảo vệ' })).toBeInTheDocument()
  })
})

describe('bảng trang theo vai trò (access.ts)', () => {
  it('canAccess: null = mọi người đã đăng nhập, không có vai trò thì không vào được', () => {
    expect(canAccess('teacher', null)).toBe(true)
    expect(canAccess(undefined, null)).toBe(false)
    expect(canAccess('teacher', ['dept_head'])).toBe(false)
    expect(canAccess('bgh', ['principal', 'bgh'])).toBe(true)
  })

  it('mỗi vai trò chỉ thấy trang của mình ngoài trang chủ', () => {
    const titles = (role: string) => pagesFor(role).map((p) => p.title)
    // Quy trình v2: teacher và dept_head (và bgh) tạo đơn; dept_head, principal, bgh điều phối; principal, bgh duyệt; principal quản lý ủy quyền
    expect(titles('teacher')).toEqual(['Trang chủ', 'Đơn của tôi', 'Việc dạy thay của tôi'])
    expect(titles('dept_head')).toEqual(['Trang chủ', 'Đơn của tôi', 'Việc dạy thay của tôi', 'Điều phối dạy thay'])
    expect(titles('bgh')).toEqual(['Trang chủ', 'Đơn của tôi', 'Duyệt đơn', 'Điều phối dạy thay', 'Ủy quyền duyệt'])
    expect(titles('principal')).toEqual(['Trang chủ', 'Duyệt đơn', 'Điều phối dạy thay', 'Ủy quyền duyệt'])
    expect(titles('admin')).toEqual(['Trang chủ', 'Quản trị'])
    expect(titles('vai_tro_la')).toEqual(['Trang chủ'])
  })

  it('đường dẫn trong bảng không trùng nhau', () => {
    expect(new Set(PAGES.map((p) => p.path)).size).toBe(PAGES.length)
    expect(new Set(PAGES.map((p) => p.key)).size).toBe(PAGES.length)
  })

  it('hiệu trưởng không tạo đơn; tổ trưởng không duyệt; không còn trang giáo vụ', () => {
    const paths = (role: string) => pagesFor(role).map((p) => p.path)
    expect(paths('principal')).not.toContain('/my-cases')
    expect(paths('dept_head')).toContain('/my-cases')
    expect(paths('dept_head')).not.toContain('/approvals')
    expect(paths('bgh')).toContain('/approvals')
    expect(PAGES.some((p) => p.path === '/registrar' || p.roles?.includes('registrar'))).toBe(false)
  })

  it('chỉ hiệu trưởng và BGH vào được trang ủy quyền; fixture vai trò dùng chuỗi đúng', () => {
    expect(pagesFor('dept_head').some((p) => p.path === '/delegations')).toBe(false)
    expect(pagesFor('teacher').some((p) => p.path === '/delegations')).toBe(false)
    expect([DEPT_HEAD.role, BGH.role, PRINCIPAL.role]).toEqual(['dept_head', 'bgh', 'principal'])
  })
})
