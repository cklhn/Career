import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../app/http'
import TaskBoardPage from './TaskBoardPage.vue'

describe('新版成长任务与打卡', () => {
  beforeEach(() => vi.restoreAllMocks())
  it('支持状态转换和打卡', async () => {
    vi.spyOn(api, 'get').mockResolvedValue({ data: { data: { items: [{ task_id: 1, task_title: '编程练习', status: 'TODO', due_date: '2027-01-01', estimated_hours: 2 }] } } })
    vi.spyOn(api, 'patch').mockResolvedValue({ data: { data: { task_id: 1, status: 'DOING' } } })
    const post = vi.spyOn(api, 'post').mockResolvedValue({ data: { data: { checkin_id: 1 } } })
    const wrapper = mount(TaskBoardPage); await flushPromises()
    await wrapper.get('[data-test="start"]').trigger('click')
    await wrapper.get('[data-test="open-checkin"]').trigger('click')
    await wrapper.get('[data-test="content"]').setValue('完成练习')
    await wrapper.get('[data-test="submit-checkin"]').trigger('click'); await flushPromises()
    expect(post).toHaveBeenCalledOnce()
    expect(wrapper.text()).toContain('打卡成功')
  })
})
