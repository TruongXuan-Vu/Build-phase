import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const target = `http://127.0.0.1:${process.env.API_PORT ?? 8000}`
const proxy = { '/api': target, '/health': target }

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { port: 5273, strictPort: true, proxy },
  preview: { port: 4174, strictPort: true, proxy },
})
