<script setup lang="ts">
import { computed, getCurrentInstance, onMounted, reactive, ref } from 'vue'

import { api } from '../../app/http'
import EChartBox from '../../components/EChartBox.vue'

const props = defineProps<{ recordId: string }>()
const report = ref<Record<string, any> | null>(null)
const fb = reactive({ feedback_action: 'ACCEPT', student_feedback: '' })
const fbSaved = ref('')

const instance = getCurrentInstance()
function go(path: string) {
  const router = instance?.appContext.config.globalProperties.$router
  if (router) router.push(path)
  else window.location.assign(path)
}

const chartOption = computed(() => {
  const scores = report.value?.dimension_scores || {}
  const keys = Object.keys(scores)
  const values = keys.map((k) => Number(scores[k]))
  return {
    tooltip: { trigger: 'axis' },
    grid: { left: 100, right: 24, top: 20, bottom: 28 },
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
  fbSaved.value = '你的自我修订反馈已保存（后续 DeepSeek 规划与对话也会参考你的自我反馈）'
}

onMounted(async () => {
  report.value = (await api.get(`/assessments/${props.recordId}/report`)).data.data
  if (report.value?.student_feedback) fb.student_feedback = report.value.student_feedback
  if (report.value?.feedback_action) fb.feedback_action = report.value.feedback_action
})
</script>

<template>
  <section v-if="report" class="report-wrap">
    <div class="head">
      <div>
        <h2>{{ report.scale_name || '测评报告' }}</h2>
        <p class="meta">数据日期 {{ report.data_date }} · 版本 {{ report.scale_version }} · 优势倾向：{{ (report.top_dimensions || []).join('、') }}</p>
      </div>
      <div class="next-ops">
        <button type="button" @click="go('/targets')">前往目标库对照适配度 →</button>
        <button type="button" class="secondary" @click="go('/planning')">结合测评生成 DeepSeek 规划</button>
      </div>
    </div>

    <div v-if="report.planning_impact_summary" class="impact-banner">
      <strong>✓ 已接入生涯规划与目标对照</strong>
      <p>{{ report.planning_impact_summary }}</p>
    </div>

    <div data-test="interest-chart" class="chart">
      <h3>维度结果分布</h3>
      <EChartBox :option="chartOption" height="260px" />
      <div class="scores">
        <p v-for="(score, name) in report.dimension_scores" :key="name">{{ name }}：{{ score }}</p>
      </div>
    </div>

    <article v-if="report.dimension_interpretations?.length" class="panel">
      <h3>各维度深度解读</h3>
      <div class="interp-grid">
        <div v-for="item in report.dimension_interpretations" :key="item.dimension" class="interp-card">
          <div class="interp-head">
            <strong>{{ item.label }}</strong>
            <span class="band">{{ item.band }} · {{ item.score }} 分</span>
          </div>
          <p class="interp-text">{{ item.summary }}</p>
        </div>
      </div>
    </article>

    <article v-if="report.career_directions?.length" class="panel">
      <h3>推荐探索方向（结合优势维度）</h3>
      <ul class="dir-list">
        <li v-for="(dir, idx) in report.career_directions" :key="idx">{{ dir }}</li>
      </ul>
    </article>

    <p class="disclaimer">{{ report.disclaimer }}</p>

    <article class="feedback">
      <h3>学生自我核对与反馈</h3>
      <p class="meta">测评结果仅供探索参考，如与你的真实体验不符，请留下反馈记录，DeepSeek 智能体会在规划中优先尊重你的真实体验。</p>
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
.head { display: flex; justify-content: space-between; align-items: end; gap: 1rem; flex-wrap: wrap; }
.next-ops { display: flex; gap: .5rem; flex-wrap: wrap; }
.secondary { background: white; color: #334155; border: 1px solid #cbd5e1; box-shadow: none; }
.impact-banner { padding: 1rem 1.25rem; background: #ecfdf5; border: 1px solid #a7f3d0; border-radius: 12px; color: #065f46; }
.impact-banner p { margin: .35rem 0 0; font-size: .92rem; }
.meta, .disclaimer { color: #64748b; }
.chart, .panel, .feedback { padding: 1.25rem; background: white; border-radius: 12px; display: grid; gap: .75rem; }
.chart { border-left: 4px solid #0d9488; }
.scores { display: flex; flex-wrap: wrap; gap: 1rem; margin-top: .5rem; font-weight: 600; }
.interp-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: .75rem; }
.interp-card { padding: .85rem 1rem; background: #f8fafc; border-radius: 10px; }
.interp-head { display: flex; justify-content: space-between; align-items: center; gap: .5rem; margin-bottom: .35rem; }
.band { padding: .1rem .5rem; background: #e0f2fe; color: #0369a1; border-radius: 999px; font-size: .78rem; font-weight: 700; }
.interp-text { margin: 0; font-size: .9rem; color: #334155; line-height: 1.55; }
.dir-list { margin: 0; padding-left: 1.25rem; display: grid; gap: .4rem; color: #1e293b; }
label { display: grid; gap: .4rem; }
.ok { margin-left: 1rem; color: #0f766e; font-weight: 700; }
</style>
