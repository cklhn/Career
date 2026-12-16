<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { api } from '../../app/http'
import ProgressRing from '../../components/ProgressRing.vue'
import { weekStartInTimeZone } from './weekStart'

const report = ref<any>(null)
const reports = ref<any[]>([])
const generating = ref(false)
const fb = reactive({ action: 'ACCEPT', action_text: '' })
const fbSaved = ref('')
const alerts = ref<any[]>([])
const showAlerts = ref(false)

const hourRate = computed(() =>
  report.value?.estimated_hours
    ? Math.min(100, Math.round(report.value.actual_hours * 100 / report.value.estimated_hours))
    : 0,
)

async function load() {
  reports.value = (await api.get('/weekly-reports')).data.data.items
}

async function generate(force = false) {
  generating.value = true
  fbSaved.value = ''
  try {
    const body: Record<string, any> = { week_start: weekStartInTimeZone() }
    if (force) body.force = true
    report.value = (await api.post('/weekly-reports', body)).data.data
    await load()
  } finally {
    generating.value = false
  }
}

async function submitFeedback() {
  if (!report.value?.report_id) return
  fbSaved.value = ''
  const updated = (
    await api.post(`/weekly-reports/${report.value.report_id}/feedback`, {
      action: fb.action,
      action_text: fb.action_text || null,
    })
  ).data.data
  report.value = updated
  fbSaved.value = '你的周报反馈已保存'
}

async function loadAlerts() {
  showAlerts.value = !showAlerts.value
  if (showAlerts.value) {
    alerts.value = (await api.get('/events/alerts')).data.data.items || []
  }
}

async function resolveAlert(eventId: number) {
  const updated = (await api.patch(`/events/alerts/${eventId}`, { status: 'RESOLVED' })).data.data
  const item = alerts.value.find((a) => a.event_id === eventId)
  if (item) Object.assign(item, updated)
}

onMounted(load)
</script>

<template>
  <section class="wrap">
    <div class="heading">
      <div>
        <span>WEEKLY REVIEW</span>
        <h2>成长周报</h2>
        <p>成长周报与动态复盘：事实指标严格来自任务与打卡流水，AI 仅撰写复盘与调整建议，学生可采纳、修改或驳回。</p>
      </div>
      <div class="head-actions">
        <button type="button" class="secondary" @click="loadAlerts">{{ showAlerts ? '收起进度预警' : '进度停滞提醒' }}</button>
        <button data-test="generate-report" :disabled="generating" @click="generate(false)">{{ generating ? '生成复盘中…' : '生成本周复盘' }}</button>
        <button v-if="report" type="button" class="secondary" :disabled="generating" @click="generate(true)">重算新版本</button>
      </div>
    </div>

    <article v-if="showAlerts" class="alerts-card">
      <h3>进度滞后与停滞提醒</h3>
      <p v-if="!alerts.length" class="sub">当前暂无未处理预警，继续保持节奏！</p>
      <div v-for="a in alerts" :key="a.event_id" class="alert-row">
        <div>
          <strong>{{ a.title }}</strong> · <span class="pill">{{ a.status }}</span>
          <p class="sub">{{ a.content }}</p>
        </div>
        <button v-if="a.status === 'OPEN'" type="button" class="secondary" @click="resolveAlert(a.event_id)">标记已处理</button>
      </div>
    </article>

    <article v-if="report" class="report-card">
      <ProgressRing data-test="completion-ring" :value="report.completion_rate" label="任务完成率" />
      <div class="report-main">
        <div class="top-row">
          <h3>{{ report.week_start }}（版本 V{{ report.version_no || 1 }}）</h3>
          <span :class="['mode-pill', report.advice_mode === 'AI' ? 'ai' : 'rules']">
            {{ report.advice_mode === 'AI' ? 'DeepSeek AI 复盘建议' : '规则建议' }}
          </span>
        </div>
        <div class="metrics">
          <div><strong>{{ report.completed_count }} / {{ report.task_count }}</strong><span>完成任务</span></div>
          <div><strong>{{ report.actual_hours }} / {{ report.estimated_hours }} 小时</strong><span>投入时间</span></div>
        </div>
        <div class="hours">
          <div><span>工时达成</span><strong>{{ hourRate }}%</strong></div>
          <div class="track"><i :style="{ width: `${hourRate}%` }" /></div>
        </div>
        <p class="advice-text">{{ report.advice }}</p>
        <small>{{ report.advice_mode === 'AI' ? 'DeepSeek 复盘' : '规则建议' }} · {{ report.action || '待确认反馈' }}</small>

        <div class="fb-box">
          <select v-model="fb.action">
            <option value="ACCEPT">采纳建议（ACCEPT）</option>
            <option value="MODIFY">修改后采纳（MODIFY）</option>
            <option value="REJECT">暂不采纳/驳回（REJECT）</option>
          </select>
          <input v-model="fb.action_text" placeholder="可选：补充你的调整说明或驳回理由" />
          <button type="button" @click="submitFeedback">提交建议反馈</button>
          <span v-if="fbSaved" class="ok">{{ fbSaved }}</span>
        </div>
      </div>
    </article>

    <article v-if="reports.length" class="history">
      <h3>历史完成趋势</h3>
      <div v-for="item in reports" :key="item.report_id" class="history-row">
        <span>{{ item.week_start }}</span>
        <div class="track"><i data-test="history-bar" :style="{ '--value': item.completion_rate, width: `${Math.min(100, item.completion_rate)}%` }" /></div>
        <strong>{{ item.completion_rate }}%</strong>
      </div>
    </article>
  </section>
</template>

<style scoped>
.wrap { display: grid; gap: 1rem; }
.heading { display: flex; align-items: end; justify-content: space-between; gap: 1rem; flex-wrap: wrap; }
.head-actions { display: flex; gap: .5rem; flex-wrap: wrap; }
.heading span { color: #2563eb; font-size: .72rem; font-weight: 800; letter-spacing: .13em; }
.heading h2 { margin: .25rem 0; font-size: 36px; line-height: 1.25; }
.heading p, .sub { color: #64748b; }
.report-card { display: flex; align-items: center; gap: 2rem; padding: 1.5rem; background: white; }
.report-main { flex: 1; display: grid; gap: .6rem; }
.top-row { display: flex; justify-content: space-between; align-items: center; gap: .75rem; }
.mode-pill { padding: .2rem .65rem; border-radius: 999px; font-size: .8rem; font-weight: 700; }
.mode-pill.ai { background: #ccfbf1; color: #0f766e; }
.mode-pill.rules { background: #fef3c7; color: #92400e; }
.advice-text { white-space: pre-wrap; line-height: 1.65; color: #1e293b; }
.metrics { display: grid; grid-template-columns: repeat(2, 1fr); gap: .75rem; margin: .5rem 0; }
.metrics div { display: grid; padding: .9rem; border-radius: 10px; background: #eff6ff; }
.metrics strong { color: #1e3a8a; font-size: 1.25rem; }
.metrics span { color: #64748b; font-size: .82rem; }
.hours > div:first-child { display: flex; justify-content: space-between; }
.track { height: 12px; margin: .4rem 0 .6rem; overflow: hidden; border-radius: 999px; background: #e2e8f0; }
.track i { display: block; height: 100%; border-radius: inherit; background: linear-gradient(90deg, #2563eb, #60a5fa); }
.fb-box { display: grid; grid-template-columns: 180px 1fr auto; gap: .5rem; align-items: center; margin-top: .5rem; padding-top: .75rem; border-top: 1px solid #e2e8f0; }
.history, .alerts-card { padding: 1.5rem; background: white; }
.history-row { display: grid; grid-template-columns: 110px 1fr 52px; align-items: center; gap: .75rem; }
.history-row .track { margin: .55rem 0; }
.alert-row { display: flex; justify-content: space-between; align-items: center; gap: 1rem; padding: .75rem; background: #fffbeb; border-radius: 10px; margin-top: .6rem; }
.pill { padding: .15rem .5rem; border-radius: 999px; background: #fde68a; font-size: .78rem; }
.secondary { background: white; color: #334155; border: 1px solid #cbd5e1; box-shadow: none; }
.ok { color: #0f766e; font-weight: 700; }
@media (max-width: 760px) { .report-card { flex-direction: column; align-items: flex-start; } .fb-box { grid-template-columns: 1fr; } }
</style>
