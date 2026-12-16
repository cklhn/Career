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

  it('就业中心管理员显示统计大屏、岗位目录并查看脱敏导出', async () => {
    vi.spyOn(api, 'get').mockImplementation(async (url) => {
      if (url === '/admin/dashboard') return { data: { data: { students: 1, active_goals: 2, active_plans: 1, open_tasks: 3, outcomes: 1 } } }
      if (url === '/targets') return { data: { data: { items: [{ target_id: 3001, target_type: 'POSITION', target_code: 'software-engineer', target_name: '软件开发工程师', status: 'PUBLISHED' }] } } }
      if (url === '/admin/export/students') return { data: { data: { items: [{ student_id: 1001, student_no: '****0001', real_name: '演**', major_code: 'SE' }] } } }
      return { data: { data: { items: [] } } }
    })
    const wrapper = mount(AdminOverviewPage)
    await flushPromises()
    expect(wrapper.find('[data-test="employment-tabs"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('有效目标')
    expect(wrapper.get('[data-test="position-catalog"]').text()).toContain('岗位目录')
    expect(wrapper.get('[data-test="position-catalog"]').text()).toContain('software-engineer')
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
    vi.spyOn(api, 'get').mockImplementation(async (url) => {
      if (url === '/admin/scales') {
        return {
          data: {
            data: {
              items: [
                { scale_dict_id: 2001, code: 'demo-riasec', name: '职业兴趣探索（霍兰德 RIASEC）', kind: 'interest', version: '1.0', item_count: 36, status: 'ACTIVE', questions: [] },
              ],
            },
          },
        }
      }
      if (url === '/targets') return { data: { data: { items: [] } } }
      if (url === '/audit-events') {
        return {
          data: { data: [{ event_id: 1, action_code: 'LOGIN_SUCCESS', module_code: 'M1', result: 'SUCCESS', biz_type: 'sys_user', biz_id: 1001, created_at: '2026-12-16T00:00:00Z' }] },
          headers: { 'x-total-count': '25' },
        }
      }
      return { data: { data: [] } }
    })
    const wrapper = mount(AdminOverviewPage, { global: { plugins: [pinia] } })
    await flushPromises()
    expect(wrapper.find('[data-test="system-admin-tabs"]').exists()).toBe(true)
    expect(wrapper.get('[data-test="scale-versions"]').text()).toContain('量表版本')
    expect(wrapper.get('[data-test="scale-versions"]').text()).toContain('demo-riasec@1.0')
    expect(wrapper.text()).toContain('测评套卷管理')
    expect(wrapper.text()).toContain('用户与账号管理')
    expect(wrapper.text()).toContain('安全审计日志')
    expect(wrapper.text()).toContain('职业兴趣探索（霍兰德 RIASEC）')

    await wrapper.get('[data-test="tab-audit"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-test="audit-action-filter"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="audit-next"]').attributes('disabled')).toBeUndefined()
  })
})
