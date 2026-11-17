import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'
import App from './App.tsx'

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
}

describe('App routing', () => {
  it('trang chủ hiển thị tên dự án', () => {
    renderAt('/')
    expect(screen.getByRole('heading', { level: 1, name: 'P-069 Absence Agent' })).toBeInTheDocument()
  })

  it('đường dẫn lạ hiển thị trang 404 và có link về trang chủ', () => {
    renderAt('/khong-co-trang-nay')
    expect(screen.getByRole('heading', { level: 1, name: '404' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Về trang chủ' })).toHaveAttribute('href', '/')
  })
})
