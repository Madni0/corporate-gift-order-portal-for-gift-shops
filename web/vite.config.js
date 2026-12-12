import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The FastAPI backend serves the built app; in dev, /api is proxied to it.
export default defineConfig({
  plugins: [react()],
  server: { proxy: { '/api': 'http://127.0.0.1:8000' } },
})
