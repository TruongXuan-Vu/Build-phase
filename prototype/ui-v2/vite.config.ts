import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Cổng 5273: cổng 3000 do frontend/ giữ (strictPort).
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { port: 5273, strictPort: true },
  preview: { port: 4174, strictPort: true },
})
