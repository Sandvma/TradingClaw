import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// PWA v0.1 (no service worker yet). We just serve a mobile-friendly web panel.
export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 8790,
    strictPort: true,
  },
})
