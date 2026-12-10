import { defineStore } from 'pinia'

import { api } from './http'

export type UserRole = 'student' | 'mentor' | 'counselor' | 'employment_admin' | 'system_admin' | 'admin'
export interface TokenPair {
  access_token: string
  refresh_token: string
  role: UserRole
  permissions: string[]
}

interface Result<T> { code: number | string; message: string; data: T; trace_id: string }

const ACCESS_KEY = 'career.access_token'
const REFRESH_KEY = 'career.refresh_token'
const ROLE_KEY = 'career.role'
const PERMISSIONS_KEY = 'career.permissions'

export const useSessionStore = defineStore('session', {
  state: () => ({
    accessToken: localStorage.getItem(ACCESS_KEY) as string | null,
    refreshToken: localStorage.getItem(REFRESH_KEY) as string | null,
    role: localStorage.getItem(ROLE_KEY) as UserRole | null,
    permissions: JSON.parse(localStorage.getItem(PERMISSIONS_KEY) ?? '[]') as string[],
  }),
  getters: {
    authenticated: (state) => Boolean(state.accessToken),
  },
  actions: {
    applyTokens(tokens: TokenPair) {
      this.accessToken = tokens.access_token
      this.refreshToken = tokens.refresh_token
      this.role = tokens.role
      localStorage.setItem(ACCESS_KEY, tokens.access_token)
      localStorage.setItem(REFRESH_KEY, tokens.refresh_token)
      localStorage.setItem(ROLE_KEY, tokens.role)
      this.permissions = tokens.permissions
      localStorage.setItem(PERMISSIONS_KEY, JSON.stringify(tokens.permissions))
    },
    async login(identifier: string, password: string) {
      const response = await api.post<Result<TokenPair>>('/auth/login', { identifier, password })
      this.applyTokens(response.data.data)
    },
    async register(payload: {
      role: 'student' | 'mentor'
      identifier: string
      real_name: string
      password: string
      verification_value: string
      college_code?: string
      major_code?: string
      grade_level?: string
      department?: string
    }) {
      const response = await api.post<Result<TokenPair>>('/auth/register', payload)
      this.applyTokens(response.data.data)
    },
    async logout() {
      const token = localStorage.getItem(REFRESH_KEY) ?? this.refreshToken
      try {
        if (token) await api.post('/auth/logout', { refresh_token: token })
      } finally {
        this.clear()
      }
    },
    clear() {
      this.accessToken = null
      this.refreshToken = null
      this.role = null
      this.permissions = []
      localStorage.removeItem(ACCESS_KEY)
      localStorage.removeItem(REFRESH_KEY)
      localStorage.removeItem(ROLE_KEY)
      localStorage.removeItem(PERMISSIONS_KEY)
    },
  },
})
