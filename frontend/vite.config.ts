import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    // Cố định cổng 3000 để khớp CORS_ORIGINS mặc định của backend (http://localhost:3000).
    // strictPort: cổng bận thì báo lỗi, không tự nhảy sang cổng khác (sẽ bị CORS chặn).
    port: 3000,
    strictPort: true,
    // Cho phép đọc fixture thẻ dùng chung với backend ở ../tests/fixtures/cards (src/cards/fixtures.ts)
    fs: { allow: ['..'] },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
  },
})
