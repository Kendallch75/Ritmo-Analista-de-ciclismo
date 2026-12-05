import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          const path = id.replaceAll('\\', '/')
          if (/node_modules\/(react|react-dom|scheduler)\//.test(path)) return 'react'
          if (/node_modules\/(d3-[^/]+|victory-vendor)\//.test(path)) return 'chart-math'
          if (/node_modules\/recharts\//.test(path)) return 'charts'
        },
      },
    },
  },
  server: {
    proxy: { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: false } },
    fs: { deny: ['.env', '.env.*', '*.{crt,pem}', '**/.git/**', '**/storage/**'] },
  },
})
