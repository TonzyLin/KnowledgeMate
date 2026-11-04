import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [vue()],

  server: {
    // 默认只监听 localhost，在 Windows 上会解析到 ::1，
    // 导致 http://127.0.0.1:5173 无法访问（浏览器走 IPv4 时打不开）。
    // host: true 同时监听 IPv4 / IPv6，两种写法都能进。
    host: true,
    port: 5173,
    strictPort: true,
  },

  preview: {
    host: true,
    port: 4173,
    strictPort: true,
  },
})
