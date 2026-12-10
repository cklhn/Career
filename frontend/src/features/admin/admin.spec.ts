import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { api } from '../../app/http'
import AdminOverviewPage from './AdminOverviewPage.vue'

describe('新版管理中心', () => {
  it('显示统计并查看脱敏导出', async () => {
    vi.spyOn(api, 'get').mockResolvedValueOnce({ data: { data: { students: 1, active_goals: 2, active_plans: 1, open_tasks: 3, outcomes: 1 } } }).mockResolvedValueOnce({ data: { data: { items: [{ student_id: 1001, student_no: '****0001', real_name: '演**', major_code: 'SE' }] } } })
    const wrapper = mount(AdminOverviewPage); await flushPromises()
    expect(wrapper.text()).toContain('有效目标')
    expect(wrapper.findAll('[data-test="admin-bar"]')).toHaveLength(5)
    expect(wrapper.get('[data-test="bar-open_tasks"]').attributes('style')).toContain('--value: 100')
    await wrapper.get('[data-test="export-students"]').trigger('click'); await flushPromises()
    expect(wrapper.text()).toContain('****0001')
  })
})
