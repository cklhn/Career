import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { api } from '../../app/http'
import OutcomeTrackerPage from './OutcomeTrackerPage.vue'

describe('去向跟踪', () => {
  it('创建记录并推进阶段', async () => {
    vi.spyOn(api, 'get').mockResolvedValueOnce({ data: { data: { items: [] } } }).mockResolvedValueOnce({ data: { data: { items: [{ track_id: 1, org_name: '演示科技', role_name: '后端工程师', current_stage: 'APPLIED' }] } } })
    vi.spyOn(api, 'post').mockResolvedValue({ data: { data: { track_id: 1 } } })
    vi.spyOn(api, 'patch').mockResolvedValue({ data: { data: { track_id: 1, current_stage: 'INTERVIEW' } } })
    const wrapper = mount(OutcomeTrackerPage); await flushPromises()
    await wrapper.get('input[placeholder="单位或院校"]').setValue('演示科技')
    await wrapper.get('input[placeholder="岗位或项目"]').setValue('后端工程师')
    await wrapper.get('form').trigger('submit'); await flushPromises()
    await wrapper.get('[data-test="advance-outcome"]').trigger('click'); await flushPromises()
    expect(wrapper.text()).toContain('INTERVIEW')
  })
})
