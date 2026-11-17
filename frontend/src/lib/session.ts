/**
 * Phiên đăng nhập: access token chỉ giữ TRONG BỘ NHỚ của trang (biến module), không ghi vào
 * localStorage, sessionStorage hay cookie.
 *
 * Vì sao: token trong localStorage/sessionStorage đọc được bằng JavaScript, nên một lỗ XSS đánh cắp
 * được token và dùng lại ở nơi khác sau khi người dùng đã rời trang. Giữ trong bộ nhớ thì XSS vẫn gọi
 * được API trong lúc trang còn mở, nhưng không mang token đi được.
 * Đổi lại: tải lại trang (F5) hoặc đóng tab là mất phiên, phải đăng nhập lại.
 * Hướng tốt hơn về sau cần backend hỗ trợ: cookie httpOnly + SameSite (kèm chống CSRF) và refresh token.
 */

type Listener = () => void

let token: string | null = null
const listeners = new Set<Listener>()
let unauthorizedHandler: (() => void) | null = null

export function getToken(): string | null {
  return token
}

export function setToken(value: string | null): void {
  token = value
  listeners.forEach((l) => l())
}

export function clearSession(): void {
  setToken(null)
}

/** Đăng ký nghe thay đổi phiên (dùng cho useSyncExternalStore). Trả về hàm hủy đăng ký. */
export function subscribe(listener: Listener): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

/** Lớp API gọi hàm này khi gặp 401 trên một lời gọi có đăng nhập: xóa phiên rồi báo cho giao diện. */
export function handleUnauthorized(): void {
  const had = token !== null
  clearSession()
  if (had) unauthorizedHandler?.()
}

/** Giao diện đặt hàm điều hướng về /login. Trả về hàm gỡ. */
export function onUnauthorized(handler: () => void): () => void {
  unauthorizedHandler = handler
  return () => {
    if (unauthorizedHandler === handler) unauthorizedHandler = null
  }
}
