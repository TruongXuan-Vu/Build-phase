import { afterEach, describe, expect, it, vi } from 'vitest'
import { getApiUrl } from './config.ts'

describe('getApiUrl', () => {
  afterEach(() => {
    vi.unstubAllEnvs()
  })

  it('mặc định trỏ tới backend local', () => {
    vi.stubEnv('VITE_API_URL', '')
    expect(getApiUrl()).toBe('http://localhost:8000')
  })

  it('đọc VITE_API_URL và bỏ dấu / cuối', () => {
    vi.stubEnv('VITE_API_URL', 'https://api.example.com//')
    expect(getApiUrl()).toBe('https://api.example.com')
  })
})
