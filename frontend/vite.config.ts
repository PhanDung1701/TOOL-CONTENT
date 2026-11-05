import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    host: '127.0.0.1',
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8001',
        changeOrigin: true,
        timeout: 600_000,
        proxyTimeout: 600_000,
      },
      '/projects_media': {
        target: 'http://127.0.0.1:8001',
        changeOrigin: true,
        timeout: 600_000,
        proxyTimeout: 600_000,
      }
    }
  }
})
