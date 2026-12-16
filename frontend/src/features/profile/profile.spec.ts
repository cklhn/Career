import { flushPromises, mount } from '@vue/test-utils'
import { AxiosError } from 'axios'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { api } from '../../app/http'
import PrivacyPage from './PrivacyPage.vue'
import ProfilePage from './ProfilePage.vue'

const profile = {
  student_id: 1001,
  student_no: '20260001',
  cohort_year: 2026,
  college_code: 'CS',
  major_code: 'SE',
  grade_level: '大二',
  degree_level: 'BACHELOR',
  gpa_value: 3.5,
  gpa_scale: 4,
  available_hours: 10,
  constraints: { preferred_cities: ['上海'] },
  experiences: [],
  skills: [{ name: 'Python', level: 3 }],
  career_preference: { industries: ['软件与信息服务'] },
  self_reflection: '持续提升工程能力',
  contact_visibility: 'MASKED',
  consent_status: 'GRANTED',
  profile_completeness: 75,
  content_version: 3,
  preference_version: '1.0',
  updated_at: '2026-12-08T08:00:00Z',
}

describe('新版学生档案与隐私设置', () => {
  beforeEach(() => vi.restoreAllMocks())

  it('加载新版字段、展示完整度和内容版本并反馈保存成功', async () => {
    vi.spyOn(api, 'get').mockResolvedValue({ data: { data: profile } })
    const put = vi.spyOn(api, 'put').mockResolvedValue({
      data: { data: { ...profile, available_hours: 8, content_version: 4 } },
    })
    const wrapper = mount(ProfilePage)
    await flushPromises()

    expect(wrapper.text()).toContain('档案完整度 75%')
    expect(wrapper.text()).toContain('版本 3')
    expect(wrapper.get('[data-test="major-code"]').element).toHaveProperty('value', 'SE')

    await wrapper.get('[data-test="hours"]').setValue('8')
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(put).toHaveBeenCalledWith(
      '/students/me/profile',
      expect.objectContaining({ major_code: 'SE', available_hours: 8 }),
    )
    expect(wrapper.get('[role="status"]').text()).toContain('已保存')
    expect(wrapper.text()).toContain('版本 4')
  })

  it('隐私页解释最小授权并保存授权和联系方式可见性', async () => {
    vi.spyOn(api, 'get').mockResolvedValue({ data: { data: profile } })
    const put = vi.spyOn(api, 'put').mockResolvedValue({
      data: { data: { ...profile, consent_status: 'REVOKED', contact_visibility: 'PRIVATE' } },
    })
    const wrapper = mount(PrivacyPage)
    await flushPromises()

    expect(wrapper.text()).toContain('最小必要范围')
    await wrapper.get('[data-test="consent-status"]').setValue('REVOKED')
    await wrapper.get('[data-test="contact-visibility"]').setValue('PRIVATE')
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(put).toHaveBeenCalledWith('/students/me/profile', {
      consent_status: 'REVOKED',
      contact_visibility: 'PRIVATE',
    })
    expect(wrapper.get('[role="status"]').text()).toContain('隐私设置已保存')
  })

  it('无权限时显示明确状态且不展示表单', async () => {
    const error = new AxiosError('forbidden')
    error.response = { status: 403 } as never
    vi.spyOn(api, 'get').mockRejectedValue(error)
    const wrapper = mount(PrivacyPage)
    await flushPromises()

    expect(wrapper.get('[role="alert"]').text()).toContain('无权访问')
    expect(wrapper.find('form').exists()).toBe(false)
  })

  it('校验院系长度、入学年份范围和每周 1–40 小时边界', async () => {
    vi.spyOn(api, 'get').mockResolvedValue({ data: { data: profile } })
    const put = vi.spyOn(api, 'put').mockResolvedValue({ data: { data: profile } })
    const wrapper = mount(ProfilePage)
    await flushPromises()

    await wrapper.get('[data-test="major-code"]').setValue('B'.repeat(51))
    await wrapper.get('form').trigger('submit')
    expect(wrapper.get('[role="alert"]').text()).toContain('50')

    await wrapper.get('[data-test="major-code"]').setValue('SE')
    await wrapper.get('[data-test="hours"]').setValue('41')
    await wrapper.get('form').trigger('submit')
    expect(wrapper.get('[role="alert"]').text()).toContain('1–40')
    expect(put).not.toHaveBeenCalled()
  })

  it('导师授权展开后默认 7 天后 23:59 并支持失焦回显导师姓名', async () => {
    vi.spyOn(api, 'get').mockImplementation(async (url) => {
      if (url === '/students/me/profile') return { data: { data: profile } }
      if (url === '/mentor-relations') return { data: { data: [] } }
      if (url === '/mentor-relations/lookup') return { data: { data: { mentor_id: 1002, identifier: 'T20260001', real_name: '演示导师' } } }
      return { data: { data: {} } }
    })
    const wrapper = mount(PrivacyPage)
    await flushPromises()

    await wrapper.get('[data-test="load-grants"]').trigger('click')
    await flushPromises()
    const validInput = wrapper.get('[data-test="valid-to"]')
    expect(validInput.attributes('type')).toBe('datetime-local')
    expect((validInput.element as HTMLInputElement).value).toMatch(/T23:59$/)

    await wrapper.get('[data-test="mentor-identifier"]').trigger('blur')
    await flushPromises()
    expect(wrapper.get('[data-test="mentor-name"]').text()).toContain('演示导师')
  })
})
