<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { api } from '../../app/http'

const goals = ref<any[]>([])
const run = ref<any>(null)
const error = ref('')
const generating = ref(false)
const confirming = ref(false)
const activated = ref(false)

const editing = ref(false)
const editForm = reactive({ title: '', summary: '' })
const editSaved = ref('')

const showChat = ref(false)
const chatMessages = ref<any[]>([])
const chatRunUuid = ref<string | null>(null)
const chatInput = ref('')
const chatSending = ref(false)

async function loadGoals() {
  goals.value = (await api.get('/goals')).data.data.items
}

async function generate() {
  const primary = goals.value.find((item) => item.is_primary)
  if (!primary) { error.value = '请先设置主目标'; return }
  error.value = ''
  activated.value = false
  generating.value = true
  try {
    run.value = (await api.post('/agent-runs', { goal_id: primary.goal_id })).data.data
    if (run.value?.plan?.plan_content) {
      editForm.title = run.value.plan.plan_content.title || ''
      editForm.summary = run.value.plan.plan_content.summary || ''
    }
  } catch (err: any) {
    error.value =
      err?.response?.data?.message ||
      (err?.code === 'ECONNABORTED'
        ? 'AI 模型响应时间较长已超过前端等待上限，可先前往「规划版本与重规划」查看是否已生成，或稍后重试'
        : '规划生成失败，请稍后重试')
  } finally {
    generating.value = false
  }
}

async function saveDraftEdit() {
  editSaved.value = ''
  if (!run.value?.plan_id) return
  const updated = (
    await api.patch(`/plans/${run.value.plan_id}/draft`, {
      title: editForm.title,
      summary: editForm.summary,
    })
  ).data.data
  run.value.plan = updated
  editing.value = false
  editSaved.value = '草稿修改已保存，确认无误后可点击激活'
}

function prepareActivation() { confirming.value = true }

async function activate() {
  await api.post(`/plans/${run.value.plan_id}/activate`, {}, { headers: { 'Idempotency-Key': crypto.randomUUID() } })
  confirming.value = false
  activated.value = true
}

async function openChat() {
  showChat.value = !showChat.value
  if (showChat.value && !chatMessages.value.length) {
    const res = (await api.get('/agent/chat')).data.data
    chatRunUuid.value = res.run_uuid
    chatMessages.value = res.messages || []
  }
}

async function sendChat() {
  if (!chatInput.value.trim() || chatSending.value) return
  const text = chatInput.value.trim()
  chatInput.value = ''
  chatSending.value = true
  try {
    const res = (await api.post('/agent/chat', { message: text, run_uuid: chatRunUuid.value })).data.data
    chatRunUuid.value = res.run_uuid
    chatMessages.value = res.messages || []
  } finally {
    chatSending.value = false
  }
}

onMounted(loadGoals)
</script>

<template>
  <section class="wrap">
    <div class="head">
      <div>
        <span class="eyebrow">DEEPSEEK AI AGENT</span>
        <h2>智能规划</h2>
        <p class="sub">系统基于主目标、能力证据、知识检索和每周可用时间生成可编辑草案；激活前绝不会写入正式任务。</p>
      </div>
      <div class="head-actions">
        <RouterLink class="link-btn" to="/plans/history">规划版本与重规划</RouterLink>
        <button type="button" class="secondary" data-test="toggle-chat" @click="openChat">{{ showChat ? '收起 AI 咨询' : 'AI 生涯对话助手' }}</button>
        <button data-test="generate" :disabled="generating" @click="generate">{{ generating ? 'DeepSeek 智能体规划中…' : '生成规划草稿' }}</button>
      </div>
    </div>

    <p v-if="error" role="alert">{{ error }}</p>

    <article v-if="showChat" class="chat-box">
      <h3>DeepSeek 生涯规划智能体对话</h3>
      <p class="sub">可围绕目标取舍、能力差距、备考与实习时间冲突进行多轮咨询，系统自动关联你的档案与知识库依据。</p>
      <div class="chat-log">
        <div v-for="(msg, i) in chatMessages" :key="i" :class="['msg', msg.role]">
          <strong>{{ msg.role === 'user' ? '我' : `AI 助手（${msg.model_name || 'DeepSeek'}）` }}</strong>
          <p class="pre">{{ msg.content }}</p>
          <small v-if="msg.refs?.length" class="sub">引用来源：{{ msg.refs.map((r: any) => r.title).join('；') }}</small>
        </div>
        <p v-if="!chatMessages.length" class="sub">还没有对话记录，试试提问：“我每周只有 8 小时，如何平衡项目实践和面试准备？”</p>
      </div>
      <form class="chat-input" @submit.prevent="sendChat">
        <input v-model="chatInput" placeholder="输入你的生涯规划问题…" :disabled="chatSending" />
        <button type="submit" :disabled="chatSending">{{ chatSending ? '思考中…' : '发送' }}</button>
      </form>
    </article>

    <p v-if="run" class="status-line">
      {{ run.run_status === 'COMPLETED' ? '规划草稿已生成' : run.run_status }}
      <span v-if="run.latency_ms" class="sub"> · 耗时 {{ run.latency_ms }} ms</span>
      <span v-if="run.token_usage?.total" class="sub"> · Token {{ run.token_usage.total }}</span>
    </p>

    <article v-if="run?.messages?.length" class="steps-card">
      <h4>智能体状态机执行轨迹</h4>
      <div class="steps-row">
        <span v-for="(s, idx) in run.messages" :key="idx" class="step-chip">{{ s.step }}：{{ s.detail }}</span>
      </div>
    </article>

    <article v-if="run?.plan" class="plan">
      <div class="plan-top">
        <strong :class="['badge', run.generation_mode === 'AGENT' ? 'ai' : 'rules']">
          {{ run.generation_mode === 'AGENT' ? `DeepSeek AI 生成 · ${run.model_name || 'DeepSeek-V4-Flash-0731-W8A8'}` : '规则生成 · 稳定可复现' }}
        </strong>
        <button type="button" class="secondary" @click="editing = !editing">{{ editing ? '取消编辑' : '编辑规划草稿' }}</button>
      </div>
      <p v-if="run.fallback_reason && run.generation_mode !== 'AGENT'" class="sub">降级说明：{{ run.fallback_reason }}</p>

      <div v-if="editing" class="edit-box">
        <label>规划标题<input v-model="editForm.title" /></label>
        <label>规划策略摘要<textarea v-model="editForm.summary" /></label>
        <button type="button" @click="saveDraftEdit">保存草稿修改</button>
      </div>
      <template v-else>
        <h3>{{ run.plan.plan_content.title }}</h3>
        <p>{{ run.plan.plan_content.summary }}</p>
      </template>
      <p v-if="editSaved" class="ok">{{ editSaved }}</p>

      <h4>阶段里程碑</h4>
      <div class="grid">
        <div v-for="milestone in run.plan.milestones" :key="milestone.no" class="sub-card">
          <strong>阶段 {{ milestone.no }}：{{ milestone.title }}</strong>
          <small>计划截止：{{ milestone.due_date }}</small>
          <ul v-if="milestone.acceptance_criteria?.length">
            <li v-for="(c, idx) in milestone.acceptance_criteria" :key="idx">{{ c }}</li>
          </ul>
        </div>
      </div>

      <template v-if="run.plan.plan_content.draft_tasks?.length">
        <h4>预拆解可执行周任务（激活后自动写入任务看板）</h4>
        <div class="grid">
          <div v-for="(t, idx) in run.plan.plan_content.draft_tasks" :key="idx" class="sub-card">
            <strong>[{{ t.priority }} · 第{{ t.week_no }}周] {{ t.task_title }}</strong>
            <small>预计 {{ t.estimated_hours }}h · 截止 {{ t.due_date }}</small>
            <p class="sub">{{ t.task_detail }}</p>
            <small>验收标准：{{ t.acceptance_criteria }}</small>
          </div>
        </div>
      </template>

      <div class="meta-grid">
        <div v-if="run.plan.plan_content.sources?.length" class="meta-box">
          <strong>数据与知识来源</strong>
          <p>{{ run.plan.plan_content.sources.join('；') }}</p>
        </div>
        <div v-if="run.plan.plan_content.unknowns?.length" class="meta-box">
          <strong>待核验未知项</strong>
          <p>{{ run.plan.plan_content.unknowns.join('、') }}</p>
        </div>
        <div v-if="run.plan.plan_content.risks?.length" class="meta-box">
          <strong>风险与边界提示</strong>
          <p>{{ run.plan.plan_content.risks.join('；') }}</p>
        </div>
      </div>

      <div><button data-test="prepare-activate" @click="prepareActivation">准备激活</button></div>
    </article>

    <div v-if="confirming" role="dialog" class="dialog">
      <p>激活后将在事务内创建正式规划版本与全部成长任务，确认激活？</p>
      <button data-test="confirm-activate" @click="activate">确认激活</button>
      <button type="button" class="secondary" @click="confirming = false">暂不激活</button>
    </div>
    <p v-if="activated" class="ok">计划已激活，可前往任务看板执行。</p>
  </section>
</template>

<style scoped>
.wrap { display: grid; gap: 1rem; }
.head { display: flex; justify-content: space-between; align-items: end; gap: 1rem; flex-wrap: wrap; }
.head h2 { font-size: 36px; line-height: 1.25; margin: .2rem 0 .35rem; }
.eyebrow { color: #2563eb; font-size: .75rem; font-weight: 800; letter-spacing: .12em; }
.head-actions { display: flex; gap: .6rem; align-items: center; flex-wrap: wrap; }
.sub { color: #64748b; }
.link-btn { padding: .75rem 1rem; border-radius: 10px; border: 1px solid #cbd5e1; background: white; color: #1e3a8a; text-decoration: none; font-weight: 700; }
.secondary { background: white; color: #334155; border: 1px solid #cbd5e1; box-shadow: none; }
.plan, .chat-box, .steps-card { display: grid; gap: .85rem; padding: 1.5rem; background: white; }
.plan-top { display: flex; justify-content: space-between; align-items: center; gap: 1rem; }
.badge { width: fit-content; padding: .35rem .75rem; border-radius: 999px; font-size: .86rem; }
.badge.ai { color: #0f766e; background: #ccfbf1; }
.badge.rules { color: #92400e; background: #fef3c7; }
.steps-row { display: flex; flex-wrap: wrap; gap: .5rem; }
.step-chip { padding: .3rem .65rem; background: #eff6ff; color: #1e3a8a; border-radius: 8px; font-size: .82rem; }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: .75rem; }
.sub-card { padding: .9rem; background: #f8fafc; border-radius: 10px; border: 1px solid #e2e8f0; display: grid; gap: .3rem; }
.meta-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: .75rem; }
.meta-box { padding: .8rem; background: #f8fafc; border-radius: 10px; font-size: .9rem; }
.edit-box { display: grid; gap: .75rem; padding: 1rem; background: #f8fafc; border-radius: 10px; }
label { display: grid; gap: .35rem; }
.dialog { padding: 1.25rem; background: #fffbeb; border: 1px solid #f59e0b; border-radius: 12px; display: flex; gap: .75rem; align-items: center; flex-wrap: wrap; }
.ok { color: #0f766e; font-weight: 700; }
.chat-log { max-height: 360px; overflow-y: auto; display: grid; gap: .75rem; padding: .75rem; background: #f8fafc; border-radius: 10px; }
.msg { padding: .8rem 1rem; border-radius: 10px; }
.msg.user { background: #dbeafe; margin-left: 3rem; }
.msg.assistant { background: white; border: 1px solid #e2e8f0; margin-right: 3rem; }
.pre { white-space: pre-wrap; margin: .4rem 0; line-height: 1.6; }
.chat-input { display: grid; grid-template-columns: 1fr auto; gap: .6rem; }
</style>
