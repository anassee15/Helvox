import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// The browser calls /api/*; Vite forwards it to FastAPI, so no CORS setup is needed.
const proxy = {
  '/api': {
    target: 'http://127.0.0.1:8000',
    rewrite: (path) => path.replace(/^\/api/, ''),
  },
}

export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy },
  preview: { proxy },
})
