<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { api } from '../../app/http'
import EChartBox from '../../components/EChartBox.vue'

interface Candidate {
  item_id: string
  competency_code: string
  description: string
  demonstrated_level: number
  confidence?: number
  low_confidence?: boolean
  confirmed?: boolean
}
interface Evidence { item_id: string; competency_code: string; demonstrated_level: number; description: string }

const error = ref('')
const notice = ref('')
const resumeId = ref<string | number>('')
const fileName = ref('')
const parseProgress = ref<number | null>(null)
const parseStage = ref('')
const candidates = ref<Candidate[]>([])
const docConfirmed = ref<Candidate[]>([])
const evidence = ref<Evidence[]>([])
const profile = ref<any>(null)
const history = ref<any[]>([])
const compareFrom = ref<number | null>(null)
const compareTo = ref<number | null>(null)
const diffResult = ref<any>(null)

const competencyLabels: Record<string, string> = {
  programming: '编程开发',
  data_analysis: '数据分析',
  communication: '沟通协作',
  project_execution: '项目执行',
  research_analysis: '科研与算法分析',
  product_requirements: '产品需求分析',
}

const dimLabels: Record<string, string> = {
  professional_knowledge: '专业知识',
  practical_research: '实践研究',
  problem_solving: '问题解决',
  communication_collaboration: '沟通协作',
  self_management: '自我管理',
}

const radarOption = computed(() => {
  const scores = profile.value?.dimension_scores || {}
  const keys = Object.keys(dimLabels)
  return {
    tooltip: {},
    radar: {
      indicator: keys.map((k) => ({ name: dimLabels[k], max: 100 })),
    },
    series: [
      {
        type: 'radar',
        data: [
          {
            value: keys.map((k) => Number(scores[k]?.score ?? 0)),
            name: `画像版本 V${profile.value?.version_no || 1}`,
            areaStyle: { color: 'rgba(13, 148, 136, 0.25)' },
            lineStyle: { color: '#0d9488' },
          },
        ],
      },
    ],
  }
})

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

async function upload(event: Event) {
  error.value = ''
  notice.value = ''
  parseProgress.value = null
  parseStage.value = ''
  const file = (event.target as HTMLInputElement).files?.[0]
  if (!file) return
  if (!/\.(pdf|docx|md)$/i.test(file.name)) { error.value = '仅支持 PDF、DOCX 和 MD 文件'; return }
  if (file.size > 10_485_760) { error.value = '文件不能超过 10MB'; return }
  fileName.value = `${file.name} (${formatFileSize(file.size)})`
  parseProgress.value = 10
  parseStage.value = '上传中'
  const body = new FormData(); body.append('file', file)
  try {
    const response = await api.post('/resumes', body, {
      onUploadProgress: (progressEvent: any) => {
        if (progressEvent?.total) {
          const pct = Math.min(85, Math.max(10, Math.round((progressEvent.loaded / progressEvent.total) * 85)))
          parseProgress.value = pct
          parseStage.value = pct >= 85 ? '解析中' : '上传中'
        }
      },
    })
    parseProgress.value = 100
    parseStage.value = '解析完成'
    resumeId.value = response.data.data.document_id
    docConfirmed.value = []
    candidates.value = response.data.data.parsed_items.map((item: any) => ({
      ...item,
      demonstrated_level: item.demonstrated_level ?? 3,
      confirmed: false,
    }))
  } catch (err: any) {
    parseProgress.value = null
    parseStage.value = ''
    error.value = err?.response?.data?.message || '简历上传或解析失败，请稍后重试'
  }
}

async function confirm(candidate: Candidate) {
  error.value = ''
  notice.value = ''
  const confirmedItem: Candidate = { ...candidate, confirmed: true }
  const remaining = candidates.value.filter((item) => item !== candidate)
  const items = [
    ...docConfirmed.value.map((item) => ({ ...item, confirmed: true })),
    confirmedItem,
    ...remaining,
  ]
  await api.put(`/resumes/${resumeId.value}/items`, { items })
  await api.post(`/resumes/${resumeId.value}/confirm`)
  docConfirmed.value.push(confirmedItem)
  evidence.value.push(confirmedItem as Evidence)
  candidates.value = remaining
  notice.value = '该条能力证据已确认入库，全部核对后请点击「更新能力画像」刷新五维雷达图。'
}

async function confirmAll() {
  if (!candidates.value.length) return
  error.value = ''
  notice.value = ''
  const newlyConfirmed = candidates.value.map((item) => ({ ...item, confirmed: true }))
  const items = [
    ...docConfirmed.value.map((item) => ({ ...item, confirmed: true })),
    ...newlyConfirmed,
  ]
  await api.put(`/resumes/${resumeId.value}/items`, { items })
  await api.post(`/resumes/${resumeId.value}/confirm`)
  docConfirmed.value.push(...newlyConfirmed)
  evidence.value.push(...(newlyConfirmed as Evidence[]))
  candidates.value = []
  notice.value = '已全部确认入库，请点击「更新能力画像」生成最新画像版本。'
}

async function updateProfile() {
  error.value = ''
  notice.value = ''
  try {
    profile.value = (await api.post('/competency/profiles/recompute', { reason: 'RESUME_CONFIRMED' })).data.data
    notice.value = `能力画像已更新至版本 V${profile.value.version_no}，目标对照将立即引用最新证据。`
  } catch (err: any) {
    error.value = err?.response?.data?.message || '更新能力画像失败，请确认已覆盖至少 60% 维度'
  }
}

async function loadHistory() {
  history.value = (await api.get('/competency/profiles')).data.data || []
  if (history.value.length) {
    profile.value = history.value[history.value.length - 1]
    if (!evidence.value.length && Array.isArray(profile.value.evidence)) {
      evidence.value = profile.value.evidence
    }
    if (history.value.length >= 2) {
      compareFrom.value = history.value[0].version_no
      compareTo.value = history.value[history.value.length - 1].version_no
    }
  }
}

async function compareVersions() {
  if (!compareFrom.value || !compareTo.value) return
  diffResult.value = (
    await api.get('/competency/profiles/compare', {
      params: { from_version: compareFrom.value, to_version: compareTo.value },
    })
  ).data.data
}

onMounted(async () => {
  try {
    await loadHistory()
  } catch {
    // 首次尚未生成画像或离线单测环境静默跳过
  }
})
</script>

<template>
  <section class="wrap">
    <div class="head">
      <div>
        <h2>能力画像与证据</h2>
        <p class="sub">上传简历（支持 PDF / DOCX / MD，DeepSeek 自动抽取结构化经历）后逐条或批量核对确认，确认后的证据将直接用于五维雷达图与目标岗位能力对照。</p>
      </div>
      <button type="button" class="secondary" @click="loadHistory">刷新历史画像与版本对比</button>
    </div>

    <article class="upload-box">
      <input type="file" accept=".pdf,.docx,.md" @change="upload" />
      <span class="sub" data-test="file-name">{{ fileName || '未选择任何文件（仅支持 PDF、DOCX、MD，≤10MB）' }}</span>
      <div v-if="parseProgress !== null" class="progress-wrap">
        <span data-test="parse-progress">{{ parseStage }} {{ parseProgress }}%</span>
        <div class="progress-track"><i :style="{ width: `${parseProgress}%` }" /></div>
      </div>
      <p v-if="error" role="alert">{{ error }}</p>
      <p v-if="notice" class="ok">{{ notice }}</p>
    </article>

    <div v-if="candidates.length" class="draft-head">
      <h3>解析草稿（共 {{ candidates.length }} 条待核对）</h3>
      <button v-if="candidates.length > 1" type="button" @click="confirmAll">全部确认入库</button>
    </div>

    <article v-for="candidate in candidates" :key="candidate.item_id" class="candidate">
      <div class="cand-top">
        <strong>{{ competencyLabels[candidate.competency_code] || candidate.competency_code }}（{{ candidate.competency_code }}）</strong>
        <span v-if="candidate.low_confidence" class="warn-tag">低置信度 · 请重点核对</span>
      </div>
      <textarea v-model="candidate.description" data-test="candidate-description" />
      <div class="cand-actions">
        <label>能力分类
          <select v-model="candidate.competency_code">
            <option v-for="(label, code) in competencyLabels" :key="code" :value="code">{{ label }} ({{ code }})</option>
          </select>
        </label>
        <label>能力等级（1–4）<input v-model.number="candidate.demonstrated_level" type="number" min="1" max="4" /></label>
        <button data-test="confirm-evidence" @click="confirm(candidate)">确认创建证据</button>
      </div>
    </article>

    <article class="panel">
      <h3>已确认证据（{{ evidence.length }} 条）</h3>
      <ul v-if="evidence.length">
        <li v-for="item in evidence" :key="item.item_id">
          <strong>{{ competencyLabels[item.competency_code] || item.competency_code }}</strong>（L{{ item.demonstrated_level }}）· {{ item.description }} · 证据 {{ item.item_id }}
        </li>
      </ul>
      <p v-else class="sub">尚未确认新的证据条目。上传并确认简历条目后，目标岗位对照将自动匹配对应能力维度，不再显示“证据不足”。</p>
      <div><button data-test="update-profile" @click="updateProfile">更新能力画像</button></div>
    </article>

    <article v-if="profile" class="panel">
      <div class="head">
        <h3>画像版本 {{ profile.version_no }}</h3>
        <span class="sub">证据覆盖率：{{ profile.coverage_rate ?? 0 }}% · 证据数：{{ profile.evidence_count ?? 0 }}</span>
      </div>
      <div class="radar-grid">
        <EChartBox :option="radarOption" height="300px" />
        <div class="dim-list">
          <p v-for="(dimension, name) in profile.dimension_scores" :key="name">
            <strong>{{ dimLabels[String(name)] || name }}</strong>：{{ dimension.score ?? '证据不足' }}
            <small class="sub">（{{ dimension.evidence_count ?? 0 }} 条证据）</small>
          </p>
        </div>
      </div>
    </article>

    <article v-if="history.length >= 2" class="panel">
      <h3>画像版本对比</h3>
      <div class="cmp-row">
        <select v-model.number="compareFrom"><option v-for="h in history" :key="h.version_no" :value="h.version_no">版本 V{{ h.version_no }}</option></select>
        <span>对比</span>
        <select v-model.number="compareTo"><option v-for="h in history" :key="h.version_no" :value="h.version_no">版本 V{{ h.version_no }}</option></select>
        <button type="button" @click="compareVersions">查看差异</button>
      </div>
      <div v-if="diffResult" class="diff-box">
        <p>证据数量变化：{{ diffResult.evidence_count_change >= 0 ? '+' : '' }}{{ diffResult.evidence_count_change }}</p>
        <p v-for="(delta, dim) in diffResult.dimension_changes" :key="dim">
          {{ dimLabels[String(dim)] || dim }}：{{ delta.before ?? '证据不足' }} → {{ delta.after ?? '证据不足' }}
        </p>
      </div>
    </article>
  </section>
</template>

<style scoped>
.wrap { display: grid; gap: 1rem; }
.head, .draft-head { display: flex; justify-content: space-between; align-items: center; gap: 1rem; flex-wrap: wrap; }
.head h2 { font-size: 36px; line-height: 1.25; margin: 0 0 .35rem; }
.progress-wrap { display: grid; gap: .35rem; max-width: 420px; color: #0f766e; font-size: .9rem; font-weight: 600; }
.progress-track { height: 10px; border-radius: 999px; background: #e2e8f0; overflow: hidden; }
.progress-track i { display: block; height: 100%; background: #0d9488; transition: width .2s ease; }
[role="alert"] { color: #b91c1c; font-weight: 600; margin: 0; }
.sub { color: #64748b; }
.ok { color: #0f766e; font-weight: 700; margin: 0; }
.upload-box, .panel { padding: 1.25rem; background: white; display: grid; gap: .75rem; }
.candidate { display: grid; gap: .6rem; padding: 1rem; background: white; }
.cand-top { display: flex; justify-content: space-between; align-items: center; }
.warn-tag { padding: .2rem .6rem; border-radius: 999px; background: #fef3c7; color: #b45309; font-size: .8rem; font-weight: 700; }
.cand-actions { display: flex; gap: 1rem; align-items: end; flex-wrap: wrap; }
.cand-actions label { display: grid; gap: .3rem; }
.radar-grid { display: grid; grid-template-columns: 1.2fr 1fr; gap: 1rem; align-items: center; }
.cmp-row { display: flex; gap: .75rem; align-items: center; flex-wrap: wrap; }
.diff-box { padding: .9rem; background: #f8fafc; border-radius: 10px; }
.secondary { background: white; color: #334155; border: 1px solid #cbd5e1; box-shadow: none; }
</style>
