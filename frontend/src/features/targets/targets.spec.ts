import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { api } from '../../app/http'
import TargetExplorerPage from './TargetExplorerPage.vue'

const targets = [
  { target_id: 1, target_name: '软件开发工程师', category: '技术', source_name: '教学演示岗位数据', verified_at: '2026-11-03' },
  { target_id: 2, target_name: '数据分析师', category: '数据', source_name: '教学演示岗位数据', verified_at: '2026-11-03' },
  { target_id: 3, target_name: '算法工程师', category: '技术', source_name: '教学演示岗位数据', verified_at: '2026-11-03' },
]

describe('职业目标探索与比较', () => {
  beforeEach(() => vi.restoreAllMocks())

  it('限制选择 2–3 个岗位并分开显示偏好与能力差距', async () => {
    vi.spyOn(api, 'get')
      .mockResolvedValueOnce({ data: { data: { items: targets } } })
      .mockResolvedValueOnce({ data: { data: [{
        ...targets[0], requirements: [{ code: 'programming', status: 'UNKNOWN', source: '教学演示岗位数据' }],
      }] } })
    const wrapper = mount(TargetExplorerPage)
    await flushPromises()

    await wrapper.get('[data-test="select-1"]').setValue(true)
    expect(wrapper.get('[data-test="compare"]').attributes('disabled')).toBeDefined()
    await wrapper.get('[data-test="select-2"]').setValue(true)
    await wrapper.get('[data-test="compare"]').trigger('click')
    await flushPromises()

    expect(wrapper.get('[data-test="preference-section"]').text()).toContain('目标要求')
    expect(wrapper.get('[data-test="ability-section"]').text()).toContain('证据不足，待核验')
    expect(wrapper.text()).toContain('教学演示岗位数据')
  })

  it('可从比较结果建立带截止日期和每周投入的主目标', async () => {
    vi.spyOn(api, 'get')
      .mockResolvedValueOnce({ data: { data: { items: targets } } })
      .mockResolvedValueOnce({ data: { data: targets } })
    const post = vi.spyOn(api, 'post').mockResolvedValue({ data: { data: { goal_id: 1, is_primary: true } } })
    const wrapper = mount(TargetExplorerPage)
    await flushPromises()
    await wrapper.get('[data-test="select-1"]').setValue(true)
    await wrapper.get('[data-test="select-2"]').setValue(true)
    await wrapper.get('[data-test="compare"]').trigger('click')
    await flushPromises()

    await wrapper.get('[data-test="goal-target"]').setValue('1')
    await wrapper.get('[data-test="goal-deadline"]').setValue('2027-06-30')
    await wrapper.get('[data-test="goal-hours"]').setValue('8')
    await wrapper.get('.goal-form').trigger('submit')
    await flushPromises()

    expect(post).toHaveBeenLastCalledWith('/goals', {
      target_id: 1, target_date: '2027-06-30', weekly_hours: 8, constraints: null, is_primary: true,
    })
    expect(wrapper.text()).toContain('主目标已保存')
  })

  it('无匹配搜索结果时显示空状态提示', async () => {
    vi.spyOn(api, 'get').mockResolvedValue({ data: { data: { items: [] } } })
    const wrapper = mount(TargetExplorerPage)
    await flushPromises()
    expect(wrapper.get('[data-test="empty-targets"]').text()).toContain('未找到匹配')
  })
})
