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
    expect(screen.getByRole('link', { name: 'P-069 Absence Agent' })).toBeInTheDocument()
  })

  it('đường dẫn lạ hiển thị trang 404 và có link về trang chủ', () => {
    renderApp('/khong-co-trang-nay')
    expect(screen.getByRole('heading', { level: 1, name: '404' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Về trang chủ' })).toHaveAttribute('href', '/')
  })
})
