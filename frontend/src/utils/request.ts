import axios from 'axios'
import type { InternalAxiosRequestConfig } from 'axios'
import { API_BASE_URL } from './apiBase'

import {
  getAccessToken,
  redirectToLogin,
  refreshSession,
} from './authSession'

/**
 * 把 FastAPI 的各种错误结构压成一句可读文案。
 *
 * - 业务错误：{ error: { code, message } }
 * - 校验错误 422：detail 是数组，元素形如
 *   { loc: ['body','file'], msg: 'Field required', type: 'missing' }
 * - 普通错误：detail 是字符串
 *
 * 之前直接把 detail 交给 Error 构造，数组会变成
 * "[object Object]"，用户完全看不出失败原因。
 */
function extractErrorMessage(data: unknown, fallback: string): string {
  if (!data || typeof data !== 'object') {
    return fallback
  }

  const payload = data as {
    error?: { message?: unknown }
    detail?: unknown
    message?: unknown
  }

  const businessMessage = payload.error?.message

  if (typeof businessMessage === 'string' && businessMessage) {
    return businessMessage
  }

  const detail = payload.detail

  if (typeof detail === 'string' && detail) {
    return detail
  }

  if (Array.isArray(detail)) {
    const parts = detail
      .map((item) => {
        if (typeof item === 'string') return item

        if (item && typeof item === 'object') {
          const entry = item as { msg?: unknown; loc?: unknown }
          const msg = typeof entry.msg === 'string' ? entry.msg : ''
          const loc = Array.isArray(entry.loc)
            ? entry.loc.filter((key) => key !== 'body').join('.')
            : ''

          if (!msg) return ''
          return loc ? `${loc}：${msg}` : msg
        }

        return ''
      })
      .filter(Boolean)

    if (parts.length) {
      return parts.join('；')
    }
  }

  if (typeof payload.message === 'string' && payload.message) {
    return payload.message
  }

  return fallback
}

const request = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30000,
  // 同源（Vite proxy / Nginx 反代）携带 httpOnly 刷新令牌 Cookie
  withCredentials: true,
})

type RetryableConfig = InternalAxiosRequestConfig & {
  _authRetried?: boolean
  _serverRetryCount?: number
}

const AUTH_PATHS = ['/auth/login', '/auth/refresh', '/auth/logout']
const IDEMPOTENT_METHODS = new Set(['get', 'head', 'put', 'delete'])
const MAX_SERVER_RETRIES = 3

// 注意：不要在这里设置默认 Content-Type。
// axios 会按请求体类型自动选择：
// - 普通对象 → application/json
// - FormData → multipart/form-data（由浏览器补 boundary）
// 若强制 application/json，axios 会把 FormData 序列化成
// JSON 字符串，后端将收不到文件字段（上传直接失败）。

// 请求拦截器：从内存读取访问令牌，不再依赖 localStorage
request.interceptors.request.use(
  (config) => {
    const token = getAccessToken()

    if (token) {
      config.headers.Authorization = `Bearer ${token}`
    }

    return config
  },
  (error) => Promise.reject(error),
)

// 响应拦截器
request.interceptors.response.use(
  (response) => response.data,
  async (error) => {
    const status = error.response?.status
    const config = error.config as RetryableConfig | undefined
    const url = config?.url || ''

    // 401：并发请求共享一次刷新，成功后只重放一次
    if (status === 401 && config) {
      const isAuthCall = AUTH_PATHS.some((path) => url.includes(path))

      if (!isAuthCall && !config._authRetried) {
        config._authRetried = true

        if (await refreshSession()) {
          config.headers.Authorization = `Bearer ${getAccessToken()}`
          return request(config)
        }
      }

      redirectToLogin()
    }

    // 5xx：仅对幂等请求做有限次退避重试，避免重复提交写操作
    const method = (config?.method || 'get').toLowerCase()

    if (
      status !== undefined &&
      status >= 500 &&
      config &&
      IDEMPOTENT_METHODS.has(method)
    ) {
      const count = config._serverRetryCount ?? 0

      if (count < MAX_SERVER_RETRIES) {
        config._serverRetryCount = count + 1
        await new Promise((resolve) =>
          setTimeout(resolve, 200 * 2 ** count),
        )
        return request(config)
      }
    }

    // 后端统一错误结构：{ success, error: { code, message }, request_id, detail }
    const data = error.response?.data

    const message = extractErrorMessage(data, error.message || '请求失败')

    // 保留 HTTP 状态码与错误码，便于调用方区分冲突、未授权等场景
    const normalized = new Error(message) as Error & {
      status?: number
      code?: string
      requestId?: string
    }

    normalized.status = error.response?.status
    normalized.code = data?.error?.code
    normalized.requestId = data?.request_id

    return Promise.reject(normalized)
  },
)

export default request