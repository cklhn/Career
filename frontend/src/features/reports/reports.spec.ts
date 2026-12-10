import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../app/http'
import WeeklyReportsPage from './WeeklyReportsPage.vue'

describe('新版成长周报', () => {
  beforeEach(() => vi.restoreAllMocks())
  it('显示周指标和建议', async () => {
    vi.spyOn(api, 'get').mockResolvedValue({ data: { data: { items: [
      { report_id: 1, week_start: '2026-11-30', completion_rate: 25 },
      { report_id: 2, week_start: '2026-12-07', completion_rate: 50 },
    ] } } })
    vi.spyOn(api, 'post').mockResolvedValue({ data: { data: { report_id: 1, week_start: '2026-12-07', task_count: 2, completed_count: 1, completion_rate: 50, estimated_hours: 5, actual_hours: 3.5, advice: '继续保持', action: 'CONTINUE' } } })
    const wrapper = mount(WeeklyReportsPage); await flushPromises()
    await wrapper.get('[data-test="generate-report"]').trigger('click'); await flushPromises()
    expect(wrapper.text()).toContain('50%')
    expect(wrapper.text()).toContain('3.5 / 5 小时')
    expect(wrapper.text()).toContain('继续保持')
    expect(wrapper.get('[data-test="completion-ring"]').attributes('style')).toContain('--value: 50')
    expect(wrapper.findAll('[data-test="history-bar"]')).toHaveLength(2)
    expect(wrapper.findAll('[data-test="history-bar"]')[0].attributes('style')).toContain('--value: 25')
  })
})
