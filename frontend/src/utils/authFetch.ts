import { getAccessToken, refreshSession } from './authSession'

/**
 * 带认证头的 fetch 封装，供 SSE 流式问答、Agent 流、报告导出、
 * 原文下载等不走 axios 的请求使用。
 *
 * - 自动附加内存态访问令牌
 * - 遇到 401 先静默刷新一次会话再重放请求（只重试一次）
 * - 刷新失败由调用方按普通 401 处理
 */
export async function authFetch(
  input: string,
  init: RequestInit = {},
  allowRefresh = true,
): Promise<Response> {
  const headers = new Headers(init.headers || {})
  const token = getAccessToken()

  if (token) {
    headers.set('Authorization', `Bearer ${token}`)
  }

  const response = await fetch(input, {
    ...init,
    headers,
    credentials: 'include',
  })

  if (response.status === 401 && allowRefresh) {
    const refreshed = await refreshSession()

    if (refreshed) {
      return authFetch(input, init, false)
    }
  }

  return response
}
