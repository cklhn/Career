import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../app/http'
import PlanningPage from './PlanningPage.vue'

describe('新版规划生成与激活', () => {
  beforeEach(() => vi.restoreAllMocks())
  it('没有主目标时禁止生成', async () => {
    vi.spyOn(api, 'get').mockResolvedValue({ data: { data: { items: [] } } })
    const wrapper = mount(PlanningPage, { global: { stubs: { RouterLink: { template: '<a><slot /></a>' } } } }); await flushPromises()
    await wrapper.get('[data-test="generate"]').trigger('click')
    expect(wrapper.get('[role="alert"]').text()).toContain('主目标')
  })
  it('生成并确认激活规划', async () => {
    vi.spyOn(api, 'get').mockResolvedValue({ data: { data: { items: [{ goal_id: 1, is_primary: true }] } } })
    const post = vi.spyOn(api, 'post')
      .mockResolvedValueOnce({ data: { data: { run_status: 'COMPLETED', plan_id: 2, plan: { plan_content: { title: '软件工程师成长规划', summary: '逐步执行' }, milestones: [{ no: 1, title: '夯实能力', due_date: '2027-01-01' }] } } } })
      .mockResolvedValueOnce({ data: { data: { plan_status: 'ACTIVE' } } })
    const wrapper = mount(PlanningPage, { global: { stubs: { RouterLink: { template: '<a><slot /></a>' } } } }); await flushPromises()
    await wrapper.get('[data-test="generate"]').trigger('click'); await flushPromises()
    expect(wrapper.text()).toContain('软件工程师成长规划')
    await wrapper.get('[data-test="prepare-activate"]').trigger('click')
    await wrapper.get('[data-test="confirm-activate"]').trigger('click'); await flushPromises()
    expect(post).toHaveBeenLastCalledWith('/plans/2/activate', {}, expect.anything())
    expect(wrapper.text()).toContain('计划已激活')
  })
})
