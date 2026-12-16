<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'

import { api } from '../../app/http'
import AsyncState from '../../shared/AsyncState.vue'

interface Scale {
  scale_dict_id: number
  code?: string
  name: string
  kind: string
  version: string
  description?: string
  item_count: number
  in_cooldown?: boolean
  cooldown_until?: string | null
  cooldown_remaining_days?: number
  latest_record_id?: number | null
}
const state = ref<'loading' | 'error' | 'empty' | 'ready'>('loading')
const scales = ref<Scale[]>([])
const tab = ref<'scales' | 'history' | 'preferences'>('scales')
const history = ref<any[]>([])
const prefSaved = ref('')
const prefForm = reactive({
  work_mode: 'TEAM',
  pace: 'STEADY',
  stability: 'MEDIUM',
  autonomy: 'MEDIUM',
  liked_courses: '',
  disliked_courses: '',
  self_reflection: '',
  revision_note: '整理当前工作偏好与自我探索反思',
  version: '1.0',
})

const kindLabels: Record<string, string> = {
  interest: '职业兴趣探索',
  work_values: '职业价值观探索',
  trait: '工作方式与行为风格',
  custom: '自定义专项测评',
}

async function load() {
  state.value = 'loading'
  try {
    scales.value = (await api.get('/scales')).data.data
    state.value = scales.value.length ? 'ready' : 'empty'
  } catch { state.value = 'error' }
}

async function openHistory() {
  tab.value = 'history'
  history.value = (await api.get('/assessments')).data.data || []
}

async function openPreferences() {
  tab.value = 'preferences'
  const res = (await api.get('/preferences')).data.data
  const pref = res.career_preference || {}
  prefForm.work_mode = pref.work_mode || 'TEAM'
  prefForm.pace = pref.pace || 'STEADY'
  prefForm.stability = pref.stability || 'MEDIUM'
  prefForm.autonomy = pref.autonomy || 'MEDIUM'
  prefForm.liked_courses = Array.isArray(pref.liked_courses) ? pref.liked_courses.join('、') : ''
  prefForm.disliked_courses = Array.isArray(pref.disliked_courses) ? pref.disliked_courses.join('、') : ''
  prefForm.self_reflection = res.self_reflection || ''
  prefForm.version = res.preference_version || '1.0'
}

async function savePreferences() {
  prefSaved.value = ''
  const split = (val: string) => val.split(/[、,，\s]+/).map((s) => s.trim()).filter(Boolean)
  const res = (await api.put('/preferences', {
    career_preference: {
      work_mode: prefForm.work_mode,
      pace: prefForm.pace,
      stability: prefForm.stability,
      autonomy: prefForm.autonomy,
      liked_courses: split(prefForm.liked_courses),
      disliked_courses: split(prefForm.disliked_courses),
    },
    self_reflection: prefForm.self_reflection || null,
    revision_note: prefForm.revision_note || '更新职业偏好',
  })).data.data
  prefForm.version = res.preference_version
  prefSaved.value = `偏好已保存（版本 ${res.preference_version}）`
}

onMounted(load)
</script>

<template>
  <section>
    <div class="head">
      <div>
        <h2>职业测评</h2>
        <p class="sub">职业测评与自我探索：提交后的测评结果将自动参与「目标库契合对照」与「DeepSeek 智能规划 / AI 生涯对话」，同时严格遵循非临床探索边界，不做心理诊断与职业定论。</p>
      </div>
      <div class="tabs">
        <button type="button" :class="{ active: tab === 'scales' }" @click="tab = 'scales'">测评量表</button>
        <button type="button" :class="{ active: tab === 'history' }" @click="openHistory">历史报告</button>
        <button type="button" :class="{ active: tab === 'preferences' }" @click="openPreferences">工作偏好与反思</button>
      </div>
    </div>

    <div v-if="tab === 'scales'">
      <AsyncState :state="state" empty="暂无可用测评" @retry="load">
        <div class="scale-grid">
          <article v-for="scale in scales" :key="scale.scale_dict_id" class="scale-card">
            <span class="kind">{{ kindLabels[scale.kind] || scale.kind }}</span>
            <h3>{{ scale.name }}</h3>
            <p v-if="scale.description" class="desc">{{ scale.description }}</p>
            <p class="meta">
              {{ scale.item_count }} 题 · 版本 {{ scale.version }}
              <template v-if="scale.code"> · <code>{{ scale.code }}@{{ scale.version }}</code></template>
            </p>
            <p v-if="scale.in_cooldown" class="cooldown-tip" data-test="cooldown-tip">
              90 天重测冷却中：剩余 {{ scale.cooldown_remaining_days }} 天（预计可于 {{ (scale.cooldown_until || '').slice(0, 10) }} 重测）
            </p>
            <div class="card-links">
              <RouterLink v-if="scale.in_cooldown && scale.latest_record_id" class="start-link" :to="`/assessment-reports/${scale.latest_record_id}`">查看最近报告 →</RouterLink>
              <RouterLink class="start-link" :to="`/assessments/${scale.scale_dict_id}`">{{ scale.in_cooldown ? '查看冷却提示 →' : '开始或继续作答 →' }}</RouterLink>
            </div>
          </article>
        </div>
        <p class="admin-tip">提示：系统管理员（<code>admin</code>）可在后台「测评套卷管理」中自定义新增套卷、增删改题目或下架套卷，变更会即时同步至此页面。</p>
      </AsyncState>
    </div>

    <div v-else-if="tab === 'history'" class="panel">
      <h3>历次测评记录</h3>
      <p v-if="!history.length" class="sub">暂无测评提交记录。</p>
      <article v-for="item in history" :key="item.record_id" class="hist-row">
        <div>
          <strong>记录 #{{ item.record_id }}</strong> · 版本 {{ item.scale_version }} · 状态：{{ item.record_status }}
          <p class="sub">进度 {{ item.progress_percent }}% · 提交时间 {{ item.submitted_at || '作答中' }}</p>
        </div>
        <RouterLink v-if="item.record_status === 'SUBMITTED'" class="start-link" :to="`/assessment-reports/${item.record_id}`">查看深度报告 →</RouterLink>
      </article>
    </div>

    <article v-else class="panel pref-form">
      <h3>工作环境偏好与自我反思（版本 {{ prefForm.version }}）</h3>
      <p class="sub">记录真实学习与实践体验中的偏好，系统将在目标比较与 DeepSeek 规划中结合参考，不会强行覆盖测评数据。</p>
      <div class="grid2">
        <label>协作方式偏好<select v-model="prefForm.work_mode"><option value="TEAM">团队协作</option><option value="HYBRID">混合模式</option><option value="INDEPENDENT">独立钻研</option></select></label>
        <label>工作节奏偏好<select v-model="prefForm.pace"><option value="STEADY">稳健节奏</option><option value="FAST">快节奏高挑战</option></select></label>
        <label>稳定性重视度<select v-model="prefForm.stability"><option value="HIGH">高</option><option value="MEDIUM">中</option><option value="LOW">低</option></select></label>
        <label>自主性重视度<select v-model="prefForm.autonomy"><option value="HIGH">高</option><option value="MEDIUM">中</option><option value="LOW">低</option></select></label>
        <label>喜欢的课程或活动<input v-model="prefForm.liked_courses" placeholder="如 算法设计、开源项目" /></label>
        <label>不喜欢的任务类型<input v-model="prefForm.disliked_courses" placeholder="如 重复填表" /></label>
      </div>
      <label>自我反思与实践复盘<textarea v-model="prefForm.self_reflection" rows="4" placeholder="写下你在课程项目、竞赛或实习中的真实感受" /></label>
      <label>本次修订说明<input v-model="prefForm.revision_note" /></label>
      <div class="actions"><button type="button" @click="savePreferences">保存偏好版本</button><span v-if="prefSaved" class="ok">{{ prefSaved }}</span></div>
    </article>
  </section>
</template>

<style scoped>
.head { display: flex; justify-content: space-between; align-items: end; gap: 1rem; margin-bottom: 1.25rem; flex-wrap: wrap; }
.head h2 { font-size: 36px; line-height: 1.25; margin: 0 0 .35rem; }
.sub, .meta { color: #64748b; }
.cooldown-tip { margin: 0; padding: .45rem .7rem; border-radius: 8px; background: #fef3c7; color: #92400e; font-size: .86rem; font-weight: 600; }
.card-links { display: flex; gap: 1rem; flex-wrap: wrap; }
.desc { color: #334155; font-size: .92rem; line-height: 1.6; margin: 0; }
.admin-tip { margin-top: 1rem; color: #64748b; font-size: .88rem; }
.tabs { display: flex; gap: .5rem; }
.tabs button { background: white; color: #334155; border: 1px solid #cbd5e1; box-shadow: none; }
.tabs button.active { background: #1e3a8a; color: white; border-color: #1e3a8a; }
.scale-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(290px, 1fr)); gap: 1rem; }
.scale-card { padding: 1.5rem; background: white; display: grid; gap: .6rem; align-content: start; }
.kind { color: #0d9488; font-size: .78rem; font-weight: 800; }
.start-link { display: inline-block; color: #2563eb; font-weight: 700; text-decoration: underline; }
.panel { padding: 1.5rem; background: white; display: grid; gap: 1rem; }
.hist-row { display: flex; justify-content: space-between; align-items: center; padding: 1rem; background: #f8fafc; }
.grid2 { display: grid; grid-template-columns: repeat(2, 1fr); gap: 1rem; }
label { display: grid; gap: .4rem; }
.actions { display: flex; align-items: center; gap: 1rem; }
.ok { color: #0f766e; font-weight: 700; }
</style>
