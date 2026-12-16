import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { api } from '../../app/http'
import CompetencyPage from './CompetencyPage.vue'

describe('简历证据与能力画像', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('在上传前校验文件类型和 10MB 限制', async () => {
    const wrapper = mount(CompetencyPage)
    await flushPromises()
    const input = wrapper.get('input[type="file"]')
    const txtInput = new File(['x'], 'resume.txt', { type: 'text/plain' })
    Object.defineProperty(input.element, 'files', { configurable: true, value: [txtInput] })
    await input.trigger('change')
    expect(wrapper.get('[role="alert"]').text()).toContain('PDF、DOCX 和 MD')

    const large = new File([new Uint8Array(10_485_761)], 'resume.pdf', { type: 'application/pdf' })
    Object.defineProperty(input.element, 'files', { configurable: true, value: [large] })
    await input.trigger('change')
    expect(wrapper.get('[role="alert"]').text()).toContain('10MB')
  })

  it('允许编辑解析草稿，确认后才创建证据并更新画像', async () => {
    vi.spyOn(api, 'post')
      .mockResolvedValueOnce({ data: { data: { document_id: 1, parsed_items: [{ item_id: 'evidence-1', competency_code: 'programming', description: 'Python 项目' }] } } })
      .mockResolvedValueOnce({ data: { data: { parse_status: 'CONFIRMED' } } })
      .mockResolvedValueOnce({ data: { data: { profile_id: 2, version_no: 2, dimension_scores: { professional_knowledge: { score: 60 } } } } })
    vi.spyOn(api, 'put').mockResolvedValue({ data: { data: { parse_status: 'PARSED' } } })
    const wrapper = mount(CompetencyPage)
    await flushPromises()
    const input = wrapper.get('input[type="file"]')
    Object.defineProperty(input.element, 'files', { value: [new File(['Python'], 'resume.md', { type: 'text/markdown' })] })
    await input.trigger('change')
    await flushPromises()
    expect(wrapper.get('[data-test="file-name"]').text()).toContain('6 B')
    expect(wrapper.get('[data-test="parse-progress"]').text()).toContain('100%')

    await wrapper.get('[data-test="candidate-description"]').setValue('独立完成 Python 项目')
    await wrapper.get('[data-test="confirm-evidence"]').trigger('click')
    await wrapper.get('[data-test="update-profile"]').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('画像版本 2')
    expect(wrapper.text()).toContain('证据 evidence-1')
  })
})
