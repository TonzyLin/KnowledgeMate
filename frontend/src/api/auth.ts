import request from '../utils/request'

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
export async function login(data: AuthRequest): Promise<TokenResponse> {
  const result = await request.post<TokenResponse>(
    '/auth/login',
    data,
  )

  return result as unknown as TokenResponse
}

// 用户退出登录
export function logout() {
  localStorage.removeItem('access_token')
}