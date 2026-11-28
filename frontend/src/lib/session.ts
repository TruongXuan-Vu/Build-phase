/**
 * Phiên đăng nhập: access token chỉ giữ TRONG BỘ NHỚ của trang (biến module), không ghi vào
 * localStorage, sessionStorage hay cookie.
 *
 * Vì sao: token trong localStorage/sessionStorage đọc được bằng JavaScript, nên một lỗ XSS đánh cắp
 * được token và dùng lại ở nơi khác sau khi người dùng đã rời trang. Giữ trong bộ nhớ thì XSS vẫn gọi
 * được API trong lúc trang còn mở, nhưng không mang token đi được.
 *
 * Tải lại trang (F5) không còn mất phiên: lúc đăng nhập server đặt thêm cookie httpOnly chứa token làm mới
 * (JavaScript không đọc được, chỉ gửi tới /api/v1/auth). Trang tải lại gọi POST /auth/refresh để lấy access token mới
 * (AuthProvider), và lớp API tự làm mới khi access token hết hạn giữa chừng (lib/api.ts). Mặc định là cookie phiên:
 * đóng trình duyệt thì hết; bấm Đăng xuất thì server xóa cookie.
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
