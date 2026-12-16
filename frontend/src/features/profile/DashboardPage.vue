<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'

import { api } from '../../app/http'
import ProgressRing from '../../components/ProgressRing.vue'

const goals = ref<any[]>([])
const tasks = ref<any[]>([])
const reports = ref<any[]>([])
const outcomes = ref<any[]>([])
const loading = ref(true)

const showCollab = ref(false)
const collabItems = ref<any[]>([])
const replies = reactive<Record<number, string>>({})
const replySaved = ref('')

const done = computed(() => tasks.value.filter((item) => item.status === 'DONE').length)
const doing = computed(() => tasks.value.filter((item) => item.status === 'DOING').length)
const pending = computed(() => tasks.value.length - done.value - doing.value)
const completionRate = computed(() => tasks.value.length ? Math.round(done.value * 100 / tasks.value.length) : 0)
const statusBars = computed(() => [
  { label: '已完成', value: done.value, color: '#2563eb' },
  { label: '进行中', value: doing.value, color: '#f59e0b' },
  { label: '待开始', value: pending.value, color: '#94a3b8' },
])

async function loadCollab() {
  showCollab.value = !showCollab.value
  if (showCollab.value) {
    collabItems.value = (await api.get('/collaboration')).data.data.items || []
  }
}

async function replyMentor(eventId: number, decision: 'ADOPT' | 'DEFER') {
  const text = (replies[eventId] || '').trim() || (decision === 'ADOPT' ? '收到，按导师建议执行' : '暂缓调整')
  await api.patch(`/mentor/engagements/${eventId}`, { reply: text, decision })
  replySaved.value = '已回复导师反馈'
  collabItems.value = (await api.get('/collaboration')).data.data.items || []
}

onMounted(async () => {
  const [goalResult, taskResult, reportResult, outcomeResult] = await Promise.all([
    api.get('/goals'), api.get('/tasks'), api.get('/weekly-reports'), api.get('/outcomes'),
  ])
  goals.value = goalResult.data.data.items
  tasks.value = taskResult.data.data.items
  reports.value = reportResult.data.data.items
  outcomes.value = outcomeResult.data.data.items
  loading.value = false
})
</script>

<template>
  <section>
    <div class="page-heading">
      <div><span class="eyebrow">CAREER DASHBOARD</span><h2>成长概览</h2><p>用数据查看目标、执行、导师反馈与求职/升学推进情况。</p></div>
      <button type="button" class="secondary" @click="loadCollab">{{ showCollab ? '收起导师协同' : '查看导师批注与约谈' }}</button>
    </div>
    <p v-if="loading">正在加载成长数据…</p>
    <template v-else>
      <div class="guide-grid">
        <RouterLink to="/profile" class="guide-card" data-test="guide-profile">
          <span class="guide-step">STEP 1 · 档案基础</span>
          <h3>完善档案</h3>
          <p>填写院系、专业、年级、GPA 与每周可用小时，夯实个性化规划依据。</p>
        </RouterLink>
        <RouterLink to="/assessments" class="guide-card" data-test="guide-assessments">
          <span class="guide-step">STEP 2 · 自我探索</span>
          <h3>完成测评</h3>
          <p>完成霍兰德职业兴趣、职业价值观与工作方式量表，生成倾向报告。</p>
        </RouterLink>
        <RouterLink to="/targets" class="guide-card" data-test="guide-targets">
          <span class="guide-step">STEP 3 · 路径决策</span>
          <h3>选择职业目标</h3>
          <p>检索并列比较 2–3 个就业岗位或升学项目，设定主目标并启动规划。</p>
        </RouterLink>
      </div>
      <div class="metric-grid">
        <article data-test="metric-goals"><span>职业目标</span><strong>{{ goals.length }}</strong><small>持续聚焦方向</small></article>
        <article><span>成长任务</span><strong>{{ tasks.length }}</strong><small>形成行动闭环</small></article>
        <article><span>成长周报</span><strong>{{ reports.length }}</strong><small>记录每周复盘</small></article>
        <article data-test="metric-outcomes"><span>去向记录</span><strong>{{ outcomes.length }}</strong><small>跟踪求职升学</small></article>
      </div>
      <div class="chart-grid">
        <article class="completion-card">
          <div><span class="eyebrow">任务执行</span><h3>本期任务完成度</h3><p data-test="task-summary">已完成 {{ done }} / {{ tasks.length }} 项任务</p></div>
          <ProgressRing data-test="completion-ring" :value="completionRate" label="任务完成率" />
        </article>
        <article class="status-card">
          <span class="eyebrow">状态分布</span><h3>任务推进结构</h3>
          <div v-for="item in statusBars" :key="item.label" class="bar-row">
            <div><span>{{ item.label }}</span><strong>{{ item.value }}</strong></div>
            <div class="bar-track"><i :style="{ width: `${tasks.length ? item.value * 100 / tasks.length : 0}%`, background: item.color }" /></div>
          </div>
        </article>
      </div>

      <article v-if="showCollab" class="collab-card">
        <h3>导师批注、约谈与帮扶记录</h3>
        <p v-if="replySaved" class="ok">{{ replySaved }}</p>
        <p v-if="!collabItems.length" class="sub">当前暂无导师批注或约谈记录。</p>
        <div v-for="item in collabItems" :key="item.event_id" class="collab-row">
          <div>
            <strong>[{{ item.action_code }}] {{ item.title || '导师建议' }}</strong>
            <p>{{ item.content }}</p>
            <p v-if="item.payload?.student_reply" class="ok">我的回复（{{ item.payload.student_decision }}）：{{ item.payload.student_reply }}</p>
          </div>
          <div class="reply-ops">
            <input v-model="replies[item.event_id]" placeholder="回复导师建议…" />
            <button type="button" @click="replyMentor(item.event_id, 'ADOPT')">采纳并回复</button>
            <button type="button" class="secondary" @click="replyMentor(item.event_id, 'DEFER')">暂缓</button>
          </div>
        </div>
      </article>
    </template>
  </section>
</template>

<style scoped>
.page-heading { display: flex; justify-content: space-between; align-items: end; gap: 1rem; margin-bottom: 1.25rem; flex-wrap: wrap; }
.page-heading h2 { margin: .25rem 0; font-size: 36px; line-height: 1.25; }
.guide-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 1rem; margin-bottom: 1rem; }
.guide-card {
  display: grid;
  gap: .35rem;
  padding: 1.25rem;
  background: white;
  border: 1px solid #dbe4f0;
  border-left: 4px solid #1d4ed8;
  border-radius: 14px;
  box-shadow: 0 10px 24px rgba(30, 58, 138, .06);
  text-decoration: none;
  color: inherit;
  transition: transform .15s ease, box-shadow .15s ease;
}
.guide-card:hover { transform: translateY(-2px); box-shadow: 0 14px 28px rgba(30, 58, 138, .12); }
.guide-step { color: #0d9488; font-size: .75rem; font-weight: 800; letter-spacing: .08em; }
.guide-card h3 { margin: 0; font-size: 1.15rem; color: #172554; }
.guide-card p { margin: 0; font-size: .9rem; color: #64748b; line-height: 1.5; }
.page-heading p, article p, .sub { color: #64748b; }
.eyebrow { color: #2563eb; font-size: .72rem; font-weight: 800; letter-spacing: .13em; }
.metric-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 1rem; }
.metric-grid article { display: grid; gap: .25rem; padding: 1.25rem; background: white; }
.metric-grid article > span, .metric-grid small { color: #64748b; }
.metric-grid strong { color: #172554; font-size: 2rem; }
.chart-grid { display: grid; grid-template-columns: 1.15fr .85fr; gap: 1rem; margin-top: 1rem; }
.completion-card, .status-card, .collab-card { padding: 1.5rem; background: white; }
.collab-card { margin-top: 1rem; display: grid; gap: .75rem; }
.collab-row { padding: .9rem; background: #f8fafc; border-radius: 10px; display: grid; gap: .6rem; }
.reply-ops { display: grid; grid-template-columns: 1fr auto auto; gap: .5rem; }
.completion-card { display: flex; align-items: center; justify-content: space-between; gap: 1.5rem; }
h3 { margin: .35rem 0 .65rem; }
.bar-row { margin-top: 1rem; }
.bar-row > div:first-child { display: flex; justify-content: space-between; margin-bottom: .4rem; }
.bar-track { height: 12px; overflow: hidden; border-radius: 999px; background: #e2e8f0; }
.bar-track i { display: block; min-width: 2px; height: 100%; border-radius: inherit; }
.secondary { background: white; color: #334155; border: 1px solid #cbd5e1; box-shadow: none; }
.ok { color: #0f766e; font-weight: 700; }
@media (max-width: 900px) { .guide-grid { grid-template-columns: 1fr; } .metric-grid { grid-template-columns: repeat(2, 1fr); } .chart-grid { grid-template-columns: 1fr; } }
@media (max-width: 560px) { .metric-grid { grid-template-columns: 1fr; } .completion-card { align-items: flex-start; flex-direction: column; } .reply-ops { grid-template-columns: 1fr; } }
</style>
