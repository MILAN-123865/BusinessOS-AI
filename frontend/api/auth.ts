import { api, API_BASE_URL } from '../services/axios'
import { LoginResponse, User } from '../types/auth'

export const loginApi = async (username: string, password: string): Promise<LoginResponse> => {
  try {
    const params = new URLSearchParams()
    params.append('username', username)
    params.append('password', password)

    const response = await api.post<LoginResponse>('/auth/login', params, {
      headers: {
        'Content-Type': 'application/x-www-form-urlencoded',
      },
    })
    if (response.data && response.data.access_token) {
      return response.data
    }
    throw new Error('Authentication failed: Missing access token in response.')
  } catch (err: any) {
    if (err.response?.data?.detail) {
      throw new Error(err.response.data.detail)
    }
    if (err.response?.status === 401) {
      throw new Error('Invalid email or password.')
    }
    if (err.message && !err.response) {
      throw new Error('Unable to connect to backend server. Please verify the API is running at ' + API_BASE_URL)
    }
    throw err
  }
}

export const getMeApi = async (): Promise<User> => {
  const response = await api.get<{ success: boolean; data: User }>('/users/me')
  return response.data.data
}

export const refreshTokenApi = async (
  refreshToken: string
): Promise<{ access_token: string; refresh_token?: string }> => {
  // Use fetch or a separate axios instance without interceptors to avoid infinite loops
  const response = await fetch(`${API_BASE_URL}/auth/refresh`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ refresh_token: refreshToken }),
  })

  if (!response.ok) {
    throw new Error('Refresh token failed')
  }

  return response.json()
}

export const forgotPasswordApi = async (
  email: string
): Promise<{ success: boolean; message: string; dev_reset_url?: string | null }> => {
  const response = await api.post<{ success: boolean; message: string; dev_reset_url?: string | null }>(
    '/auth/forgot-password',
    { email }
  )
  return response.data
}

export const resetPasswordApi = async (
  token: string,
  newPassword: string
): Promise<{ success: boolean; message: string }> => {
  const response = await api.post<{ success: boolean; message: string }>(
    '/auth/reset-password',
    { token, new_password: newPassword }
  )
  return response.data
}

export const logoutApi = async (
  refreshToken?: string | null,
  accessToken?: string | null
): Promise<void> => {
  await fetch(`${API_BASE_URL}/auth/logout`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
    },
    body: JSON.stringify({ refresh_token: refreshToken ?? null }),
  })
}
