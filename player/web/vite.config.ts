import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 产物直接落到 player/dist，Flask 以 /dist/ 托管；旧的 vanilla 前端保留在 static/
export default defineConfig({
  plugins: [vue()],
  base: '/dist/',
  build: {
    outDir: fileURLToPath(new URL('../dist', import.meta.url)),
    emptyOutDir: true,
    assetsDir: 'assets',
  },
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    port: 5173,
    proxy: {
      '/api': 'http://127.0.0.1:8765',
      '/wechat-callback': 'http://127.0.0.1:8765',
    },
  },
})
