<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'

import { api } from '../../app/http'
import EChartBox from '../../components/EChartBox.vue'

const props = defineProps<{ recordId: string }>()
const report = ref<Record<string, any> | null>(null)
const fb = reactive({ feedback_action: 'ACCEPT', student_feedback: '' })
const fbSaved = ref('')

const chartOption = computed(() => {
  const scores = report.value?.dimension_scores || {}
  const keys = Object.keys(scores)
  const values = keys.map((k) => Number(scores[k]))
  return {
    tooltip: { trigger: 'axis' },
    grid: { left: 90, right: 24, top: 20, bottom: 28 },
    xAxis: { type: 'value', max: 100 },
    yAxis: { type: 'category', data: keys },
    series: [{ type: 'bar', data: values, itemStyle: { color: '#0d9488', borderRadius: [0, 6, 6, 0] } }],
  }
})

async function submitFeedback() {
  fbSaved.value = ''
  if (!fb.student_feedback.trim()) return
  await api.post(`/assessments/${props.recordId}/feedback`, {
    feedback_action: fb.feedback_action,
    student_feedback: fb.student_feedback.trim(),
  })
  fbSaved.value = '你的自我修订反馈已保存'
}

onMounted(async () => {
  report.value = (await api.get(`/assessments/${props.recordId}/report`)).data.data
  if (report.value?.student_feedback) fb.student_feedback = report.value.student_feedback
  if (report.value?.feedback_action) fb.feedback_action = report.value.feedback_action
})
</script>

<template>
  <section v-if="report" class="report-wrap">
    <h2>测评报告</h2>
    <p class="meta">数据日期 {{ report.data_date }} · 版本 {{ report.scale_version }} · 优势倾向：{{ (report.top_dimensions || []).join('、') }}</p>
    <div data-test="interest-chart" class="chart">
      <h3>维度结果分布</h3>
      <EChartBox :option="chartOption" height="260px" />
      <div class="scores">
        <p v-for="(score, name) in report.dimension_scores" :key="name">{{ name }}：{{ score }}</p>
      </div>
    </div>
    <p class="disclaimer">{{ report.disclaimer }}</p>
    <article class="feedback">
      <h3>学生自我核对与反馈</h3>
      <p class="meta">测评结果仅供探索参考，如与你的真实体验不符，请留下反馈记录或转导师讨论。</p>
      <label>结果态度
        <select v-model="fb.feedback_action">
          <option value="ACCEPT">基本符合我的情况（认可）</option>
          <option value="DISPUTE">存在差异，需结合经历复核（有异议）</option>
        </select>
      </label>
      <label>自我修订说明<textarea v-model="fb.student_feedback" placeholder="例如：我在项目实践中发现自己更偏向工程实现…" /></label>
      <div><button type="button" @click="submitFeedback">提交反馈</button><span v-if="fbSaved" class="ok">{{ fbSaved }}</span></div>
    </article>
  </section>
</template>

<style scoped>
.report-wrap { display: grid; gap: 1rem; }
.meta, .disclaimer { color: #64748b; }
.chart { padding: 1.25rem; border-left: 4px solid #0d9488; background: white; border-radius: 12px; }
.scores { display: flex; flex-wrap: wrap; gap: 1rem; margin-top: .75rem; font-weight: 600; }
.feedback { padding: 1.25rem; background: white; display: grid; gap: .75rem; }
label { display: grid; gap: .4rem; }
.ok { margin-left: 1rem; color: #0f766e; font-weight: 700; }
</style>
