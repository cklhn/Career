<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'

import { api } from '../../app/http'

const props = defineProps<{ scaleId: string }>()
interface Item { id: string; dimension: string; prompt: string }
const name = ref('')
const items = ref<Item[]>([])
const answers = reactive<Record<string, number>>({})
const confirming = ref(false)
const submitted = ref(false)
const recordId = ref<number | null>(null)
const progress = computed(() => `${Object.keys(answers).length} / ${items.value.length}`)

async function load() {
  const [scale, draft] = await Promise.all([
    api.get(`/scales/${props.scaleId}`),
    api.post('/assessments', { scale_dict_id: Number(props.scaleId) }),
  ])
  name.value = scale.data.data.name
  items.value = scale.data.data.questions
  recordId.value = draft.data.data.record_id
  Object.assign(answers, draft.data.data.answers)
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
    <p aria-live="polite" class="progress">作答进度 {{ progress }}（1 = 非常不符合，5 = 非常符合，自动保存草稿）</p>
    <article v-for="item in items" :key="item.id" class="q-card">
      <p><strong>[{{ item.dimension }}]</strong> {{ item.prompt }}</p>
      <div class="opts">
        <button
          v-for="score in 5"
          :key="score"
          type="button"
          :class="['opt-btn', { selected: answers[item.id] === score }]"
          :data-test="`answer-${item.id}-${score}`"
          :aria-pressed="answers[item.id] === score"
          @click="answer(item.id, score)"
        >{{ score }}</button>
      </div>
    </article>
    <div class="foot">
      <button type="button" :disabled="Object.keys(answers).length !== items.length" @click="confirming = true">提交测评</button>
    </div>
    <div v-if="confirming" role="dialog" class="dialog">
      <p>提交后将冻结本次计分并生成测评报告，确认提交吗？</p>
      <button type="button" @click="submit">确认提交</button>
      <button type="button" class="secondary" @click="confirming = false">返回检查</button>
    </div>
    <div v-if="submitted" class="done-box">
      <p>提交成功</p>
      <RouterLink v-if="recordId" :to="`/assessment-reports/${recordId}`">立即查看测评报告 →</RouterLink>
    </div>
  </section>
</template>

<style scoped>
.progress { color: #475569; margin-bottom: 1rem; }
.q-card { padding: 1rem 1.25rem; margin-bottom: .75rem; background: white; }
.opts { display: flex; gap: .5rem; margin-top: .75rem; }
.opt-btn { min-width: 48px; background: #f1f5f9; color: #334155; box-shadow: none; }
.opt-btn.selected { background: #0d9488; color: white; }
.foot { margin-top: 1.25rem; }
.dialog { margin-top: 1rem; padding: 1.25rem; background: #fffbeb; border: 1px solid #f59e0b; border-radius: 12px; display: flex; gap: .75rem; align-items: center; }
.secondary { background: #e2e8f0; color: #334155; box-shadow: none; }
.done-box { margin-top: 1rem; padding: 1rem; background: #ecfdf5; border-radius: 10px; font-weight: 700; color: #0f766e; }
</style>
