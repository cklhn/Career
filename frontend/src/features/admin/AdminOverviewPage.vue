<script setup lang="ts">
import { getActivePinia } from 'pinia'
import { computed, onMounted, reactive, ref } from 'vue'
import { api } from '../../app/http'
import { useSessionStore } from '../../app/session'
import EChartBox from '../../components/EChartBox.vue'

type TabKey = 'dashboard' | 'targets' | 'mentors' | 'warnings' | 'scales' | 'users' | 'config' | 'audit'

const role = computed(() => {
  if (getActivePinia()) {
    return useSessionStore().role || 'employment_admin'
  }
  return 'employment_admin'
})
const isSystemAdmin = computed(() => role.value === 'system_admin' || role.value === 'admin')

const tab = ref<TabKey>('dashboard')
const data = ref<any>({})
const exported = ref<any[]>([])
const notice = ref('')
const errorMsg = ref('')

// Employment Admin: targets
const targets = ref<any[]>([])
const targetForm = reactive({
  target_type: 'POSITION',
  target_code: '',
  target_name: '',
  category: '技术',
  org_name: '',
  salary_range: '',
  source_name: '就业中心官方维护',
  skill_code: 'programming',
  required_level: 3,
})

// Employment Admin: mentor relations
const relations = ref<any[]>([])
const relForm = reactive({ mentor_id: 1002, student_id: 1001, valid_to: '2027-12-31', purpose: '就业指导中心分配' })

// Employment Admin: warning rules
const warningRules = ref<any[]>([])

// System Admin: custom assessment scales CRUD
interface ScaleQuestion { id?: string; dimension: string; prompt: string; reverse: boolean }
const scales = ref<any[]>([])
const editingScaleId = ref<number | null>(null)
const scaleForm = reactive({
  code: '',
  name: '',
  kind: 'custom',
  description: '',
  questions: [
    { dimension: '技术深度', prompt: '我愿意持续投入时间钻研计算机底层原理与系统设计。', reverse: false },
    { dimension: '工程实践', prompt: '我乐于通过真实项目、代码开源与工程部署检验学习成果。', reverse: false },
  ] as ScaleQuestion[],
})

// System Admin: user account governance
const users = ref<any[]>([])

// System Admin: dicts & DeepSeek AI config
const dicts = ref<any[]>([])
const newDict = reactive({ dict_type: 'COLLEGE', item_code: '', item_name: '', change_note: '' })
const aiConfig = ref<any>({})
const aiEdit = reactive({
  base_url: 'http://aigw.dlut.edu.cn/v1',
  model_name: 'DeepSeek-V4-Flash-0731-W8A8',
  temperature: 0.3,
  top_p: 1.0,
  max_tokens: 61440,
  frequency_penalty: 0.0,
  presence_penalty: 0.0,
  seed: null as number | null,
  stream: false,
  timeout_seconds: 600,
  api_key: '',
})
const aiTestResult = ref<any>(null)
const testingAi = ref(false)

// System Admin: audits
const audits = ref<any[]>([])
const auditTotal = ref(0)
const auditOffset = ref(0)
const auditLimit = 20
const auditAction = ref('')
const auditKeyword = ref('')
const auditActionOptions = [
  'LOGIN_SUCCESS',
  'LOGIN_FAILED',
  'USER_REGISTER',
  'PROFILE_UPDATE',
  'PREFERENCE_UPDATE',
  'MENTOR_RELATION_CREATE',
  'MENTOR_CONSENT_UPDATE',
  'ASSESSMENT_SUBMIT',
  'RESUME_CONFIRM',
  'COMPETENCY_PROFILE_RECOMPUTE',
  'GOAL_CREATE',
  'PLAN_GENERATE',
  'PLAN_ACTIVATE',
  'TASK_CHECKIN',
  'WEEKLY_REPORT_GENERATE',
  'SCALE_CREATE',
  'SCALE_UPDATE',
  'SCALE_DELETE',
  'DICT_PUBLISH',
  'STUDENT_EXPORT_MASKED',
]
const auditPage = computed(() => Math.floor(auditOffset.value / auditLimit) + 1)
const auditTotalPages = computed(() => Math.max(1, Math.ceil(auditTotal.value / auditLimit)))
const positionTargets = computed(() => targets.value.filter((t) => (t.target_type || 'POSITION') === 'POSITION'))
const programTargets = computed(() => targets.value.filter((t) => t.target_type === 'PROGRAM'))

const definitions = [
  { key: 'students', label: '学生', color: '#2563eb' },
  { key: 'active_goals', label: '有效目标', color: '#7c3aed' },
  { key: 'active_plans', label: '激活计划', color: '#0891b2' },
  { key: 'open_tasks', label: '待办任务', color: '#f59e0b' },
  { key: 'outcomes', label: '去向记录', color: '#16a34a' },
]

const metrics = computed(() => {
  const max = Math.max(1, ...definitions.map((item) => Number(data.value[item.key]) || 0))
  return definitions.map((item) => ({
    ...item,
    value: Number(data.value[item.key]) || 0,
    percentage: Math.round((Number(data.value[item.key]) || 0) * 100 / max),
  }))
})

const distributionOption = computed(() => {
  const stageMap = data.value.by_stage || {}
  const entries = Object.entries(stageMap)
  return {
    tooltip: { trigger: 'item' },
    series: [
      {
        type: 'pie',
        radius: ['42%', '72%'],
        data: entries.length ? entries.map(([name, value]) => ({ name, value })) : [{ name: '暂无去向数据', value: 1 }],
      },
    ],
  }
})

const roleLabels: Record<string, string> = {
  student: '学生',
  mentor: '职业导师',
  counselor: '辅导员',
  employment_admin: '就业中心管理员',
  system_admin: '系统管理员',
  admin: '系统管理员',
}

async function loadPositionCatalog() {
  try {
    const res = await api.get('/targets', { params: { target_type: 'POSITION' } })
    targets.value = res?.data?.data?.items || []
  } catch {
    // 离线单测未模拟 /targets 时保持空列表
  }
}

onMounted(async () => {
  if (isSystemAdmin.value) {
    await Promise.all([openScales(), loadPositionCatalog()])
  } else {
    data.value = (await api.get('/admin/dashboard')).data.data
    await loadPositionCatalog()
  }
})

function clearMsgs() {
  notice.value = ''
  errorMsg.value = ''
}

async function openDashboard() {
  tab.value = 'dashboard'
  clearMsgs()
  data.value = (await api.get('/admin/dashboard')).data.data
  await loadPositionCatalog()
}

async function exportStudents() {
  exported.value = (await api.get('/admin/export/students')).data.data.items
}

async function downloadCsv() {
  const resp = await api.get('/admin/export/students.csv', { responseType: 'blob' })
  const url = URL.createObjectURL(new Blob([resp.data], { type: 'text/csv;charset=utf-8;' }))
  const link = document.createElement('a')
  link.href = url
  link.download = 'masked-students-export.csv'
  link.click()
  URL.revokeObjectURL(url)
}

async function openTargets() {
  tab.value = 'targets'
  clearMsgs()
  targets.value = (await api.get('/targets')).data.data.items || []
}

async function createTarget() {
  if (!targetForm.target_code.trim() || !targetForm.target_name.trim()) return
  await api.post('/targets', {
    target_type: targetForm.target_type,
    target_code: targetForm.target_code.trim(),
    target_name: targetForm.target_name.trim(),
    category: targetForm.category,
    org_name: targetForm.org_name || null,
    salary_range: targetForm.salary_range || null,
    source_name: targetForm.source_name,
    verified_at: new Date().toISOString(),
    requirements: [
      { code: targetForm.skill_code, category: 'HARD', required_level: Number(targetForm.required_level), hard: true, source: targetForm.source_name },
    ],
  })
  targetForm.target_code = ''
  targetForm.target_name = ''
  notice.value = '目标草稿已创建，请点击「发布」使其对学生可见。'
  await openTargets()
}

async function setTargetStatus(targetId: number, status: 'PUBLISHED' | 'EXPIRED') {
  await api.patch(`/targets/${targetId}/status`, { status })
  notice.value = `目标状态已切换为 ${status}`
  await openTargets()
}

async function openMentors() {
  tab.value = 'mentors'
  clearMsgs()
  relations.value = (await api.get('/mentor-relations')).data.data || []
}

async function assignMentor() {
  await api.post('/mentor-relations', {
    mentor_id: Number(relForm.mentor_id),
    student_id: Number(relForm.student_id),
    mentor_role: 'CAREER_MENTOR',
    access_scopes: ['PROFILE_READ', 'PLAN_READ'],
    data_categories: ['PROFILE', 'PLAN'],
    valid_from: new Date().toISOString().slice(0, 10),
    valid_to: relForm.valid_to,
    purpose: relForm.purpose,
  })
  notice.value = '导师指导关系已分配'
  await openMentors()
}

async function openWarnings() {
  tab.value = 'warnings'
  clearMsgs()
  const dictRes = await api.get('/admin/dict', { params: { dict_type: 'WARNING_RULE' } })
  warningRules.value = dictRes.data.data.items || []
}

async function toggleRule(rule: any) {
  const next = rule.status === 'ACTIVE' ? 'DISABLED' : 'ACTIVE'
  await api.put(`/admin/warning-rules/${rule.dict_id}`, { status: next })
  notice.value = `预警规则「${rule.item_name}」已切换为 ${next}`
  await openWarnings()
}

// ---------------- System Admin: Custom Scale Management ----------------
async function openScales() {
  tab.value = 'scales'
  clearMsgs()
  scales.value = (await api.get('/admin/scales')).data.data.items || []
}

function resetScaleForm() {
  editingScaleId.value = null
  scaleForm.code = ''
  scaleForm.name = ''
  scaleForm.kind = 'custom'
  scaleForm.description = ''
  scaleForm.questions = [
    { dimension: '专业探索', prompt: '我乐于主动了解目标行业的核心技术或业务发展趋势。', reverse: false },
    { dimension: '实践执行', prompt: '我能将阶段目标拆解为每周可执行的具体任务并按期复盘。', reverse: false },
  ]
}

function startEditScale(s: any) {
  clearMsgs()
  editingScaleId.value = s.scale_dict_id
  scaleForm.code = s.code
  scaleForm.name = s.name
  scaleForm.kind = s.kind || 'custom'
  scaleForm.description = s.description || ''
  scaleForm.questions = (s.questions || []).map((q: any) => ({
    id: q.id,
    dimension: q.dimension,
    prompt: q.prompt,
    reverse: Boolean(q.reverse),
  }))
}

function addQuestionRow() {
  scaleForm.questions.push({ dimension: '综合素质', prompt: '', reverse: false })
}

function removeQuestionRow(index: number) {
  if (scaleForm.questions.length <= 1) {
    errorMsg.value = '每套量表至少保留 1 道题目'
    return
  }
  scaleForm.questions.splice(index, 1)
}

async function saveScale() {
  clearMsgs()
  const validQs = scaleForm.questions
    .map((q) => ({ ...q, dimension: q.dimension.trim(), prompt: q.prompt.trim() }))
    .filter((q) => q.dimension && q.prompt)
  if (!scaleForm.name.trim() || !validQs.length) {
    errorMsg.value = '请填写套卷名称并至少保留 1 道有效题目'
    return
  }
  try {
    if (editingScaleId.value !== null) {
      await api.put(`/admin/scales/${editingScaleId.value}`, {
        name: scaleForm.name.trim(),
        kind: scaleForm.kind,
        description: scaleForm.description.trim(),
        questions: validQs,
        change_note: '管理员在线编辑套卷与题目',
      })
      notice.value = `套卷「${scaleForm.name}」已更新并自动升级版本号（历史报告快照不受影响）`
    } else {
      if (!scaleForm.code.trim()) {
        errorMsg.value = '新建套卷须填写唯一英文编码（如 TECH_READINESS）'
        return
      }
      await api.post('/admin/scales', {
        code: scaleForm.code.trim().toUpperCase(),
        name: scaleForm.name.trim(),
        kind: scaleForm.kind,
        description: scaleForm.description.trim(),
        questions: validQs,
      })
      notice.value = `自定义套卷「${scaleForm.name}」已创建并发布至学生端`
    }
    resetScaleForm()
    await openScales()
  } catch (err: any) {
    errorMsg.value = err?.response?.data?.message || '保存套卷失败，请检查编码格式或题目内容'
  }
}

async function toggleScaleStatus(s: any) {
  clearMsgs()
  const next = s.status === 'ACTIVE' ? 'DISABLED' : 'ACTIVE'
  await api.patch(`/admin/scales/${s.scale_dict_id}/status`, { status: next })
  notice.value = `套卷「${s.name}」已切换为 ${next === 'ACTIVE' ? '启用' : '停用'}`
  await openScales()
}

async function deleteScale(s: any) {
  clearMsgs()
  const res = (await api.delete(`/admin/scales/${s.scale_dict_id}`)).data
  if (editingScaleId.value === s.scale_dict_id) resetScaleForm()
  notice.value = res.message || `套卷「${s.name}」已删除/下架`
  await openScales()
}

// ---------------- System Admin: Users ----------------
async function openUsers() {
  tab.value = 'users'
  clearMsgs()
  users.value = (await api.get('/admin/users')).data.data.items || []
}

async function toggleUserStatus(u: any) {
  clearMsgs()
  const next = u.account_status === 'ACTIVE' ? 'DISABLED' : 'ACTIVE'
  try {
    await api.patch(`/admin/users/${u.user_id}/status`, { account_status: next })
    notice.value = `账号 ${u.login_name} 已切换为 ${next}`
    await openUsers()
  } catch (err: any) {
    errorMsg.value = err?.response?.data?.message || '更新账号状态失败'
  }
}

// ---------------- System Admin: AI Config & Dicts ----------------
async function openConfig() {
  tab.value = 'config'
  clearMsgs()
  const [dictRes, aiRes] = await Promise.all([api.get('/admin/dict'), api.get('/admin/ai-config')])
  const all = dictRes.data.data.items || []
  dicts.value = all.filter((x: any) => x.dict_type !== 'WARNING_RULE' && x.dict_type !== 'SCALE')
  aiConfig.value = aiRes.data.data || {}
  aiEdit.base_url = aiConfig.value.base_url || 'http://aigw.dlut.edu.cn/v1'
  aiEdit.model_name = aiConfig.value.model_name || 'DeepSeek-V4-Flash-0731-W8A8'
  aiEdit.temperature = aiConfig.value.temperature ?? 0.3
  aiEdit.top_p = aiConfig.value.top_p ?? 1.0
  aiEdit.max_tokens = aiConfig.value.max_tokens ?? 61440
  aiEdit.frequency_penalty = aiConfig.value.frequency_penalty ?? 0.0
  aiEdit.presence_penalty = aiConfig.value.presence_penalty ?? 0.0
  aiEdit.seed = aiConfig.value.seed ?? null
  aiEdit.stream = Boolean(aiConfig.value.stream)
  aiEdit.timeout_seconds = aiConfig.value.timeout_seconds ?? 600
  aiEdit.api_key = ''
}

async function publishDict() {
  if (!newDict.item_code.trim() || !newDict.item_name.trim()) return
  await api.post('/admin/dict', {
    dict_type: newDict.dict_type,
    item_code: newDict.item_code.trim(),
    item_name: newDict.item_name.trim(),
    change_note: newDict.change_note || '管理员发布新版本',
  })
  newDict.item_code = ''
  newDict.item_name = ''
  notice.value = '新版本字典项已发布'
  await openConfig()
}

async function saveAiConfig() {
  const body: Record<string, any> = {
    base_url: aiEdit.base_url,
    model_name: aiEdit.model_name,
    temperature: Number(aiEdit.temperature),
    top_p: Number(aiEdit.top_p),
    max_tokens: Number(aiEdit.max_tokens),
    frequency_penalty: Number(aiEdit.frequency_penalty),
    presence_penalty: Number(aiEdit.presence_penalty),
    stream: Boolean(aiEdit.stream),
    timeout_seconds: Number(aiEdit.timeout_seconds),
  }
  if (aiEdit.seed !== null && aiEdit.seed !== ('' as any)) body.seed = Number(aiEdit.seed)
  if (aiEdit.api_key.trim()) body.api_key = aiEdit.api_key.trim()
  aiConfig.value = (await api.put('/admin/ai-config', body)).data.data
  aiEdit.api_key = ''
  notice.value = 'AI 网关运行参数已更新（密钥不落日志、仅脱敏回显）'
}

async function testAi() {
  testingAi.value = true
  aiTestResult.value = null
  try {
    aiTestResult.value = (await api.post('/admin/ai-config/test')).data.data
  } finally {
    testingAi.value = false
  }
}

async function fetchAudits(offset = 0) {
  auditOffset.value = Math.max(0, offset)
  const params: Record<string, string | number> = {
    limit: auditLimit,
    offset: auditOffset.value,
  }
  if (auditAction.value) params.action_code = auditAction.value
  if (auditKeyword.value.trim()) params.keyword = auditKeyword.value.trim()
  const resp = await api.get('/audit-events', { params })
  audits.value = resp.data.data || []
  const headerTotal = Number(resp.headers?.['x-total-count'])
  auditTotal.value = Number.isFinite(headerTotal) ? headerTotal : audits.value.length
}

async function openAudit() {
  tab.value = 'audit'
  clearMsgs()
  await fetchAudits(0)
}
</script>

<template>
  <section class="wrap">
    <!-- Role-distinct navigation tabs -->
    <div v-if="!isSystemAdmin" class="tabs" data-test="employment-tabs">
      <button type="button" :class="{ active: tab === 'dashboard' }" @click="openDashboard">统计大屏与脱敏导出</button>
      <button type="button" :class="{ active: tab === 'targets' }" @click="openTargets">岗位与院校库维护</button>
      <button type="button" :class="{ active: tab === 'mentors' }" @click="openMentors">导师关系分配</button>
      <button type="button" :class="{ active: tab === 'warnings' }" @click="openWarnings">帮扶预警规则</button>
    </div>
    <div v-else class="tabs" data-test="system-admin-tabs">
      <button type="button" data-test="tab-scales" :class="{ active: tab === 'scales' }" @click="openScales">测评套卷管理</button>
      <button type="button" data-test="tab-users" :class="{ active: tab === 'users' }" @click="openUsers">用户与账号管理</button>
      <button type="button" data-test="tab-config" :class="{ active: tab === 'config' }" @click="openConfig">AI 参数与数据字典</button>
      <button type="button" data-test="tab-audit" :class="{ active: tab === 'audit' }" @click="openAudit">安全审计日志</button>
      <button type="button" data-test="tab-overview" :class="{ active: tab === 'dashboard' }" @click="openDashboard">全站运行概览</button>
    </div>

    <p v-if="notice" class="ok">{{ notice }}</p>
    <p v-if="errorMsg" role="alert" class="err">{{ errorMsg }}</p>

    <!-- Dashboard -->
    <template v-if="tab === 'dashboard'">
      <div class="heading">
        <div>
          <span>{{ isSystemAdmin ? 'SYSTEM OVERVIEW' : 'EMPLOYMENT OPERATIONS CENTER' }}</span>
          <h2>{{ isSystemAdmin ? '全站业务运行概览' : '就业指导中心数据大屏' }}</h2>
          <p>{{ data.metrics_definition || '核心运营数据均来自当前业务库，脱敏导出会自动记录安全审计。' }}</p>
        </div>
        <div class="head-ops">
          <button data-test="export-students" @click="exportStudents">查看脱敏导出</button>
          <button type="button" class="secondary" @click="downloadCsv">下载脱敏 CSV</button>
        </div>
      </div>
      <div class="cards">
        <article v-for="item in metrics" :key="item.key"><span>{{ item.label }}</span><strong>{{ item.value }}</strong><small>当前累计</small></article>
      </div>
      <div class="grid2">
        <article class="chart-card">
          <div class="chart-title"><div><span>业务规模</span><h3>核心指标对比</h3></div><small>按当前最大指标归一化展示</small></div>
          <div v-for="item in metrics" :key="item.key" class="bar-row" data-test="admin-bar">
            <span>{{ item.label }}</span>
            <div class="track"><i :style="{ '--value': item.percentage, width: `${item.percentage}%`, background: item.color }" :data-test="`bar-${item.key}`" /></div>
            <strong>{{ item.value }}</strong>
          </div>
        </article>
        <article class="chart-card">
          <div class="chart-title"><div><span>OUTCOME DISTRIBUTION</span><h3>去向阶段与 AI 调用分布</h3></div><small>AI 运行 {{ data.ai_runs_total || 0 }} 次</small></div>
          <EChartBox :option="distributionOption" height="240px" />
        </article>
      </div>
      <article class="panel" data-test="position-catalog">
        <div class="heading">
          <h3>岗位目录</h3>
          <small class="sub">只读核验视图 · 共 {{ positionTargets.length }} 个岗位</small>
        </div>
        <div class="dict-grid">
          <span v-for="t in positionTargets" :key="t.target_id" class="dict-chip">
            <strong>{{ t.target_name }}</strong> · <code>{{ t.target_code }}</code>（{{ t.status || 'PUBLISHED' }}）
          </span>
        </div>
        <p v-if="!positionTargets.length" class="sub">暂无岗位目录数据。</p>
      </article>
      <article v-if="exported.length" class="export-card">
        <h3>脱敏学生数据（已记录审计日志）</h3>
        <p v-for="item in exported" :key="item.student_id">{{ item.student_no }} · {{ item.real_name }} · {{ item.major_code }} · 完整度 {{ item.profile_completeness ?? '-' }}%</p>
      </article>
    </template>

    <!-- Employment Admin: Targets -->
    <template v-else-if="tab === 'targets'">
      <article class="panel">
        <h3>新增目标岗位或升学院校</h3>
        <div class="grid3">
          <select v-model="targetForm.target_type"><option value="POSITION">就业岗位</option><option value="PROGRAM">升学项目</option></select>
          <input v-model="targetForm.target_code" placeholder="编码，如 java-backend" />
          <input v-model="targetForm.target_name" placeholder="名称，如 Java 后端工程师" />
          <input v-model="targetForm.category" placeholder="分类，如 技术 / 升学" />
          <input v-model="targetForm.org_name" placeholder="所属企业或院校" />
          <input v-model="targetForm.salary_range" placeholder="薪资区间或升学类型" />
          <input v-model="targetForm.source_name" placeholder="数据来源说明" />
          <input v-model="targetForm.skill_code" placeholder="核心技能编码，如 programming" />
          <button type="button" @click="createTarget">保存目标草稿</button>
        </div>
      </article>
      <article class="panel" data-test="position-catalog">
        <div class="heading">
          <h3>岗位目录</h3>
          <small class="sub">共 {{ positionTargets.length }} 条就业岗位</small>
        </div>
        <div v-for="t in positionTargets" :key="t.target_id" class="list-row">
          <div>
            <strong>{{ t.target_name }}</strong>（<code>{{ t.target_code }}</code> · {{ t.target_type }} · {{ t.status }}）
            <p class="sub">来源：{{ t.source_name }} · 核验：{{ t.verified_at }}</p>
          </div>
          <div class="head-ops">
            <button v-if="t.status !== 'PUBLISHED'" type="button" @click="setTargetStatus(t.target_id, 'PUBLISHED')">发布</button>
            <button v-if="t.status === 'PUBLISHED'" type="button" class="secondary" @click="setTargetStatus(t.target_id, 'EXPIRED')">置为过期</button>
          </div>
        </div>
      </article>
      <article class="panel">
        <div class="heading">
          <h3>升学院校项目目录</h3>
          <small class="sub">共 {{ programTargets.length }} 条升学项目</small>
        </div>
        <div v-for="t in programTargets" :key="t.target_id" class="list-row">
          <div>
            <strong>{{ t.target_name }}</strong>（<code>{{ t.target_code }}</code> · {{ t.target_type }} · {{ t.status }}）
            <p class="sub">来源：{{ t.source_name }} · 核验：{{ t.verified_at }}</p>
          </div>
          <div class="head-ops">
            <button v-if="t.status !== 'PUBLISHED'" type="button" @click="setTargetStatus(t.target_id, 'PUBLISHED')">发布</button>
            <button v-if="t.status === 'PUBLISHED'" type="button" class="secondary" @click="setTargetStatus(t.target_id, 'EXPIRED')">置为过期</button>
          </div>
        </div>
      </article>
    </template>

    <!-- Employment Admin: Mentor Relations -->
    <template v-else-if="tab === 'mentors'">
      <article class="panel">
        <h3>分配导师与学生指导关系</h3>
        <div class="grid3">
          <label>导师 ID<input v-model.number="relForm.mentor_id" type="number" /></label>
          <label>学生 ID<input v-model.number="relForm.student_id" type="number" /></label>
          <label>有效期至<input v-model="relForm.valid_to" type="date" /></label>
          <label class="wide">用途说明<input v-model="relForm.purpose" /></label>
          <button type="button" @click="assignMentor">创建指导关系</button>
        </div>
      </article>
      <article class="panel">
        <h3>当前指导关系列表</h3>
        <div v-for="r in relations" :key="r.relation_id" class="list-row">
          <div>
            <strong>关系 #{{ r.relation_id }}</strong>：导师 {{ r.mentor_id }} ↔ 学生 {{ r.student_id }} · 授权状态 {{ r.consent_status }}
            <p class="sub">范围：{{ (r.access_scopes || []).join('、') }} · 有效期：{{ r.valid_from }} 至 {{ r.valid_to || '长期' }}</p>
          </div>
        </div>
      </article>
    </template>

    <!-- Employment Admin: Warning Rules -->
    <template v-else-if="tab === 'warnings'">
      <article class="panel">
        <h3>帮扶提示与进度预警规则配置</h3>
        <p class="sub">仅基于任务延期、打卡停滞、投递进度等可核验业务事实触发支持提醒，不构成能力或心理判定。</p>
        <div v-for="rule in warningRules" :key="rule.dict_id" class="list-row">
          <div>
            <strong>{{ rule.item_name }}</strong>（<code>{{ rule.item_code }}</code> · {{ rule.status }}）
            <p class="sub">规则参数：{{ JSON.stringify(rule.extra) }}</p>
          </div>
          <button type="button" class="secondary" @click="toggleRule(rule)">{{ rule.status === 'ACTIVE' ? '停用' : '启用' }}</button>
        </div>
      </article>
    </template>

    <!-- System Admin: Custom Assessment Scales CRUD -->
    <template v-else-if="tab === 'scales'">
      <div class="grid2">
        <article class="panel" data-test="scale-versions">
          <div class="heading">
            <h3>量表版本</h3>
            <small class="sub">只读核验视图 · 共 {{ scales.length }} 套</small>
          </div>
          <div class="dict-grid">
            <span v-for="s in scales" :key="s.scale_dict_id" class="dict-chip">
              <strong>{{ s.name }}</strong> · <code>{{ s.code }}@{{ s.version }}</code>（{{ s.item_count }} 题）
            </span>
          </div>
        </article>
        <article class="panel" data-test="position-catalog">
          <div class="heading">
            <h3>岗位目录</h3>
            <small class="sub">只读核验视图 · 共 {{ positionTargets.length }} 个岗位</small>
          </div>
          <div class="dict-grid">
            <span v-for="t in positionTargets" :key="t.target_id" class="dict-chip">
              <strong>{{ t.target_name }}</strong> · <code>{{ t.target_code }}</code>
            </span>
          </div>
        </article>
      </div>
      <article class="panel">
        <div class="heading">
          <div>
            <h3>{{ editingScaleId ? `编辑测评套卷 #${editingScaleId}` : '新增自定义测评套卷' }}</h3>
            <p class="sub">支持自定义新增测评套卷、随时增删改题目与反向计分；修改或删减已作答套卷不会影响历史报告快照。</p>
          </div>
          <button v-if="editingScaleId" type="button" class="secondary" @click="resetScaleForm">切换为新建套卷</button>
        </div>
        <div class="grid3">
          <label>套卷编码（英文唯一）<input v-model="scaleForm.code" data-test="scale-code" :disabled="editingScaleId !== null" placeholder="如 CAREER_READY" /></label>
          <label>套卷名称<input v-model="scaleForm.name" data-test="scale-name" placeholder="如 求职准备度专项自测" /></label>
          <label>套卷类别
            <select v-model="scaleForm.kind">
              <option value="interest">职业兴趣（interest）</option>
              <option value="work_values">职业价值观（work_values）</option>
              <option value="trait">行为风格（trait）</option>
              <option value="custom">自定义专项（custom）</option>
            </select>
          </label>
          <label class="wide">套卷说明<input v-model="scaleForm.description" placeholder="向学生说明本套卷的适用场景与探索目的" /></label>
        </div>

        <div class="q-editor">
          <div class="heading">
            <h4>题目列表（共 {{ scaleForm.questions.length }} 题）</h4>
            <button type="button" data-test="add-question" class="secondary" @click="addQuestionRow">+ 新增一道题目</button>
          </div>
          <div v-for="(q, idx) in scaleForm.questions" :key="idx" class="q-row">
            <span class="q-idx">#{{ idx + 1 }}</span>
            <input v-model="q.dimension" class="dim-input" placeholder="所属维度（如 工程实践）" />
            <input v-model="q.prompt" class="prompt-input" placeholder="输入具体情境题干描述" />
            <label class="chk"><input v-model="q.reverse" type="checkbox" />反向计分</label>
            <button type="button" class="danger" @click="removeQuestionRow(idx)">删除</button>
          </div>
        </div>
        <div>
          <button type="button" data-test="save-scale" @click="saveScale">{{ editingScaleId ? '保存套卷修改' : '创建并发布套卷' }}</button>
        </div>
      </article>

      <article class="panel">
        <h3>现有测评套卷目录（共 {{ scales.length }} 套）</h3>
        <div v-for="s in scales" :key="s.scale_dict_id" class="list-row">
          <div>
            <strong>{{ s.name }}</strong>（<code>{{ s.code }}@{{ s.version }}</code> · {{ s.kind }} · v{{ s.version }} · {{ s.item_count }} 题 · {{ s.status === 'ACTIVE' ? '已启用' : '已停用/归档' }}）
            <p class="sub">{{ s.description || '无附加说明' }}</p>
          </div>
          <div class="head-ops">
            <button type="button" class="secondary" @click="startEditScale(s)">编辑题目</button>
            <button type="button" class="secondary" @click="toggleScaleStatus(s)">{{ s.status === 'ACTIVE' ? '停用' : '启用' }}</button>
            <button type="button" class="danger" @click="deleteScale(s)">删除套卷</button>
          </div>
        </div>
      </article>
    </template>

    <!-- System Admin: Users -->
    <template v-else-if="tab === 'users'">
      <article class="panel">
        <h3>全站用户账号与权限状态（共 {{ users.length }} 人）</h3>
        <p class="sub">可实时查看新注册的学生与导师账号，并执行停用、启用或解锁操作（所有变更写入审计日志）。</p>
        <div v-for="u in users" :key="u.user_id" class="list-row">
          <div>
            <strong>{{ u.real_name }}</strong>（账号 <code>{{ u.login_name }}</code> · {{ roleLabels[u.role_code] || u.role_code }} · 状态 {{ u.account_status }}）
            <p class="sub">用户 ID #{{ u.user_id }} {{ u.department ? `· 单位 ${u.department}` : '' }} · 连续失败 {{ u.failed_login_count || 0 }} 次</p>
          </div>
          <button type="button" class="secondary" @click="toggleUserStatus(u)">{{ u.account_status === 'ACTIVE' ? '停用账号' : '启用/解锁' }}</button>
        </div>
      </article>
    </template>

    <!-- System Admin: AI Config & Dicts -->
    <template v-else-if="tab === 'config'">
      <article class="panel">
        <div class="heading">
          <div><h3>AI 模型网关服务配置（OpenAI 兼容）</h3><p class="sub">API Key 掩码回显：<code>{{ aiConfig.api_key_masked || '未配置' }}</code> · 当前状态：{{ aiConfig.configured ? '已就绪' : '未配置（规则降级）' }}</p></div>
          <button type="button" :disabled="testingAi" @click="testAi">{{ testingAi ? '连通性检测中…' : '测试模型网关连通性' }}</button>
        </div>
        <p v-if="aiTestResult" :class="aiTestResult.ok ? 'ok' : 'err'">
          {{ aiTestResult.ok ? `✓ ${aiTestResult.message}（模型 ${aiTestResult.model}，耗时 ${aiTestResult.latency_ms}ms）` : `✗ 连通失败：${aiTestResult.message}` }}
        </p>
        <div class="grid3">
          <label>统一调用地址 (Base URL)<input v-model="aiEdit.base_url" /></label>
          <label>模型名称<input v-model="aiEdit.model_name" /></label>
          <label>温度 temperature (0–2)<input v-model.number="aiEdit.temperature" type="number" min="0" max="2" step="0.1" /></label>
          <label>核采样 top_p (0–1)<input v-model.number="aiEdit.top_p" type="number" min="0" max="1" step="0.05" /></label>
          <label>最大 Token (max_tokens ≥1)<input v-model.number="aiEdit.max_tokens" type="number" min="1" /></label>
          <label>频率惩罚 (-2–2)<input v-model.number="aiEdit.frequency_penalty" type="number" min="-2" max="2" step="0.1" /></label>
          <label>存在惩罚 (-2–2)<input v-model.number="aiEdit.presence_penalty" type="number" min="-2" max="2" step="0.1" /></label>
          <label>随机种子 seed（留空随机）<input v-model="aiEdit.seed" type="number" placeholder="可选整数" /></label>
          <label>超时（秒）<input v-model.number="aiEdit.timeout_seconds" type="number" min="5" max="600" /></label>
          <label class="wide">更新 API Key（留空保持不变）<input v-model="aiEdit.api_key" type="password" placeholder="sk-..." /></label>
        </div>
        <label class="chk"><input v-model="aiEdit.stream" type="checkbox" />默认启用 SSE 流式返回 (stream)</label>
        <div><button type="button" @click="saveAiConfig">保存 AI 运行参数</button></div>
      </article>

      <article class="panel">
        <h3>数据字典版本发布</h3>
        <div class="grid3">
          <select v-model="newDict.dict_type"><option value="COLLEGE">学院 (COLLEGE)</option><option value="MAJOR">专业 (MAJOR)</option><option value="INDUSTRY">行业 (INDUSTRY)</option><option value="SKILL">技能 (SKILL)</option></select>
          <input v-model="newDict.item_code" placeholder="编码，如 FIN" />
          <input v-model="newDict.item_name" placeholder="名称，如 金融学院" />
          <button type="button" @click="publishDict">发布新版本</button>
        </div>
        <div class="dict-grid">
          <span v-for="d in dicts" :key="d.dict_id" class="dict-chip">[{{ d.dict_type }}] {{ d.item_code }} · {{ d.item_name }} (v{{ d.version_no }})</span>
        </div>
      </article>
    </template>

    <!-- System Admin: Audit Log -->
    <article v-else class="panel">
      <h3>安全审计日志（仅系统管理员只读可见，每页 20 条，共 {{ auditTotal }} 条）</h3>
      <div class="audit-toolbar">
        <select v-model="auditAction" data-test="audit-action-filter" @change="fetchAudits(0)">
          <option value="">全部事件类型</option>
          <option v-for="code in auditActionOptions" :key="code" :value="code">{{ code }}</option>
        </select>
        <input
          v-model="auditKeyword"
          data-test="audit-keyword"
          placeholder="搜索动作、模块或对象关键词"
          @keyup.enter="fetchAudits(0)"
        />
        <button type="button" @click="fetchAudits(0)">筛选</button>
      </div>
      <div v-for="ev in audits" :key="ev.event_id" class="list-row" data-test="audit-row">
        <div>
          <strong>{{ ev.action_code }}</strong> · 模块 {{ ev.module_code || '-' }} · 结果 {{ ev.result }}
          <p class="sub">操作者 #{{ ev.actor_id || '-' }}（{{ ev.actor_role || '-' }}）· 对象 {{ ev.biz_type }}#{{ ev.biz_id }} · {{ ev.created_at }}</p>
        </div>
      </div>
      <p v-if="!audits.length" class="sub">暂无匹配的审计事件。</p>
      <div class="pager">
        <button type="button" class="secondary" :disabled="auditOffset === 0" data-test="audit-prev" @click="fetchAudits(auditOffset - auditLimit)">上一页</button>
        <span class="sub">第 {{ auditPage }} / {{ auditTotalPages }} 页（共 {{ auditTotal }} 条）</span>
        <button type="button" class="secondary" :disabled="auditOffset + auditLimit >= auditTotal" data-test="audit-next" @click="fetchAudits(auditOffset + auditLimit)">下一页</button>
      </div>
    </article>
  </section>
</template>

<style scoped>
.wrap { display: grid; gap: 1rem; }
.tabs { display: flex; gap: .5rem; flex-wrap: wrap; }
.tabs button { background: white; color: #334155; border: 1px solid #cbd5e1; box-shadow: none; }
.tabs button.active { background: #1e3a8a; color: white; border-color: #1e3a8a; }
.heading { display: flex; align-items: end; justify-content: space-between; gap: 1rem; flex-wrap: wrap; }
.head-ops { display: flex; gap: .5rem; flex-wrap: wrap; }
.heading span, .chart-title span { color: #2563eb; font-size: .72rem; font-weight: 800; letter-spacing: .13em; }
.heading h2, .chart-title h3 { margin: .25rem 0; }
.heading p, small, .sub { color: #64748b; }
.cards { display: grid; grid-template-columns: repeat(5, 1fr); gap: 1rem; }
.cards article { display: grid; gap: .25rem; padding: 1.25rem; background: white; }
.cards article > span { color: #64748b; }
.cards strong { color: #172554; font-size: 2rem; }
.grid2 { display: grid; grid-template-columns: repeat(2, 1fr); gap: 1rem; }
.grid3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: .75rem; align-items: end; }
.wide { grid-column: 1 / -1; }
label { display: grid; gap: .35rem; }
.chart-card, .export-card, .panel { padding: 1.5rem; background: white; display: grid; gap: .75rem; }
.chart-title { display: flex; align-items: end; justify-content: space-between; margin-bottom: .5rem; }
.bar-row { display: grid; grid-template-columns: 90px 1fr 42px; align-items: center; gap: .85rem; margin-top: .75rem; }
.track { height: 16px; overflow: hidden; border-radius: 999px; background: #e2e8f0; }
.track i { display: block; min-width: 3px; height: 100%; border-radius: inherit; transition: width .35s ease; }
.list-row { display: flex; justify-content: space-between; align-items: center; gap: 1rem; padding: .85rem; background: #f8fafc; border-radius: 10px; flex-wrap: wrap; }
.dict-grid { display: flex; flex-wrap: wrap; gap: .5rem; }
.dict-chip { padding: .35rem .65rem; background: #eff6ff; color: #1e3a8a; border-radius: 8px; font-size: .85rem; }
.q-editor { display: grid; gap: .6rem; padding: 1rem; background: #f8fafc; border-radius: 10px; }
.q-row { display: grid; grid-template-columns: 36px 150px 1fr auto auto; gap: .5rem; align-items: center; }
.q-idx { font-weight: 700; color: #475569; }
.chk { display: flex; align-items: center; gap: .3rem; font-size: .85rem; white-space: nowrap; }
.secondary { background: white; color: #334155; border: 1px solid #cbd5e1; box-shadow: none; }
.danger { background: #fee2e2; color: #b91c1c; box-shadow: none; }
.ok { color: #0f766e; font-weight: 700; }
.err { color: #b91c1c; font-weight: 700; }
.audit-toolbar { display: grid; grid-template-columns: 240px 1fr auto; gap: .6rem; align-items: center; }
.pager { display: flex; justify-content: space-between; align-items: center; gap: 1rem; padding-top: .5rem; }
@media (max-width: 960px) { .cards, .grid2, .grid3, .q-row, .audit-toolbar { grid-template-columns: 1fr; } }
</style>
