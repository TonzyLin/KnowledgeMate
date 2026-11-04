import axios from 'axios'

import { API_BASE_URL } from './apiBase'

/**
 * 会话令牌管理。
 *
 * 安全约定：
 * - 访问令牌只保存在内存中（不写入 localStorage / sessionStorage），
 *   XSS 无法持久化窃取；页面刷新后由 httpOnly Cookie 静默恢复。
 * - 刷新令牌完全不出现在 JS 里，由后端通过 httpOnly + SameSite=Lax
 *   Cookie 下发，前端只能调用 /auth/refresh 让它轮换。
 * - 并发 401 共享同一个刷新 Promise（单飞），避免重复轮换导致会话互踢。
 */

const LEGACY_TOKEN_KEY = 'access_token'

interface RefreshResponse {
  access_token: string
  token_type: string
  expires_in: number
}

let accessToken: string | null = null
let refreshPromise: Promise<boolean> | null = null
let redirecting = false

/**
 * 兼容旧版本：把历史写在 localStorage 的令牌转入内存后立即删除。
 * 只执行一次，之后不再向 localStorage 写入任何令牌。
 */
function migrateLegacyToken(): void {
  try {
    const legacy = localStorage.getItem(LEGACY_TOKEN_KEY)

    if (legacy) {
      accessToken = legacy
      localStorage.removeItem(LEGACY_TOKEN_KEY)
    }
  } catch {
    // 隐私模式下 localStorage 可能不可访问，忽略即可
  }
}

migrateLegacyToken()

export function getAccessToken(): string | null {
  return accessToken
}

export function setAccessToken(token: string | null): void {
  accessToken = token
}

export function isAuthenticated(): boolean {
  return Boolean(accessToken)
}

/** 裸 axios 实例，避免与 utils/request.ts 形成循环依赖。 */
const authClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 15000,
  withCredentials: true,
})

/** 用刷新令牌换取新的访问令牌；并发调用只发一次请求。 */
export function refreshSession(): Promise<boolean> {
  if (refreshPromise) return refreshPromise

  refreshPromise = (async () => {
    try {
      const { data } = await authClient.post<RefreshResponse>(
        '/auth/refresh',
      )

      if (!data?.access_token) {
        accessToken = null
        return false
      }

      accessToken = data.access_token
      return true
    } catch {
      accessToken = null
      return false
    } finally {
      refreshPromise = null
    }
  })()

  return refreshPromise
}

/** 页面启动/路由守卫调用：内存已有令牌则直接放行。 */
export async function restoreSession(): Promise<boolean> {
  if (accessToken) return true

  return refreshSession()
}

/** 退出登录：先撤销服务端会话，无论成功与否都清理本地态。 */
export async function logoutSession(): Promise<void> {
  try {
    await authClient.post('/auth/logout')
  } catch {
    // 网络异常也必须清理本地状态
  }

  accessToken = null
}

/** 刷新失败后统一跳登录，多个并发 401 只跳一次。 */
export function redirectToLogin(): void {
  accessToken = null

  try {
    localStorage.removeItem(LEGACY_TOKEN_KEY)
  } catch {
    // ignore
  }

  // 已在登录页（例如密码错误触发的 401）不应占用跳转标志
  if (window.location.pathname.includes('/login') || redirecting) {
    return
  }

  redirecting = true
  window.location.href = '/login'
}
