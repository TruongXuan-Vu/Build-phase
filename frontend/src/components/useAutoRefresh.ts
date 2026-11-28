import { useEffect, useRef } from 'react'

/** Nạp lại định kỳ: đủ thưa để không dồn tải cho server, đủ dày để việc mới (vừa được bố trí dạy thay) hiện trong một phút. */
export const REFRESH_MS = 60_000
/** Quay lại tab ngay sau một lần nạp thì không nạp lần nữa. */
const MIN_GAP_MS = 5_000

/**
 * Gọi `reload` mỗi `REFRESH_MS` khi tab đang hiện, và ngay khi người dùng quay lại tab hoặc cửa sổ. Tab ẩn thì không gọi.
 * Vì sao có: danh sách việc trước đây chỉ nạp lúc mở trang, mà tải lại trang thì mất phiên đăng nhập, nên người được bố
 * trí dạy thay không thấy việc mới nếu không đăng nhập lại.
 */
export function useAutoRefresh(reload: () => unknown, intervalMs: number = REFRESH_MS): void {
  const latest = useRef(reload)
  useEffect(() => {
    latest.current = reload
  })
  useEffect(() => {
    let last = Date.now()
    const run = (minGap: number) => {
      if (document.visibilityState !== 'visible' || Date.now() - last < minGap) return
      last = Date.now()
      void latest.current()
    }
    const onReturn = () => run(MIN_GAP_MS)
    const timer = setInterval(() => run(0), intervalMs)
    document.addEventListener('visibilitychange', onReturn)
    window.addEventListener('focus', onReturn)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', onReturn)
      window.removeEventListener('focus', onReturn)
    }
  }, [intervalMs])
}
