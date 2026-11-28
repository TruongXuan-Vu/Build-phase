import { render } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { REFRESH_MS, useAutoRefresh } from './useAutoRefresh.ts'

function Probe({ reload }: { reload: () => void }) {
  useAutoRefresh(reload)
  return null
}

function setVisibility(state: 'visible' | 'hidden') {
  Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => state })
  document.dispatchEvent(new Event('visibilitychange'))
}

describe('useAutoRefresh', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => {
    setVisibility('visible')
    vi.useRealTimers()
  })

  it('nạp lại mỗi phút khi tab đang hiện, không nạp khi tab ẩn, và nạp ngay khi quay lại tab', () => {
    const reload = vi.fn()
    const view = render(<Probe reload={reload} />)
    expect(reload).not.toHaveBeenCalled() // lần nạp đầu là việc của trang, không phải của hook
    vi.advanceTimersByTime(REFRESH_MS)
    expect(reload).toHaveBeenCalledTimes(1)

    setVisibility('hidden')
    vi.advanceTimersByTime(REFRESH_MS * 3)
    expect(reload).toHaveBeenCalledTimes(1)

    setVisibility('visible')
    expect(reload).toHaveBeenCalledTimes(2)
    window.dispatchEvent(new Event('focus')) // cùng lúc với visibilitychange: không nạp hai lần liền nhau
    expect(reload).toHaveBeenCalledTimes(2)

    view.unmount()
    vi.advanceTimersByTime(REFRESH_MS * 2)
    expect(reload).toHaveBeenCalledTimes(2)
  })
})
