import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'

import { api } from '../../app/http'
import DashboardPage from './DashboardPage.vue'

describe('学生成长概览图表', () => {
  it('根据真实任务状态计算完成率并展示四类指标', async () => {
    vi.spyOn(api, 'get').mockImplementation(async (url) => {
      const data: Record<string, unknown> = {
        '/goals': { items: [{ goal_id: 1 }, { goal_id: 2 }], total: 2 },
        '/tasks': {
          items: [
            { task_id: 1, status: 'DONE' },
            { task_id: 2, status: 'DONE' },
            { task_id: 3, status: 'DOING' },
            { task_id: 4, status: 'TODO' },
          ],
          total: 4,
        },
        '/weekly-reports': { items: [{ report_id: 1 }], total: 1 },
        '/outcomes': { items: [{ track_id: 1 }], total: 1 },
      }
      return { data: { data: data[url] } }
    })

    const wrapper = mount(DashboardPage, { global: { stubs: { RouterLink: { template: '<a><slot /></a>' } } } })
    await flushPromises()

    expect(wrapper.get('[data-test="guide-profile"]').text()).toContain('完善档案')
    expect(wrapper.get('[data-test="guide-assessments"]').text()).toContain('完成测评')
    expect(wrapper.get('[data-test="guide-targets"]').text()).toContain('选择职业目标')

    expect(wrapper.get('[data-test="completion-ring"]').attributes('style')).toContain('--value: 50')
    expect(wrapper.get('[data-test="task-summary"]').text()).toContain('2 / 4')
    expect(wrapper.get('[data-test="metric-goals"]').text()).toContain('2')
    expect(wrapper.get('[data-test="metric-outcomes"]').text()).toContain('1')
  })
})
