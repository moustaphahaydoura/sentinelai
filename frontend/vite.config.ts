import { defineConfig } from 'vite'

export default defineConfig({
  server: { host: '127.0.0.1', proxy: { '/api': { target: 'http://127.0.0.1:8000', ws: true } } },
  build: {rollupOptions: {output: {manualChunks: {
    charts: ['recharts'], topology: ['@xyflow/react'],
  }}}},
})
