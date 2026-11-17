export const APP_NAME = 'P-069 Absence Agent'

const DEFAULT_API_URL = 'http://localhost:8000'

/** Địa chỉ backend (không có dấu `/` cuối), lấy từ VITE_API_URL; mặc định là backend chạy local. */
export function getApiUrl(): string {
  const url = import.meta.env.VITE_API_URL || DEFAULT_API_URL
  return url.replace(/\/+$/, '')
}
