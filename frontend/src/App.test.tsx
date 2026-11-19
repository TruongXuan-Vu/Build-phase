import { screen } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'
import { clearSession } from './lib/session.ts'
import { renderApp } from './test/helpers.tsx'

describe('App routing', () => {
  beforeEach(() => clearSession())

  it('chưa đăng nhập vào trang chủ thì về màn Đăng nhập', () => {
    renderApp('/')
    expect(screen.getByRole('heading', { level: 1, name: 'Đăng nhập' })).toBeInTheDocument()
  })

  it('màn Đăng nhập không cần đăng nhập và có tên dự án ở header', () => {
    renderApp('/login')
    expect(screen.getByRole('heading', { name: 'Đăng nhập' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Điều phối dạy thay' })).toBeInTheDocument()
  })

  it('đường dẫn lạ hiển thị trang 404 và có nút về Trợ lý', () => {
    renderApp('/khong-co-trang-nay')
    expect(screen.getByRole('heading', { level: 1, name: 'Không tìm thấy trang' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Về Trợ lý' })).toHaveAttribute('href', '/')
  })
})
