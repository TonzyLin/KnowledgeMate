import request from '../utils/request'
import { logoutSession, setAccessToken } from '../utils/authSession'

export interface AuthRequest {
  username: string
  password: string
}

export interface TokenResponse {
  access_token: string
  token_type: string
  expires_in: number
}

export interface RegisterResponse {
  user_id: string
  username: string
  is_active: boolean
  authenticated: boolean
}

// 用户注册
export async function register(
  data: AuthRequest,
): Promise<RegisterResponse> {
  const result = await request.post<RegisterResponse>(
    '/auth/register',
    data,
  )

  return result as unknown as RegisterResponse
}

// 用户登录
// 访问令牌只写入内存；刷新令牌由后端通过 httpOnly Cookie 下发
export async function login(data: AuthRequest): Promise<TokenResponse> {
  const result = await request.post<TokenResponse>(
    '/auth/login',
    data,
  )

  const response = result as unknown as TokenResponse

  setAccessToken(response.access_token)

  return response
}

// 用户退出登录：撤销服务端刷新令牌并清理内存态
export async function logout(): Promise<void> {
  await logoutSession()
}