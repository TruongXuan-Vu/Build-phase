export const APP_NAME = 'P-069 Absence Agent'

const DEFAULT_API_URL = 'http://localhost:8000'

/** Chế độ mock: VITE_USE_MOCK=true hoặc `vite --mode mock` (npm run dev:mock). Hằng số tĩnh để bản build thường loại mã mock. */
export const USE_MOCK = import.meta.env.VITE_USE_MOCK === 'true' || import.meta.env.MODE === 'mock'

/** Địa chỉ backend (không có dấu `/` cuối), lấy từ VITE_API_URL; mặc định là backend chạy local. */
export function getApiUrl(): string {
  const url = import.meta.env.VITE_API_URL || DEFAULT_API_URL
  return url.replace(/\/+$/, '')
}
