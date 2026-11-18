import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from '../lib/api.ts'
import { loadDirectory, resetDirectoryCache } from './directory.ts'

afterEach(() => {
  resetDirectoryCache()
  vi.restoreAllMocks()
})

describe('loadDirectory', () => {
  it('nạp một lần cho mỗi cơ sở, lọc cơ sở ở server', async () => {
    const users = vi.spyOn(api, 'users').mockResolvedValue([])
    await loadDirectory('campus-a')
    await loadDirectory('campus-a')
    await loadDirectory(null)
    expect(users).toHaveBeenCalledTimes(2)
    expect(users).toHaveBeenNthCalledWith(1, { limit: 200, campus_id: 'campus-a' })
    expect(users).toHaveBeenNthCalledWith(2, { limit: 200 })
  })

  it('resetDirectoryCache bỏ danh bạ cũ (đăng xuất, đổi vai trò)', async () => {
    const users = vi.spyOn(api, 'users').mockResolvedValue([])
    await loadDirectory('campus-a')
    resetDirectoryCache()
    await loadDirectory('campus-a')
    expect(users).toHaveBeenCalledTimes(2)
  })

  it('lần nạp lỗi không bị nhớ', async () => {
    const users = vi.spyOn(api, 'users').mockRejectedValueOnce(new Error('mạng')).mockResolvedValue([])
    await expect(loadDirectory()).rejects.toThrow('mạng')
    await expect(loadDirectory()).resolves.toEqual([])
    expect(users).toHaveBeenCalledTimes(2)
  })
})
