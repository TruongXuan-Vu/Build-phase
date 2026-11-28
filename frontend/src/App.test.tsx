import { screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { clearSession } from './lib/session.ts'
import { renderApp, stubBackend } from './test/helpers.tsx'

describe('App routing', () => {
  beforeEach(() => {
    clearSession()
    stubBackend({}) // lúc mở trang app hỏi server còn phiên không (POST /auth/refresh): ở đây là không
  })
  afterEach(() => vi.unstubAllGlobals())

  it('chưa đăng nhập vào trang chủ thì về màn Đăng nhập', async () => {
    renderApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: 'Đăng nhập' })).toBeInTheDocument()
  })

  it('màn Đăng nhập không cần đăng nhập và có tên dự án ở header', async () => {
    renderApp('/login')
    expect(await screen.findByRole('heading', { name: 'Đăng nhập' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Điều phối dạy thay' })).toBeInTheDocument()
  })

  it('đường dẫn lạ hiển thị trang 404 và có nút về Trợ lý', () => {
    renderApp('/khong-co-trang-nay')
    expect(screen.getByRole('heading', { level: 1, name: 'Không tìm thấy trang' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Về Trợ lý' })).toHaveAttribute('href', '/')
  })
})
