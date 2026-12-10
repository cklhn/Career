<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'

import { api } from '../../app/http'

const versions = ref<any[]>([])
const replanningId = ref<number | null>(null)
const form = reactive({ change_reason: '', change_reason_code: 'STUDENT_EDIT', weekly_hours: 8 })
const message = ref('')
const busy = ref(false)

async function load() {
  versions.value = (await api.get('/plans')).data.data.items
}

async function submitReplan(planId: number) {
  if (!form.change_reason.trim()) return
  busy.value = true
  message.value = ''
  try {
    await api.post(`/plans/${planId}/replan`, {
      change_reason: form.change_reason.trim(),
      change_reason_code: form.change_reason_code,
      weekly_hours: Number(form.weekly_hours),
    })
    replanningId.value = null
    form.change_reason = ''
    message.value = '已生成新版本重规划草案（历史已完成任务与打卡均保留），确认后可激活。'
    await load()
  } finally {
    busy.value = false
  }
}

async function activateVersion(planId: number) {
  await api.post(`/plans/${planId}/activate`, {}, { headers: { 'Idempotency-Key': crypto.randomUUID() } })
  message.value = '新版本规划已激活，旧版本已自动归档。'
  await load()
}

onMounted(load)
</script>

<template>
  <section class="wrap">
    <div class="head">
      <div><h2>计划版本历史与动态重规划</h2><p class="sub">每次调整都会生成新版本并保留变更原因，绝不静默覆盖旧方案或已完成的打卡流水。</p></div>
      <RouterLink class="back" to="/planning">返回智能规划</RouterLink>
    </div>
    <p v-if="message" class="ok">{{ message }}</p>
    <p v-if="!versions.length" class="sub">暂无计划版本</p>
    <article v-for="item in versions" :key="item.plan_id" class="card">
      <div class="row">
        <div>
          <strong>版本 {{ item.version_no }}</strong> · <span class="pill">{{ item.plan_status }}</span>
          <span v-if="item.is_current" class="pill active">当前生效</span>
          <h3>{{ item.plan_content?.title || '职业成长规划' }}</h3>
          <p class="sub">{{ item.plan_content?.summary }}</p>
          <p v-if="item.change_reason" class="reason">变更原因：{{ item.change_reason }}</p>
        </div>
        <div class="actions">
          <button v-if="item.plan_status === 'DRAFT'" type="button" @click="activateVersion(item.plan_id)">激活此版本</button>
          <button type="button" class="secondary" @click="replanningId = replanningId === item.plan_id ? null : item.plan_id">基于此版重规划</button>
        </div>
      </div>

      <div v-if="replanningId === item.plan_id" class="replan-box">
        <label>调整原因分类
          <select v-model="form.change_reason_code">
            <option value="STUDENT_EDIT">时间/课业安排调整</option>
            <option value="PROFILE_CHANGED">能力画像更新</option>
            <option value="GOAL_CHANGED">目标方向微调</option>
            <option value="MENTOR_ADVICE">采纳导师建议</option>
          </select>
        </label>
        <label>调整后每周可用小时<input v-model.number="form.weekly_hours" type="number" min="1" max="168" /></label>
        <label>变更原因说明<textarea v-model="form.change_reason" placeholder="例如：毕业设计开题占用时间，需压缩每周工时并保留核心任务" /></label>
        <button type="button" :disabled="busy" @click="submitReplan(item.plan_id)">{{ busy ? '重规划生成中…' : '生成新版本草案' }}</button>
      </div>
    </article>
  </section>
</template>

<style scoped>
.wrap { display: grid; gap: 1rem; }
.head { display: flex; justify-content: space-between; align-items: end; gap: 1rem; }
.sub { color: #64748b; }
.back { color: #2563eb; font-weight: 700; }
.card { padding: 1.25rem; background: white; display: grid; gap: .75rem; }
.row { display: flex; justify-content: space-between; gap: 1rem; align-items: start; flex-wrap: wrap; }
.actions { display: flex; gap: .5rem; }
.pill { padding: .2rem .55rem; border-radius: 999px; background: #e2e8f0; font-size: .8rem; font-weight: 700; }
.pill.active { background: #ccfbf1; color: #0f766e; margin-left: .4rem; }
.reason { color: #b45309; font-weight: 600; }
.replan-box { padding: 1rem; background: #f8fafc; border-radius: 10px; display: grid; gap: .6rem; }
label { display: grid; gap: .35rem; }
.secondary { background: white; color: #334155; border: 1px solid #cbd5e1; box-shadow: none; }
.ok { color: #0f766e; font-weight: 700; }
</style>
