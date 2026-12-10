import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../app/http'
import { useSessionStore } from '../../app/session'
import AdminOverviewPage from './AdminOverviewPage.vue'

describe('新版管理中心（就业中心与系统管理员职责隔离）', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.restoreAllMocks()
  })

  it('就业中心管理员显示统计大屏并查看脱敏导出', async () => {
    vi.spyOn(api, 'get')
      .mockResolvedValueOnce({ data: { data: { students: 1, active_goals: 2, active_plans: 1, open_tasks: 3, outcomes: 1 } } })
      .mockResolvedValueOnce({ data: { data: { items: [{ student_id: 1001, student_no: '****0001', real_name: '演**', major_code: 'SE' }] } } })
    const wrapper = mount(AdminOverviewPage)
    await flushPromises()
    expect(wrapper.find('[data-test="employment-tabs"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('有效目标')
    expect(wrapper.findAll('[data-test="admin-bar"]')).toHaveLength(5)
    expect(wrapper.get('[data-test="bar-open_tasks"]').attributes('style')).toContain('--value: 100')
    await wrapper.get('[data-test="export-students"]').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('****0001')
  })

  it('系统管理员默认进入测评套卷管理并展示系统治理标签', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    useSessionStore(pinia).applyTokens({
      access_token: 't',
      refresh_token: 'r',
      role: 'system_admin',
      permissions: ['SYSTEM_CONFIG_MANAGE', 'AUDIT_READ'],
    })
    vi.spyOn(api, 'get').mockResolvedValueOnce({
      data: {
        data: {
          items: [
            { scale_dict_id: 2001, code: 'INTEREST', name: '职业兴趣探索（霍兰德 RIASEC）', kind: 'interest', version: '1.0', item_count: 36, status: 'ACTIVE', questions: [] },
          ],
        },
      },
    })
    const wrapper = mount(AdminOverviewPage, { global: { plugins: [pinia] } })
    await flushPromises()
    expect(wrapper.find('[data-test="system-admin-tabs"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('测评套卷管理')
    expect(wrapper.text()).toContain('用户与账号管理')
    expect(wrapper.text()).toContain('安全审计日志')
    expect(wrapper.text()).toContain('职业兴趣探索（霍兰德 RIASEC）')
  })
})
