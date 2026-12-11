import axios, { AxiosError, type AxiosRequestConfig } from 'axios'

const ACCESS_KEY = 'career.access_token'
const REFRESH_KEY = 'career.refresh_token'
const ROLE_KEY = 'career.role'
const PERMISSIONS_KEY = 'career.permissions'

export async function withSingleRefresh<T>(
  request: () => Promise<T>,
  retry: () => Promise<T>,
  refresh: () => Promise<void>,
  logout: () => void,
): Promise<T> {
  try {
    return await request()
  } catch (error) {
    if ((error as AxiosError).response?.status !== 401) throw error
    try {
      await refresh()
      return await retry()
    } catch (refreshError) {
      logout()
      throw refreshError
    }
  }
}

export const http = axios.create({ baseURL: '/api/v1', timeout: 120_000 })
export const api = axios.create({ baseURL: '/api', timeout: 120_000 })

for (const client of [http, api]) {
  client.interceptors.request.use((config) => {
    const token = localStorage.getItem(ACCESS_KEY)
    if (token) config.headers.Authorization = `Bearer ${token}`
    return config
  })
}

type RetryConfig = AxiosRequestConfig & { _careerRetried?: boolean }

interface TokenPair {
  access_token: string
  refresh_token: string
  role: string
  permissions: string[]
}

let refreshPromise: Promise<TokenPair> | null = null

function clearSession() {
  for (const key of [ACCESS_KEY, REFRESH_KEY, ROLE_KEY, PERMISSIONS_KEY]) {
    localStorage.removeItem(key)
  }
}

async function refreshSession(refreshToken: string): Promise<TokenPair> {
  if (!refreshPromise) {
    refreshPromise = axios
      .post('/api/auth/refresh', { refresh_token: refreshToken })
      .then((response) => response.data.data as TokenPair)
      .finally(() => { refreshPromise = null })
  }
  return refreshPromise
}

api.interceptors.response.use(undefined, async (error: AxiosError) => {
  const config = error.config as RetryConfig | undefined
  const refreshToken = localStorage.getItem(REFRESH_KEY)
  const isAuthRequest = config?.url?.startsWith('/auth/')
  if (error.response?.status !== 401 || !config || config._careerRetried || !refreshToken || isAuthRequest) {
    return Promise.reject(error)
  }
  config._careerRetried = true
  try {
    const tokens = await refreshSession(refreshToken)
    localStorage.setItem(ACCESS_KEY, tokens.access_token)
    localStorage.setItem(REFRESH_KEY, tokens.refresh_token)
    localStorage.setItem(ROLE_KEY, tokens.role)
    localStorage.setItem(PERMISSIONS_KEY, JSON.stringify(tokens.permissions))
    config.headers = { ...config.headers, Authorization: `Bearer ${tokens.access_token}` }
    return api.request(config)
  } catch (refreshError) {
    clearSession()
    return Promise.reject(refreshError)
  }
})

http.interceptors.response.use(undefined, async (error: AxiosError) => {
  const config = error.config as RetryConfig | undefined
  const refreshToken = localStorage.getItem(REFRESH_KEY)
  if (error.response?.status !== 401 || !config || config._careerRetried || !refreshToken) {
    return Promise.reject(error)
  }
  config._careerRetried = true
  try {
    const response = await axios.post('/api/v1/auth/refresh', { refresh_token: refreshToken })
    localStorage.setItem(ACCESS_KEY, response.data.access_token)
    localStorage.setItem(REFRESH_KEY, response.data.refresh_token)
    localStorage.setItem(ROLE_KEY, response.data.role)
    config.headers = { ...config.headers, Authorization: `Bearer ${response.data.access_token}` }
    return http.request(config)
  } catch (refreshError) {
    localStorage.removeItem(ACCESS_KEY)
    localStorage.removeItem(REFRESH_KEY)
    localStorage.removeItem(ROLE_KEY)
    return Promise.reject(refreshError)
  }
})
