import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory } from 'vue-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { api, withSingleRefresh } from '../../app/http'
import { createCareerRouter } from '../../app/router'
import { useSessionStore } from '../../app/session'
import LoginPage from './LoginPage.vue'

describe('登录与会话', () => {
  beforeEach(() => {
    localStorage.clear()
    setActivePinia(createPinia())
    vi.restoreAllMocks()
  })

  it('提交账号密码并保存会话', async () => {
    const post = vi.spyOn(api, 'post').mockResolvedValue({
      data: { data: {
          access_token: 'access-1',
          refresh_token: 'refresh-1',
          role: 'student',
          permissions: ['PROFILE_SELF_READ'],
        },
      },
    })
    const router = createCareerRouter(createMemoryHistory(), createPinia())
    const wrapper = mount(LoginPage, { global: { plugins: [router] } })

    await wrapper.get('[data-test="identifier"]').setValue('20260001')
    await wrapper.get('[data-test="password"]').setValue('Career!2026')
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(post).toHaveBeenCalledWith('/auth/login', {
      identifier: '20260001',
      password: 'Career!2026',
    })
    expect(localStorage.getItem('career.access_token')).toBe('access-1')
  })

  it('只显示通用登录错误，不泄露账号状态', async () => {
    vi.spyOn(api, 'post').mockRejectedValue(new Error('locked_until=2026-11-04'))
    const pinia = createPinia()
    const router = createCareerRouter(createMemoryHistory(), pinia)
    const wrapper = mount(LoginPage, { global: { plugins: [pinia, router] } })

    await wrapper.get('[data-test="identifier"]').setValue('bad')
    await wrapper.get('[data-test="password"]').setValue('bad')
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(wrapper.get('[role="alert"]').text()).toBe('登录失败，请检查账号或密码')
    expect(wrapper.text()).not.toContain('locked_until')
  })

  it('401 时只刷新一次并重试原请求', async () => {
    const request = vi.fn().mockRejectedValueOnce({ response: { status: 401 } })
    const retry = vi.fn().mockResolvedValue('ok')
    const refresh = vi.fn().mockResolvedValue(undefined)
    const logout = vi.fn()

    await expect(withSingleRefresh(request, retry, refresh, logout)).resolves.toBe('ok')

    expect(refresh).toHaveBeenCalledTimes(1)
    expect(retry).toHaveBeenCalledTimes(1)
    expect(logout).not.toHaveBeenCalled()
  })

  it('学生不能打开管理员路由，退出后清空会话', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    const session = useSessionStore(pinia)
    session.applyTokens({
      access_token: 'a', refresh_token: 'r', role: 'student', permissions: [],
    })
    const router = createCareerRouter(createMemoryHistory(), pinia)

    await router.push('/admin')
    await router.isReady()
    expect(router.currentRoute.value.name).toBe('forbidden')

    vi.spyOn(api, 'post').mockResolvedValue({ data: { data: null } })
    await session.logout()
    expect(session.accessToken).toBeNull()
    expect(localStorage.getItem('career.access_token')).toBeNull()
  })

  it('令牌轮换后退出使用 localStorage 中的最新刷新令牌', async () => {
    const session = useSessionStore()
    session.applyTokens({ access_token: 'a1', refresh_token: 'old-refresh', role: 'student', permissions: [] })
    localStorage.setItem('career.refresh_token', 'latest-refresh')
    const post = vi.spyOn(api, 'post').mockResolvedValue({ data: { data: null } })

    await session.logout()

    expect(post).toHaveBeenCalledWith('/auth/logout', { refresh_token: 'latest-refresh' })
  })

  it('支持在登录页切换至学生/导师注册并自动保存会话', async () => {
    const post = vi.spyOn(api, 'post').mockResolvedValue({
      data: {
        data: {
          access_token: 'reg-access-1',
          refresh_token: 'reg-refresh-1',
          role: 'student',
          permissions: ['PROFILE_SELF_READ'],
        },
      },
    })
    const pinia = createPinia()
    const router = createCareerRouter(createMemoryHistory(), pinia)
    const wrapper = mount(LoginPage, { global: { plugins: [pinia, router] } })

    await wrapper.get('[data-test="tab-register"]').trigger('click')
    await wrapper.get('[data-test="reg-identifier"]').setValue('20269999')
    await wrapper.get('[data-test="reg-name"]').setValue('测试同学')
    await wrapper.get('[data-test="reg-password"]').setValue('Career!2026')
    await wrapper.get('[data-test="reg-confirm"]').setValue('Career!2026')
    await wrapper.get('[data-test="reg-verify"]').setValue('2005-01-01')
    await wrapper.get('[data-test="register-form"]').trigger('submit')
    await flushPromises()

    expect(post).toHaveBeenCalledWith('/auth/register', expect.objectContaining({
      role: 'student',
      identifier: '20269999',
      real_name: '测试同学',
    }))
    expect(localStorage.getItem('career.access_token')).toBe('reg-access-1')
  })

  it('校验登录账号最长 32 位与密码最少 8 位', async () => {
    const pinia = createPinia()
    const router = createCareerRouter(createMemoryHistory(), pinia)
    const wrapper = mount(LoginPage, { global: { plugins: [pinia, router] } })

    const idInput = wrapper.get('[data-test="identifier"]')
    await idInput.setValue('a'.repeat(33))
    await idInput.trigger('blur')
    expect((idInput.element as HTMLInputElement).checkValidity()).toBe(false)
    expect(wrapper.get('[data-test="identifier-error"]').text()).toContain('32')

    const pwdInput = wrapper.get('[data-test="password"]')
    await pwdInput.setValue('1234567')
    await pwdInput.trigger('blur')
    expect((pwdInput.element as HTMLInputElement).checkValidity()).toBe(false)
    expect(wrapper.get('[data-test="password-error"]').text()).toContain('8')
  })
})
