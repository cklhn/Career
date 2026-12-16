<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { api } from '../../app/http'
import TargetComparePage from './TargetComparePage.vue'

interface Target {
  target_id: number
  target_type?: string
  target_name: string
  category: string
  org_name?: string
  salary_range?: string
  location_scope?: string[]
  source_name: string
  verified_at: string
  is_stale?: boolean
  status: string
  materials?: any[]
  deadlines?: any[]
}

const keyword = ref('')
const targetType = ref('')
const targets = ref<Target[]>([])
const loaded = ref(false)
const selected = ref<string[]>([])
const comparison = ref<any[]>([])
const goal = ref<{ target_id: string | number; deadline: string; weekly_hours: number; constraints: string; is_primary: boolean }>({
  target_id: '', deadline: '', weekly_hours: 5, constraints: '', is_primary: true,
})
const goalSaved = ref(false)
const canCompare = computed(() => selected.value.length >= 2 && selected.value.length <= 3)

async function load() {
  const params: Record<string, string | undefined> = { keyword: keyword.value || undefined }
  if (targetType.value) params.target_type = targetType.value
  targets.value = (await api.get('/targets', { params })).data.data.items
  loaded.value = true
}

async function resetSearch() {
  keyword.value = ''
  targetType.value = ''
  await load()
}

function toggle(id: string, checked: boolean) {
  if (checked && selected.value.length < 3) selected.value.push(id)
  if (!checked) selected.value = selected.value.filter((item) => item !== id)
}

async function compare() {
  const params = new URLSearchParams()
  selected.value.forEach((id) => params.append('target_ids', id))
  comparison.value = (await api.get(`/targets/compare?${params.toString()}`)).data.data
  if (!goal.value.target_id) goal.value.target_id = comparison.value[0]?.target_id || ''
}

async function createGoal() {
  await api.post('/goals', {
    target_id: goal.value.target_id,
    target_date: goal.value.deadline,
    weekly_hours: Number(goal.value.weekly_hours),
    constraints: goal.value.constraints.trim() ? { note: goal.value.constraints.trim() } : null,
    is_primary: goal.value.is_primary,
  })
  goalSaved.value = true
}

onMounted(load)
</script>

<template>
  <section>
    <h2>职业目标探索</h2>
    <p class="sub">覆盖就业岗位与升学院校项目，支持按关键词筛选并对比要求差距。</p>
    <form class="search-bar" @submit.prevent="load">
      <select v-model="targetType" @change="load">
        <option value="">全部类型</option>
        <option value="POSITION">就业岗位</option>
        <option value="PROGRAM">升学院校项目</option>
      </select>
      <input v-model="keyword" placeholder="搜索岗位、院校或方向关键词" />
      <button type="submit">搜索</button>
    </form>
    <p class="sub">请选择 2–3 个目标进行并列比较（硬性门槛、可补足差距、未知项分区展示）。</p>

    <div class="cards">
      <label v-for="target in targets" :key="target.target_id" class="card-row">
        <input
          :data-test="`select-${target.target_id}`"
          type="checkbox"
          :checked="selected.includes(String(target.target_id))"
          :disabled="!selected.includes(String(target.target_id)) && selected.length >= 3"
          @change="toggle(String(target.target_id), ($event.target as HTMLInputElement).checked)"
        />
        <div class="card-info">
          <div class="card-head">
            <strong>{{ target.target_name }}</strong>
            <span class="type-pill">{{ target.target_type === 'PROGRAM' ? '升学项目' : '就业岗位' }}</span>
            <span v-if="target.is_stale" class="stale-badge" title="该岗位标准超过12个月未核验，请谨慎参考">数据待更新</span>
          </div>
          <span class="meta">
            {{ target.category }}
            <template v-if="target.org_name"> · {{ target.org_name }}</template>
            <template v-if="target.salary_range"> · {{ target.salary_range }}</template>
            · 来源 {{ target.source_name }} · 核验 {{ target.verified_at }}
          </span>
        </div>
      </label>
      <article v-if="loaded && !targets.length" class="empty-state" data-test="empty-targets">
        <p>未找到匹配的岗位或升学项目，请更换关键词重试。</p>
        <button type="button" class="secondary" @click="resetSearch">清空筛选条件</button>
      </article>
    </div>

    <button data-test="compare" :disabled="!canCompare" @click="compare">比较所选目标</button>

    <TargetComparePage v-if="comparison.length" :targets="comparison" />

    <form v-if="comparison.length" class="goal-form" @submit.prevent="createGoal">
      <h3>建立职业目标</h3>
      <label>目标
        <select v-model="goal.target_id" data-test="goal-target" required>
          <option v-for="target in comparison" :key="target.target_id" :value="target.target_id">{{ target.target_name }}</option>
        </select>
      </label>
      <label>目标定位
        <select v-model="goal.is_primary">
          <option :value="true">主目标（用于驱动 AI 智能规划）</option>
          <option :value="false">备选目标（纳入多路径对比）</option>
        </select>
      </label>
      <label>截止日期<input v-model="goal.deadline" data-test="goal-deadline" type="date" required /></label>
      <label>每周投入（小时）<input v-model.number="goal.weekly_hours" data-test="goal-hours" type="number" min="1" max="40" required /></label>
      <label>现实约束<textarea v-model="goal.constraints" placeholder="城市、课程、经济或时间限制" /></label>
      <button data-test="goal-submit">{{ goal.is_primary ? '保存为主目标' : '保存为备选目标' }}</button>
      <p v-if="goalSaved" class="ok">{{ goal.is_primary ? '主目标已保存' : '备选目标已保存' }}</p>
    </form>
  </section>
</template>

<style scoped>
h2 { font-size: 36px; line-height: 1.25; margin: 0 0 .35rem; }
.search-bar { display: flex; gap: .75rem; margin-bottom: .75rem; flex-wrap: wrap; }
.empty-state { padding: 1.5rem; background: white; text-align: center; color: #475569; display: grid; gap: .75rem; justify-items: center; }
.secondary { background: white; color: #334155; border: 1px solid #cbd5e1; box-shadow: none; }
.search-bar input { flex: 1; min-width: 220px; }
.sub { color: #64748b; }
.cards { display: grid; gap: .75rem; margin: 1rem 0; }
.card-row { display: flex; gap: 1rem; align-items: start; padding: 1rem; background: white; border: 1px solid #dbe4f0; border-radius: 12px; cursor: pointer; }
.card-info { display: grid; gap: .35rem; flex: 1; }
.card-head { display: flex; align-items: center; gap: .6rem; flex-wrap: wrap; }
.type-pill { padding: .15rem .55rem; border-radius: 999px; background: #eff6ff; color: #1d4ed8; font-size: .78rem; font-weight: 700; }
.stale-badge { padding: .15rem .55rem; border-radius: 999px; background: #fef3c7; color: #b45309; font-size: .78rem; font-weight: 700; }
.meta { color: #64748b; font-size: .9rem; }
.goal-form { display: grid; gap: .75rem; margin-top: 1.25rem; padding: 1.25rem; background: white; border: 1px solid #dbe4f0; border-radius: 14px; }
.goal-form label { display: grid; gap: .35rem; }
.ok { color: #0f766e; font-weight: 700; }
</style>
