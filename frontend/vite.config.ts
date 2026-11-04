import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

// https://vite.dev/config/
// 开发与预览都通过同源代理访问后端：
// 刷新令牌是 httpOnly Cookie，必须同源才能被浏览器携带，
// 因此 VITE_API_BASE_URL 使用相对路径 /api/v1 而非后端绝对地址。
// 生产环境由 frontend/nginx.conf 的 location /api/ 承担同样的反代。
const apiProxy = {
  '/api': {
    target: 'http://127.0.0.1:8000',
    changeOrigin: false,
    // SSE 流式问答可能持续数分钟
    timeout: 300000,
    proxyTimeout: 300000,
  },
}

export default defineConfig({
  plugins: [vue()],

  server: {
    // 默认只监听 localhost，在 Windows 上会解析到 ::1，
    // 导致 http://127.0.0.1:5173 无法访问（浏览器走 IPv4 时打不开）。
    // host: true 同时监听 IPv4 / IPv6，两种写法都能进。
    host: true,
    port: 5173,
    strictPort: true,
    proxy: apiProxy,
  },

  preview: {
    host: true,
    port: 4173,
    strictPort: true,
    proxy: apiProxy,
  },
})
