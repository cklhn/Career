<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { api } from '../../app/http'
import EChartBox from '../../components/EChartBox.vue'

const tab = ref<'dashboard' | 'targets' | 'mentors' | 'config' | 'audit'>('dashboard')
const data = ref<any>({})
const exported = ref<any[]>([])
const notice = ref('')

// Tab 2: targets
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

// Tab 3: mentor relations
const relations = ref<any[]>([])
const relForm = reactive({ mentor_id: 1002, student_id: 1001, valid_to: '2027-12-31', purpose: '就业指导中心分配' })

// Tab 4: dicts, warning rules & DeepSeek AI config
const dicts = ref<any[]>([])
const warningRules = ref<any[]>([])
const newDict = reactive({ dict_type: 'COLLEGE', item_code: '', item_name: '', change_note: '' })
const aiConfig = ref<any>({})
const aiEdit = reactive({ base_url: '', model_name: '', temperature: 0.3, max_tokens: 2048, timeout_seconds: 45, api_key: '' })
const aiTestResult = ref<any>(null)
const testingAi = ref(false)

// Tab 5: audits
const audits = ref<any[]>([])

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

onMounted(async () => {
  data.value = (await api.get('/admin/dashboard')).data.data
})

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
  notice.value = ''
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
  notice.value = ''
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

async function openConfig() {
  tab.value = 'config'
  notice.value = ''
  const [dictRes, aiRes] = await Promise.all([api.get('/admin/dict'), api.get('/admin/ai-config')])
  const all = dictRes.data.data.items || []
  dicts.value = all.filter((x: any) => x.dict_type !== 'WARNING_RULE')
  warningRules.value = all.filter((x: any) => x.dict_type === 'WARNING_RULE')
  aiConfig.value = aiRes.data.data || {}
  aiEdit.base_url = aiConfig.value.base_url || ''
  aiEdit.model_name = aiConfig.value.model_name || ''
  aiEdit.temperature = aiConfig.value.temperature ?? 0.3
  aiEdit.max_tokens = aiConfig.value.max_tokens ?? 2048
  aiEdit.timeout_seconds = aiConfig.value.timeout_seconds ?? 45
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

async function toggleRule(rule: any) {
  const next = rule.status === 'ACTIVE' ? 'DISABLED' : 'ACTIVE'
  await api.put(`/admin/warning-rules/${rule.dict_id}`, { status: next })
  notice.value = `预警规则「${rule.item_name}」已切换为 ${next}`
  await openConfig()
}

async function saveAiConfig() {
  const body: Record<string, any> = {
    base_url: aiEdit.base_url,
    model_name: aiEdit.model_name,
    temperature: Number(aiEdit.temperature),
    max_tokens: Number(aiEdit.max_tokens),
    timeout_seconds: Number(aiEdit.timeout_seconds),
  }
  if (aiEdit.api_key.trim()) body.api_key = aiEdit.api_key.trim()
  aiConfig.value = (await api.put('/admin/ai-config', body)).data.data
  aiEdit.api_key = ''
  notice.value = 'AI 运行参数已更新（密钥不落日志、仅脱敏回显）'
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

async function openAudit() {
  tab.value = 'audit'
  notice.value = ''
  audits.value = (await api.get('/audit-events?limit=50')).data.data || []
}
</script>

<template>
  <section class="wrap">
    <div class="tabs">
      <button type="button" :class="{ active: tab === 'dashboard' }" @click="tab = 'dashboard'">统计大屏与导出</button>
      <button type="button" :class="{ active: tab === 'targets' }" @click="openTargets">岗位与院校库维护</button>
      <button type="button" :class="{ active: tab === 'mentors' }" @click="openMentors">导师关系分配</button>
      <button type="button" :class="{ active: tab === 'config' }" @click="openConfig">字典/预警与 AI 参数</button>
      <button type="button" :class="{ active: tab === 'audit' }" @click="openAudit">安全审计日志</button>
    </div>

    <p v-if="notice" class="ok">{{ notice }}</p>

    <template v-if="tab === 'dashboard'">
      <div class="heading">
        <div><span>OPERATIONS CENTER</span><h2>管理数据中心</h2><p>{{ data.metrics_definition || '核心运营数据均来自当前业务库。' }}</p></div>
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
      <article v-if="exported.length" class="export-card">
        <h3>脱敏学生数据（已记录审计日志）</h3>
        <p v-for="item in exported" :key="item.student_id">{{ item.student_no }} · {{ item.real_name }} · {{ item.major_code }} · 完整度 {{ item.profile_completeness ?? '-' }}%</p>
      </article>
    </template>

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
      <article class="panel">
        <h3>目标库目录（共 {{ targets.length }} 条）</h3>
        <div v-for="t in targets" :key="t.target_id" class="list-row">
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

    <template v-else-if="tab === 'config'">
      <article class="panel">
        <div class="heading">
          <div><h3>DeepSeek AI 模型服务配置</h3><p class="sub">API Key 掩码回显：<code>{{ aiConfig.api_key_masked || '未配置' }}</code> · 当前状态：{{ aiConfig.configured ? '已就绪' : '未配置（规则降级）' }}</p></div>
          <button type="button" :disabled="testingAi" @click="testAi">{{ testingAi ? '连通性检测中…' : '测试 DeepSeek 连通性' }}</button>
        </div>
        <p v-if="aiTestResult" :class="aiTestResult.ok ? 'ok' : 'err'">
          {{ aiTestResult.ok ? `✓ ${aiTestResult.message}（模型 ${aiTestResult.model}，耗时 ${aiTestResult.latency_ms}ms）` : `✗ 连通失败：${aiTestResult.message}` }}
        </p>
        <div class="grid3">
          <label>Base URL<input v-model="aiEdit.base_url" /></label>
          <label>模型名称<input v-model="aiEdit.model_name" /></label>
          <label>温度 (0–1.5)<input v-model.number="aiEdit.temperature" type="number" step="0.1" /></label>
          <label>最大 Token<input v-model.number="aiEdit.max_tokens" type="number" /></label>
          <label>超时（秒）<input v-model.number="aiEdit.timeout_seconds" type="number" /></label>
          <label>更新 API Key（留空保持不变）<input v-model="aiEdit.api_key" type="password" placeholder="sk-..." /></label>
        </div>
        <div><button type="button" @click="saveAiConfig">保存 AI 运行参数</button></div>
      </article>

      <article class="panel">
        <h3>帮扶提示与预警规则配置</h3>
        <div v-for="rule in warningRules" :key="rule.dict_id" class="list-row">
          <div>
            <strong>{{ rule.item_name }}</strong>（<code>{{ rule.item_code }}</code> · {{ rule.status }}）
            <p class="sub">规则参数：{{ JSON.stringify(rule.extra) }}</p>
          </div>
          <button type="button" class="secondary" @click="toggleRule(rule)">{{ rule.status === 'ACTIVE' ? '停用' : '启用' }}</button>
        </div>
      </article>

      <article class="panel">
        <h3>数据字典与量表版本发布</h3>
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

    <article v-else class="panel">
      <h3>安全审计日志（只读脱敏，最近 50 条）</h3>
      <div v-for="ev in audits" :key="ev.event_id" class="list-row">
        <div>
          <strong>{{ ev.action_code }}</strong> · 模块 {{ ev.module_code || '-' }} · 结果 {{ ev.result }}
          <p class="sub">操作者 #{{ ev.actor_id || '-' }}（{{ ev.actor_role || '-' }}）· 对象 {{ ev.biz_type }}#{{ ev.biz_id }} · {{ ev.created_at }}</p>
        </div>
      </div>
      <p v-if="!audits.length" class="sub">暂无审计事件。</p>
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
.list-row { display: flex; justify-content: space-between; align-items: center; gap: 1rem; padding: .85rem; background: #f8fafc; border-radius: 10px; }
.dict-grid { display: flex; flex-wrap: wrap; gap: .5rem; }
.dict-chip { padding: .35rem .65rem; background: #eff6ff; color: #1e3a8a; border-radius: 8px; font-size: .85rem; }
.secondary { background: white; color: #334155; border: 1px solid #cbd5e1; box-shadow: none; }
.ok { color: #0f766e; font-weight: 700; }
.err { color: #b91c1c; font-weight: 700; }
@media (max-width: 960px) { .cards, .grid2, .grid3 { grid-template-columns: 1fr; } }
</style>
