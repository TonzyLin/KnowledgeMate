/**
 * API 根路径：优先读环境变量，缺省回退到同源相对路径。
 *
 * 使用相对路径是认证方案的前提——刷新令牌通过 httpOnly Cookie 下发，
 * 只有同源请求（Vite proxy / Nginx 反代）浏览器才会携带它。
 */
export const API_BASE_URL: string =
  (import.meta.env.VITE_API_BASE_URL as string | undefined) || '/api/v1'
