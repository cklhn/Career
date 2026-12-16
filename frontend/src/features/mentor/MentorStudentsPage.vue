<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { api } from '../../app/http'

const students = ref<any[]>([])
const detail = ref<any>(null)
const error = ref('')
const comment = ref('')
const topic = ref('规划复盘')
const appointmentNote = ref('')
const saved = ref('')
const ticketForm = reactive({ title: '', measures: '', severity: 'MEDIUM' })
const closeNotes = reactive<Record<number, string>>({})

function formatActive(iso?: string | null): string {
  if (!iso) return '暂无活跃记录'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return String(iso).slice(0, 16)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

onMounted(async () => {
  students.value = (await api.get('/mentor/students')).data.data.items
})

async function select(id: number) {
  error.value = ''
  saved.value = ''
  try {
    detail.value = (await api.get(`/mentor/students/${id}`)).data.data
  } catch {
    detail.value = null
    error.value = '导师授权已过期、撤销或范围不足'
  }
}

async function submit() {
  const plan = detail.value.plans[0]
  await api.post(`/mentor/plans/${plan.plan_id}/comments`, {
    student_id: detail.value.student_id,
    content: comment.value,
  })
  comment.value = ''
  saved.value = '批注已提交'
}

async function appoint() {
  await api.post(`/mentor/students/${detail.value.student_id}/appointments`, {
    scheduled_at: new Date().toISOString(),
    topic: topic.value,
    note: appointmentNote.value || null,
  })
  appointmentNote.value = ''
  saved.value = '约谈已记录'
}

async function createTicket() {
  if (!ticketForm.title.trim() || !ticketForm.measures.trim()) return
  await api.post(`/mentor/students/${detail.value.student_id}/tickets`, {
    title: ticketForm.title.trim(),
    measures: ticketForm.measures.trim(),
    severity: ticketForm.severity,
  })
  ticketForm.title = ''
  ticketForm.measures = ''
  saved.value = '重点帮扶工单已创建'
  await select(detail.value.student_id)
}

async function closeTicket(eventId: number) {
  const note = (closeNotes[eventId] || '').trim()
  if (!note) { error.value = '关闭帮扶工单前必须填写处置结论'; return }
  error.value = ''
  await api.patch(`/mentor/engagements/${eventId}`, { status: 'CLOSED', result_note: note })
  saved.value = '帮扶工单已关闭'
  await select(detail.value.student_id)
}
</script>

<template>
  <section class="wrap">
    <h3>授权学生（仅展示有效且未撤回授权的学生）</h3>
    <div class="student-list">
      <button
        v-for="student in students"
        :key="student.student_id"
        class="student-card"
        :data-test="`student-${student.student_id}`"
        @click="select(student.student_id)"
      >
        <strong class="stu-name">{{ student.real_name || `学生 #${student.student_id}` }}</strong>
        <span class="stu-meta">学号：{{ student.student_no || `****${String(student.student_id).slice(-4)}` }}</span>
        <span class="stu-meta">最近活跃：{{ formatActive(student.last_active_at) }}</span>
        <span class="stu-meta">学生 #{{ student.student_id }} · {{ (student.access_scopes || []).join('、') }}</span>
      </button>
      <p v-if="!students.length" class="sub">暂无学生授权。</p>
    </div>

    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="saved" class="ok">{{ saved }}</p>

    <article v-if="detail" class="detail">
      <div class="grid2">
        <div class="box">
          <h4>授权摘要与任务进展</h4>
          <p v-if="detail.profile_summary" class="sub">
            学号 {{ detail.profile_summary.student_no }} · {{ detail.profile_summary.college_code }}/{{ detail.profile_summary.major_code }} · {{ detail.profile_summary.grade_level }} · 档案完整度 {{ detail.profile_summary.profile_completeness }}%
          </p>
          <p>任务完成 {{ detail.task_summary.done }} / {{ detail.task_summary.total }}（延期 {{ detail.task_summary.delayed || 0 }}）</p>
          <div v-if="detail.competency_summary">
            <strong>能力画像 V{{ detail.competency_summary.version_no }}（覆盖率 {{ detail.competency_summary.coverage_rate }}%）</strong>
          </div>
        </div>
        <div class="box">
          <h4>规划方案版本</h4>
          <div v-for="plan in detail.plans" :key="plan.plan_id" class="plan-row">
            版本 {{ plan.version_no }} · {{ plan.plan_status }} · {{ plan.plan_content?.title }}
          </div>
          <p v-if="!detail.plans.length" class="sub">该学生尚未生成规划方案。</p>
        </div>
      </div>

      <div class="grid2">
        <div class="box">
          <h4>提交规划批注（不直接修改学生计划）</h4>
          <template v-if="detail.plans.length">
            <textarea v-model="comment" data-test="comment" placeholder="针对学生规划方案提出建议或优化方向" />
            <button data-test="submit-comment" @click="submit">提交批注</button>
          </template>
          <p v-else class="sub">暂无可批注的规划方案。</p>
        </div>

        <div class="box">
          <h4>登记辅导约谈记录</h4>
          <input v-model="topic" data-test="appointment-topic" placeholder="约谈议题" />
          <textarea v-model="appointmentNote" placeholder="记录学生陈述、导师建议与后续动作" />
          <button data-test="submit-appointment" @click="appoint">记录约谈</button>
        </div>
      </div>

      <div class="box">
        <h4>重点关注学生帮扶工单</h4>
        <div class="ticket-form">
          <input v-model="ticketForm.title" placeholder="工单标题，如：秋招投递滞后帮扶" />
          <select v-model="ticketForm.severity"><option value="LOW">低</option><option value="MEDIUM">中</option><option value="HIGH">高</option></select>
          <input v-model="ticketForm.measures" placeholder="帮扶措施与复查安排" />
          <button type="button" @click="createTicket">创建帮扶工单</button>
        </div>
      </div>

      <div v-if="detail.engagements?.length" class="box">
        <h4>历史协同与帮扶流水</h4>
        <div v-for="ev in detail.engagements" :key="ev.event_id" class="eng-row">
          <div>
            <strong>[{{ ev.action_code }}] {{ ev.title || '协同记录' }}</strong> · 状态：{{ ev.status }}
            <p>{{ ev.content }}</p>
            <p v-if="ev.payload?.student_reply" class="ok">学生回复（{{ ev.payload.student_decision }}）：{{ ev.payload.student_reply }}</p>
            <p v-if="ev.payload?.result_note" class="sub">结案结论：{{ ev.payload.result_note }}</p>
          </div>
          <div v-if="ev.action_code === 'HELP_TICKET' && ev.status !== 'CLOSED'" class="close-row">
            <input v-model="closeNotes[ev.event_id]" placeholder="填写处置结论后关闭" />
            <button type="button" @click="closeTicket(ev.event_id)">关闭工单</button>
          </div>
        </div>
      </div>
    </article>
  </section>
</template>

<style scoped>
.wrap { display: grid; gap: 1rem; }
.student-list { display: flex; flex-wrap: wrap; gap: .75rem; }
.student-card { display: grid; gap: .2rem; text-align: left; padding: .9rem 1.15rem; min-width: 240px; }
.stu-name { font-size: 1.05rem; color: white; }
.stu-meta { font-size: .84rem; font-weight: 400; color: #dbeafe; }
.sub { color: #64748b; }
.ok { color: #0f766e; font-weight: 700; }
[role="alert"] { color: #b91c1c; font-weight: 700; }
.detail { padding: 1.5rem; background: white; display: grid; gap: 1rem; }
.grid2 { display: grid; grid-template-columns: repeat(2, 1fr); gap: 1rem; }
.box { padding: 1rem; background: #f8fafc; border-radius: 10px; display: grid; gap: .6rem; }
.plan-row, .eng-row { padding: .6rem; background: white; border: 1px solid #e2e8f0; border-radius: 8px; }
.ticket-form { display: grid; grid-template-columns: 1fr 100px 1.4fr auto; gap: .5rem; }
.close-row { display: flex; gap: .5rem; margin-top: .5rem; }
@media (max-width: 820px) { .grid2, .ticket-form { grid-template-columns: 1fr; } }
</style>
