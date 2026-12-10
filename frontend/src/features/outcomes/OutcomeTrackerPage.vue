<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { api } from '../../app/http'

const items = ref<any[]>([])
const saved = ref(false)
const tab = ref<'pipeline' | 'calendar'>('pipeline')
const calendarItems = ref<any[]>([])
const conflictCount = ref(0)
const notice = ref('')

const form = reactive({
  track_type: 'JOB',
  org_name: '',
  role_name: '',
  current_stage: 'APPLIED',
  deadline: '',
  channel: '',
  salary_range: '',
})

const activeTrack = ref<any>(null)
const panelMode = ref<'schedule' | 'materials' | 'review' | null>(null)
const schedForm = reactive({ event_type: 'INTERVIEW', title: '', start_at: '', end_at: '', location: '' })
const matInput = ref('')
const reviewForm = reactive({ round: '一面', questionsText: '', self_rating: 4, reflection: '', improvements: '', create_followup_task: true })

const jobStages = ['APPLIED', 'ASSESSMENT', 'WRITTEN_TEST', 'INTERVIEW', 'OFFER', 'REJECTED']
const programStages = ['PREPARING', 'SUBMITTED', 'INTERVIEW', 'ADMITTED', 'REJECTED']

async function load() {
  items.value = (await api.get('/outcomes')).data.data.items
}

async function create() {
  await api.post('/outcomes', {
    track_type: form.track_type,
    org_name: form.org_name,
    role_name: form.role_name,
    current_stage: form.track_type === 'PROGRAM' && form.current_stage === 'APPLIED' ? 'PREPARING' : form.current_stage,
    deadline: form.deadline || null,
    channel: form.channel || null,
    salary_range: form.salary_range || null,
  })
  saved.value = true
  form.org_name = ''
  form.role_name = ''
  await load()
}

async function advance(item: any, nextStage = 'INTERVIEW') {
  Object.assign(
    item,
    (await api.patch(`/outcomes/${item.track_id}/stage`, { current_stage: nextStage, note: `推进至 ${nextStage}` })).data.data,
  )
}

async function openCalendar() {
  tab.value = 'calendar'
  const res = (await api.get('/outcomes/calendar')).data.data
  calendarItems.value = res.items || []
  conflictCount.value = res.conflict_count || 0
}

function openPanel(item: any, mode: 'schedule' | 'materials' | 'review') {
  activeTrack.value = item
  panelMode.value = mode
  notice.value = ''
}

async function addSchedule() {
  if (!activeTrack.value || !schedForm.title || !schedForm.start_at) return
  const updated = (
    await api.post(`/outcomes/${activeTrack.value.track_id}/events`, {
      event_type: schedForm.event_type,
      title: schedForm.title,
      start_at: new Date(schedForm.start_at).toISOString(),
      end_at: schedForm.end_at ? new Date(schedForm.end_at).toISOString() : null,
      location: schedForm.location || null,
    })
  ).data.data
  Object.assign(activeTrack.value, updated)
  schedForm.title = ''
  panelMode.value = null
  notice.value = '面试/关键节点已加入日历，可切换至“日历与冲突检测”查看。'
}

async function addMaterial() {
  if (!activeTrack.value || !matInput.value.trim()) return
  const next = [...(activeTrack.value.materials || []), { name: matInput.value.trim(), status: 'TODO' }]
  const updated = (await api.post(`/outcomes/${activeTrack.value.track_id}/materials`, { materials: next })).data.data
  Object.assign(activeTrack.value, updated)
  matInput.value = ''
}

async function toggleMaterial(item: any, idx: number) {
  const next = (item.materials || []).map((m: any, i: number) =>
    i === idx ? { ...m, status: m.status === 'DONE' ? 'TODO' : 'DONE' } : m,
  )
  const updated = (await api.post(`/outcomes/${item.track_id}/materials`, { materials: next })).data.data
  Object.assign(item, updated)
}

async function saveReview() {
  if (!activeTrack.value || !reviewForm.reflection.trim()) return
  const questions = reviewForm.questionsText.split('\n').map((s) => s.trim()).filter(Boolean)
  const res = (
    await api.post(`/outcomes/${activeTrack.value.track_id}/review`, {
      round: reviewForm.round,
      questions,
      self_rating: Number(reviewForm.self_rating),
      reflection: reviewForm.reflection.trim(),
      improvements: reviewForm.improvements.trim(),
      create_followup_task: reviewForm.create_followup_task,
    })
  ).data.data
  Object.assign(activeTrack.value, res)
  panelMode.value = null
  reviewForm.reflection = ''
  reviewForm.improvements = ''
  notice.value = res.followup_task ? '面试复盘已保存，并已自动生成 1 条补强成长任务！' : '面试复盘知识卡已保存！'
}

onMounted(load)
</script>

<template>
  <section class="wrap">
    <div class="head">
      <div>
        <h2>求职投递与升学路径管理</h2>
        <p class="sub">统一追踪求职 Pipeline、升学材料清单、面试日历冲突检测与面经复盘。</p>
      </div>
      <div class="tabs">
        <button type="button" :class="{ active: tab === 'pipeline' }" @click="tab = 'pipeline'">投递与升学看板</button>
        <button type="button" :class="{ active: tab === 'calendar' }" @click="openCalendar">面试日历与冲突检测</button>
      </div>
    </div>

    <p v-if="notice" class="ok">{{ notice }}</p>

    <template v-if="tab === 'pipeline'">
      <form class="tracker" @submit.prevent="create">
        <select v-model="form.track_type">
          <option value="JOB">求职</option>
          <option value="PROGRAM">升学</option>
        </select>
        <input v-model="form.org_name" placeholder="单位或院校" required />
        <input v-model="form.role_name" placeholder="岗位或项目" required />
        <input v-model="form.deadline" type="date" />
        <button data-test="create-outcome">新增记录</button>
        <span v-if="saved" class="ok">已保存</span>
      </form>

      <article v-for="item in items" :key="item.track_id" class="card">
        <div class="card-top">
          <div>
            <span class="pill">{{ item.track_type === 'PROGRAM' ? '升学申请' : '求职投递' }}</span>
            <span class="pill stage">{{ item.current_stage }}</span>
            <h3>{{ item.org_name }} · {{ item.role_name }}</h3>
            <p class="sub">当前阶段：{{ item.current_stage }} <template v-if="item.deadline"> · 截止日期 {{ item.deadline }}</template></p>
          </div>
          <div class="stage-ops">
            <button v-if="item.current_stage === 'APPLIED'" data-test="advance-outcome" @click="advance(item, 'INTERVIEW')">推进到面试</button>
            <select :value="item.current_stage" @change="advance(item, ($event.target as HTMLSelectElement).value)">
              <option v-for="s in (item.track_type === 'PROGRAM' ? programStages : jobStages)" :key="s" :value="s">切换阶段：{{ s }}</option>
            </select>
          </div>
        </div>

        <div class="sub-ops">
          <button type="button" class="secondary" @click="openPanel(item, 'schedule')">+ 添加面试/笔试日程</button>
          <button type="button" class="secondary" @click="openPanel(item, 'materials')">材料清单（{{ (item.materials || []).length }}）</button>
          <button type="button" class="secondary" @click="openPanel(item, 'review')">面试复盘 / 面经卡</button>
        </div>

        <div v-if="item.materials?.length" class="mat-row">
          <button v-for="(m, idx) in item.materials" :key="idx" type="button" class="mat-chip" @click="toggleMaterial(item, idx)">
            {{ m.status === 'DONE' ? '✓' : '○' }} {{ m.name }}
          </button>
        </div>
        <div v-if="item.review?.reflection" class="rev-box">
          <strong>最近复盘（{{ item.review.round }} · 自评 {{ item.review.self_rating }}/5）：</strong>
          <span>{{ item.review.reflection }}</span>
          <span v-if="item.review.improvements" class="sub"> ｜ 改进项：{{ item.review.improvements }}</span>
        </div>
      </article>

      <p v-if="!items.length" class="sub">暂无去向记录。</p>

      <article v-if="activeTrack && panelMode === 'schedule'" class="modal-card">
        <h3>为「{{ activeTrack.org_name }}」添加日程节点</h3>
        <div class="grid2">
          <label>节点类型<select v-model="schedForm.event_type"><option value="INTERVIEW">面试</option><option value="WRITTEN_TEST">笔试</option><option value="OTHER">其他</option></select></label>
          <label>事件名称<input v-model="schedForm.title" placeholder="如 一面技术面 / 夏令营机试" /></label>
          <label>开始时间<input v-model="schedForm.start_at" type="datetime-local" /></label>
          <label>结束时间<input v-model="schedForm.end_at" type="datetime-local" /></label>
          <label class="wide">地点或线上链接<input v-model="schedForm.location" placeholder="腾讯会议号或地址" /></label>
        </div>
        <div class="sub-ops"><button type="button" @click="addSchedule">保存日程</button><button type="button" class="secondary" @click="panelMode = null">取消</button></div>
      </article>

      <article v-if="activeTrack && panelMode === 'materials'" class="modal-card">
        <h3>维护「{{ activeTrack.org_name }}」申请材料清单</h3>
        <div class="mat-add">
          <input v-model="matInput" placeholder="输入材料名，如 个人陈述、成绩单、推荐信" />
          <button type="button" @click="addMaterial">添加材料</button>
          <button type="button" class="secondary" @click="panelMode = null">完成</button>
        </div>
      </article>

      <article v-if="activeTrack && panelMode === 'review'" class="modal-card">
        <h3>面试复盘与面经知识卡：{{ activeTrack.org_name }}</h3>
        <div class="grid2">
          <label>轮次<input v-model="reviewForm.round" placeholder="一面 / 二面 / HR面 / 复试" /></label>
          <label>自评打分（1–5）<input v-model.number="reviewForm.self_rating" type="number" min="1" max="5" /></label>
        </div>
        <label>高频面试问题（每行一题）<textarea v-model="reviewForm.questionsText" placeholder="Redis 持久化机制&#10;项目并发优化方案" /></label>
        <label>回答反思与经验总结<textarea v-model="reviewForm.reflection" placeholder="记录回答亮点与卡壳点" /></label>
        <label>后续能力补强点<input v-model="reviewForm.improvements" placeholder="如：补充分布式事务与系统设计练习" /></label>
        <label class="inline"><input v-model="reviewForm.create_followup_task" type="checkbox" /> 自动将该补强点转为「本周成长任务」</label>
        <div class="sub-ops"><button type="button" @click="saveReview">保存复盘卡</button><button type="button" class="secondary" @click="panelMode = null">取消</button></div>
      </article>
    </template>

    <article v-else class="card">
      <h3>面试与申请节点日历</h3>
      <p v-if="conflictCount > 0" role="alert" class="conflict-banner">⚠️ 检测到 {{ conflictCount }} 条日程存在时间重叠冲突，请及时协调调整！</p>
      <p v-if="!calendarItems.length" class="sub">当前暂无排期日程，可在看板中为任意去向记录添加面试或笔试日程。</p>
      <div v-for="ev in calendarItems" :key="ev.event_id" :class="['cal-row', { conflict: ev.has_conflict }]">
        <div>
          <span class="pill">{{ ev.event_type }}</span>
          <strong>{{ ev.title }}</strong>
          <p class="sub">{{ ev.org_name }} · {{ ev.start_at }} <template v-if="ev.location">· {{ ev.location }}</template></p>
          <p v-if="ev.has_conflict" class="conflict-text">冲突对象：{{ (ev.conflict_with || []).join('、') }}</p>
        </div>
      </div>
    </article>
  </section>
</template>

<style scoped>
.wrap { display: grid; gap: 1rem; }
.head { display: flex; justify-content: space-between; align-items: end; gap: 1rem; flex-wrap: wrap; }
.tabs { display: flex; gap: .5rem; }
.tabs button { background: white; color: #334155; border: 1px solid #cbd5e1; box-shadow: none; }
.tabs button.active { background: #1e3a8a; color: white; border-color: #1e3a8a; }
.sub { color: #64748b; }
.tracker { display: grid; grid-template-columns: 110px 1fr 1fr 170px auto; gap: .6rem; align-items: center; }
.card, .modal-card { padding: 1.25rem; background: white; display: grid; gap: .75rem; }
.modal-card { border: 2px solid #2563eb; }
.card-top { display: flex; justify-content: space-between; align-items: start; gap: 1rem; flex-wrap: wrap; }
.stage-ops, .sub-ops { display: flex; gap: .5rem; flex-wrap: wrap; align-items: center; }
.pill { padding: .15rem .55rem; border-radius: 999px; background: #eff6ff; color: #1d4ed8; font-size: .78rem; font-weight: 700; margin-right: .4rem; }
.pill.stage { background: #ecfdf5; color: #0f766e; }
.secondary { background: white; color: #334155; border: 1px solid #cbd5e1; box-shadow: none; }
.mat-row { display: flex; gap: .45rem; flex-wrap: wrap; }
.mat-chip { min-height: auto; padding: .35rem .7rem; background: #f1f5f9; color: #1e293b; box-shadow: none; font-size: .85rem; }
.mat-add { display: flex; gap: .6rem; }
.mat-add input { flex: 1; }
.rev-box { padding: .75rem; background: #f8fafc; border-radius: 10px; font-size: .9rem; }
.grid2 { display: grid; grid-template-columns: repeat(2, 1fr); gap: .75rem; }
.wide { grid-column: 1 / -1; }
label { display: grid; gap: .35rem; }
.inline { display: inline-flex; align-items: center; gap: .4rem; }
.ok { color: #0f766e; font-weight: 700; }
.conflict-banner { padding: .85rem 1rem; background: #fef2f2; color: #b91c1c; border-radius: 10px; font-weight: 700; }
.cal-row { padding: .9rem; background: #f8fafc; border-radius: 10px; border-left: 4px solid #2563eb; }
.cal-row.conflict { border-left-color: #dc2626; background: #fef2f2; }
.conflict-text { color: #b91c1c; font-weight: 700; }
</style>
