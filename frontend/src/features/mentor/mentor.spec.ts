import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { api } from '../../app/http'
import MentorStudentsPage from './MentorStudentsPage.vue'

describe('新版导师工作台', () => {
  it('查看授权学生并记录批注与约谈', async () => {
    vi.spyOn(api, 'get').mockResolvedValueOnce({ data: { data: { items: [{ student_id: 1001, access_scopes: ['PLAN_READ'] }] } } }).mockResolvedValueOnce({ data: { data: { student_id: 1001, plans: [{ plan_id: 2, version_no: '1.0', plan_status: 'ACTIVE' }], task_summary: { done: 1, total: 3 } } } })
    const post = vi.spyOn(api, 'post').mockResolvedValue({ data: { data: {} } })
    const wrapper = mount(MentorStudentsPage); await flushPromises()
    await wrapper.get('[data-test="student-1001"]').trigger('click'); await flushPromises()
    await wrapper.get('[data-test="comment"]').setValue('建议继续加强项目实践')
    await wrapper.get('[data-test="submit-comment"]').trigger('click'); await flushPromises()
    await wrapper.get('[data-test="submit-appointment"]').trigger('click'); await flushPromises()
    expect(post).toHaveBeenCalledTimes(2)
    expect(wrapper.text()).toContain('约谈已记录')
  })
})
