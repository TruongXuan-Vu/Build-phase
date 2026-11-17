/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Địa chỉ backend FastAPI, ví dụ http://localhost:8000 (không chứa bí mật: mọi biến VITE_* đều lộ ra trình duyệt). */
  readonly VITE_API_URL?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
