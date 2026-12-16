<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'

import { api } from '../../app/http'

const props = defineProps<{ scaleId: string }>()
interface Item { id: string; dimension: string; prompt: string; reverse?: boolean }
const name = ref('')
const description = ref('')
const items = ref<Item[]>([])
const answers = reactive<Record<string, number>>({})
const confirming = ref(false)
const submitted = ref(false)
const cooldownMessage = ref('')
const latestReportId = ref<number | null>(null)
const recordId = ref<number | null>(null)
const progress = computed(() => `${Object.keys(answers).length} / ${items.value.length}`)

const dimNames: Record<string, string> = {
  R: 'R · 实践操作',
  I: 'I · 探索研究',
  A: 'A · 艺术创造',
  S: 'S · 社会助人',
  E: 'E · 组织影响',
  C: 'C · 规范条理',
}

const scoreLabels: Record<number, string> = {
  1: '1 非常不符合',
  2: '2 不太符合',
  3: '3 一般/中立',
  4: '4 比较符合',
  5: '5 非常符合',
}

async function load() {
  cooldownMessage.value = ''
  const scale = await api.get(`/scales/${props.scaleId}`)
  name.value = scale.data.data.name
  description.value = scale.data.data.description || ''
  try {
    const draft = await api.post('/assessments', { scale_dict_id: Number(props.scaleId) })
    items.value = scale.data.data.questions
    recordId.value = draft.data.data.record_id
    Object.assign(answers, draft.data.data.answers)
  } catch (err: any) {
    items.value = []
    if (err?.response?.status === 409) {
      cooldownMessage.value =
        err?.response?.data?.message || '该量表需间隔 90 天才可重测，当前仍在冷却期内。'
      try {
        const hist = (await api.get('/assessments')).data.data || []
        const latest = hist.find(
          (r: any) =>
            Number(r.scale_dict_id) === Number(props.scaleId) && r.record_status === 'SUBMITTED',
        )
        latestReportId.value = latest?.record_id ?? null
      } catch {
        latestReportId.value = null
      }
    } else {
      cooldownMessage.value = err?.response?.data?.message || '无法启动测评，请稍后重试。'
    }
  }
}
async function answer(id: string, value: number) {
  answers[id] = value
  await api.put(`/assessments/${recordId.value}/answers`, { answers: { ...answers } })
}
async function submit() {
  await api.post(`/assessments/${recordId.value}/submit`, {}, { headers: { 'Idempotency-Key': crypto.randomUUID() } })
  confirming.value = false
  submitted.value = true
}
onMounted(load)
</script>

<template>
  <section>
    <h2>{{ name }}</h2>
    <p v-if="description" class="desc">{{ description }}</p>
    <article v-if="cooldownMessage" role="alert" class="cooldown-box" data-test="cooldown-alert">
      <strong>重测冷却提示</strong>
      <p>{{ cooldownMessage }}</p>
      <div class="cooldown-links">
        <RouterLink v-if="latestReportId" :to="`/assessment-reports/${latestReportId}`">查看最近一次测评报告 →</RouterLink>
        <RouterLink to="/assessments">返回职业测评中心</RouterLink>
      </div>
    </article>
    <template v-else>
    <p aria-live="polite" class="progress">作答进度 {{ progress }}（1 = 非常不符合，5 = 非常符合，每选一题自动保存草稿）</p>
    <article v-for="(item, idx) in items" :key="item.id" class="q-card">
      <div class="q-head">
        <span class="q-no">第 {{ idx + 1 }} 题</span>
        <span class="dim-badge">{{ dimNames[item.dimension] || item.dimension }}</span>
      </div>
      <p class="q-text">{{ item.prompt }}</p>
      <div class="opts">
        <button
          v-for="score in 5"
          :key="score"
          type="button"
          :class="['opt-btn', { selected: answers[item.id] === score }]"
          :data-test="`answer-${item.id}-${score}`"
          :aria-pressed="answers[item.id] === score"
          @click="answer(item.id, score)"
        >{{ scoreLabels[score] }}</button>
      </div>
    </article>
    <div class="foot">
      <button type="button" :disabled="Object.keys(answers).length !== items.length" @click="confirming = true">提交测评并生成报告</button>
    </div>
    <div v-if="confirming" role="dialog" class="dialog">
      <p>提交后将冻结本次计分、生成深度报告，并自动同步至目标对照与 DeepSeek 规划引擎，确认提交吗？</p>
      <button type="button" @click="submit">确认提交</button>
      <button type="button" class="secondary" @click="confirming = false">返回检查</button>
    </div>
    <div v-if="submitted" class="done-box">
      <p>提交成功！测评结果已纳入你的生涯画像。</p>
      <RouterLink v-if="recordId" :to="`/assessment-reports/${recordId}`">立即查看测评报告 →</RouterLink>
    </div>
    </template>
  </section>
</template>

<style scoped>
.desc { color: #334155; margin: .25rem 0 .75rem; }
.progress { color: #475569; margin-bottom: 1rem; font-weight: 600; }
.q-card { padding: 1.1rem 1.25rem; margin-bottom: .75rem; background: white; border-radius: 12px; }
.q-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: .4rem; }
.q-no { font-weight: 700; color: #1e3a8a; font-size: .88rem; }
.dim-badge { padding: .15rem .55rem; background: #f0fdfa; color: #0f766e; border-radius: 999px; font-size: .8rem; font-weight: 700; }
.q-text { margin: .25rem 0 .75rem; color: #0f172a; line-height: 1.6; }
.opts { display: flex; gap: .5rem; flex-wrap: wrap; }
.opt-btn { padding: .45rem .85rem; background: #f1f5f9; color: #334155; box-shadow: none; font-size: .88rem; }
.opt-btn.selected { background: #0d9488; color: white; }
.foot { margin-top: 1.25rem; }
.dialog { margin-top: 1rem; padding: 1.25rem; background: #fffbeb; border: 1px solid #f59e0b; border-radius: 12px; display: flex; gap: .75rem; align-items: center; flex-wrap: wrap; }
.secondary { background: #e2e8f0; color: #334155; box-shadow: none; }
.done-box { margin-top: 1rem; padding: 1rem; background: #ecfdf5; border-radius: 10px; font-weight: 700; color: #0f766e; }
.cooldown-box { margin-top: 1rem; padding: 1.5rem; background: #fffbeb; border: 1px solid #f59e0b; border-radius: 12px; color: #92400e; display: grid; gap: .6rem; }
.cooldown-links { display: flex; gap: 1.25rem; flex-wrap: wrap; }
.cooldown-links a { color: #1d4ed8; font-weight: 700; }
</style>
