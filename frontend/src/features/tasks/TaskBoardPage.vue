<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { api } from '../../app/http'
import CheckinDialog from './CheckinDialog.vue'

const tasks = ref<any[]>([])
const filterStatus = ref('')
const checking = ref<any>(null)
const message = ref('')

const showAdd = ref(false)
const newTask = reactive({ task_title: '', priority: 'P1', estimated_hours: 2, week_no: 1, due_date: '', acceptance_criteria: '' })

const delayingTask = ref<any>(null)
const delayForm = reactive({ action: 'DELAYED', reason: '', new_due_date: '' })

const expandedCheckins = ref<Record<number, any[]>>({})

const filteredTasks = computed(() =>
  filterStatus.value ? tasks.value.filter((t) => t.status === filterStatus.value) : tasks.value,
)

async function load() {
  tasks.value = (await api.get('/tasks')).data.data.items
}

async function transition(task: any, status: string) {
  Object.assign(task, (await api.patch(`/tasks/${task.task_id}`, { status })).data.data)
}

async function addManualTask() {
  if (!newTask.task_title.trim()) return
  await api.post('/tasks', {
    task_title: newTask.task_title.trim(),
    priority: newTask.priority,
    estimated_hours: Number(newTask.estimated_hours),
    week_no: Number(newTask.week_no),
    due_date: newTask.due_date || null,
    acceptance_criteria: newTask.acceptance_criteria || null,
  })
  showAdd.value = false
  newTask.task_title = ''
  message.value = '手工任务已添加'
  await load()
}

async function submitDelay() {
  if (!delayingTask.value || !delayForm.reason.trim()) return
  const updated = (
    await api.post(`/tasks/${delayingTask.value.task_id}/delay`, {
      action: delayForm.action,
      reason: delayForm.reason.trim(),
      new_due_date: delayForm.new_due_date || null,
    })
  ).data.data
  Object.assign(delayingTask.value, updated)
  delayingTask.value = null
  delayForm.reason = ''
  message.value = '任务调整原因已记录'
}

async function checkin(payload: any) {
  const body = {
    content: payload.content,
    actual_hours: payload.actual_hours,
    checkin_type: payload.checkin_type || 'NORMAL',
    makeup_reason: payload.makeup_reason || null,
    proof: payload.proof_url ? { url: payload.proof_url } : null,
  }
  await api.post(`/tasks/${checking.value.task_id}/checkins`, body, { headers: { 'Idempotency-Key': crypto.randomUUID() } })
  checking.value.checkin_count = (checking.value.checkin_count || 0) + 1
  checking.value = null
  message.value = '打卡成功'
}

async function toggleCheckins(taskId: number) {
  if (expandedCheckins.value[taskId]) {
    delete expandedCheckins.value[taskId]
    return
  }
  expandedCheckins.value[taskId] = (await api.get(`/tasks/${taskId}/checkins`)).data.data.items || []
}

onMounted(load)
</script>

<template>
  <section class="wrap">
    <div class="head">
      <div><h2>本周成长任务</h2><p class="sub">按状态管理阶段任务、记录执行打卡与证明材料，支持延期说明与手工任务补充。</p></div>
      <div class="head-actions">
        <select v-model="filterStatus">
          <option value="">全部状态</option>
          <option value="TODO">待开始 (TODO)</option>
          <option value="DOING">进行中 (DOING)</option>
          <option value="DONE">已完成 (DONE)</option>
          <option value="DELAYED">已延期 (DELAYED)</option>
        </select>
        <button type="button" @click="showAdd = !showAdd">{{ showAdd ? '取消新增' : '+ 新增手工任务' }}</button>
      </div>
    </div>

    <article v-if="showAdd" class="panel">
      <h3>新增自定义成长任务</h3>
      <div class="grid2">
        <label>任务标题<input v-model="newTask.task_title" placeholder="例如：整理项目亮点并更新简历" /></label>
        <label>优先级<select v-model="newTask.priority"><option value="P0">P0 核心</option><option value="P1">P1 高</option><option value="P2">P2 普通</option></select></label>
        <label>所属周次<input v-model.number="newTask.week_no" type="number" min="1" max="52" /></label>
        <label>预估小时<input v-model.number="newTask.estimated_hours" type="number" min="0.5" step="0.5" /></label>
        <label>截止日期<input v-model="newTask.due_date" type="date" /></label>
        <label>可验证完成标准<input v-model="newTask.acceptance_criteria" placeholder="如：输出 1 份评审记录" /></label>
      </div>
      <div><button type="button" @click="addManualTask">保存任务</button></div>
    </article>

    <p v-if="!filteredTasks.length" class="sub">当前没有任务，激活规划后会自动生成。</p>
    <p v-if="message" class="ok">{{ message }}</p>

    <article v-for="task in filteredTasks" :key="task.task_id" class="task-card">
      <div class="task-top">
        <div>
          <span class="pill">{{ task.priority || 'P1' }}</span>
          <span class="pill status">{{ task.status }}</span>
          <h3>{{ task.task_title }}</h3>
          <p class="sub">第 {{ task.week_no || 1 }} 周 · 截止 {{ task.due_date }} · 预计 {{ task.estimated_hours }} 小时 · 已打卡 {{ task.checkin_count || 0 }} 次</p>
          <p v-if="task.acceptance_criteria" class="sub">完成标准：{{ task.acceptance_criteria }}</p>
          <p v-if="task.delay_reason" class="warn">调整原因：{{ task.delay_reason }}</p>
        </div>
      </div>
      <div class="btns">
        <button v-if="task.status === 'TODO'" data-test="start" @click="transition(task, 'DOING')">开始</button>
        <button data-test="open-checkin" @click="checking = task">打卡</button>
        <button v-if="task.status !== 'DONE' && task.status !== 'CANCELLED'" data-test="done" @click="transition(task, 'DONE')">完成</button>
        <button v-if="task.status !== 'DONE' && task.status !== 'CANCELLED'" data-test="delay" class="secondary" @click="transition(task, 'DELAYED')">延期</button>
        <button v-if="task.status !== 'DONE' && task.status !== 'CANCELLED'" type="button" class="secondary" @click="delayingTask = task">延期/取消（填原因）</button>
        <button type="button" class="secondary" @click="toggleCheckins(task.task_id)">{{ expandedCheckins[task.task_id] ? '收起打卡记录' : '查看打卡流水' }}</button>
      </div>
      <div v-if="expandedCheckins[task.task_id]" class="checkins-list">
        <p v-if="!expandedCheckins[task.task_id].length" class="sub">该任务暂无打卡流水。</p>
        <div v-for="c in expandedCheckins[task.task_id]" :key="c.checkin_id" class="ci-row">
          <strong>{{ c.checkin_date }}（{{ c.checkin_type === 'MAKEUP' ? '补卡' : '正常' }} · {{ c.actual_hours }}h）</strong>
          <p>{{ c.content }}</p>
          <small v-if="c.makeup_reason" class="sub">补卡说明：{{ c.makeup_reason }}</small>
        </div>
      </div>
    </article>

    <div v-if="delayingTask" role="dialog" class="panel dialog">
      <h3>任务延期 / 放弃说明：{{ delayingTask.task_title }}</h3>
      <label>调整方式<select v-model="delayForm.action"><option value="DELAYED">顺延截止日期</option><option value="CANCELLED">取消该任务</option></select></label>
      <label v-if="delayForm.action === 'DELAYED'">新的截止日期<input v-model="delayForm.new_due_date" type="date" /></label>
      <label>原因说明（必填）<textarea v-model="delayForm.reason" placeholder="例如：本周课程实验较多，顺延一周完成" /></label>
      <div class="btns">
        <button type="button" @click="submitDelay">确认调整</button>
        <button type="button" class="secondary" @click="delayingTask = null">取消</button>
      </div>
    </div>

    <CheckinDialog v-if="checking" @submit="checkin" @close="checking = null" />
  </section>
</template>

<style scoped>
.wrap { display: grid; gap: 1rem; }
.head { display: flex; justify-content: space-between; align-items: end; gap: 1rem; flex-wrap: wrap; }
.head h2 { font-size: 36px; line-height: 1.25; margin: 0 0 .35rem; }
.head-actions { display: flex; gap: .6rem; align-items: center; }
.sub { color: #64748b; }
.panel, .task-card { padding: 1.25rem; background: white; display: grid; gap: .65rem; }
.grid2 { display: grid; grid-template-columns: repeat(2, 1fr); gap: .75rem; }
label { display: grid; gap: .35rem; }
.pill { padding: .15rem .55rem; border-radius: 999px; background: #dbeafe; color: #1e3a8a; font-size: .78rem; font-weight: 700; margin-right: .4rem; }
.pill.status { background: #f1f5f9; color: #334155; }
.btns { display: flex; flex-wrap: wrap; gap: .5rem; }
.secondary { background: white; color: #334155; border: 1px solid #cbd5e1; box-shadow: none; }
.ok { color: #0f766e; font-weight: 700; }
.warn { color: #b45309; font-weight: 600; }
.checkins-list { padding: .75rem; background: #f8fafc; border-radius: 10px; display: grid; gap: .5rem; }
.ci-row { padding-bottom: .5rem; border-bottom: 1px solid #e2e8f0; }
.dialog { border: 2px solid #f59e0b; background: #fffbeb; }
</style>
