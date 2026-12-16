<script setup lang="ts">
import { AxiosError } from 'axios'
import { onMounted, reactive, ref } from 'vue'

import { api } from '../../app/http'

const state = ref<'loading' | 'ready' | 'forbidden' | 'error'>('loading')
const saved = ref(false)
const form = reactive({ consent_status: 'PENDING', contact_visibility: 'MASKED' })

const showGrants = ref(false)
const relations = ref<any[]>([])
const grantMsg = ref('')
const grantErr = ref('')
const mentorName = ref('')
const mentorLookupErr = ref('')
const validMin = ref('')
const validMax = ref('')
const newGrant = reactive({
  mentor_identifier: 'T20260001',
  valid_to: '',
  purpose: '毕业职业规划指导',
  scopeProfile: true,
  scopePlan: true,
})

function formatLocalDateTime(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

function initValidityBounds() {
  const now = new Date()
  now.setSeconds(0, 0)
  const def = new Date(now)
  def.setDate(def.getDate() + 7)
  def.setHours(23, 59, 0, 0)
  const max = new Date(now)
  max.setDate(max.getDate() + 365)
  max.setHours(23, 59, 0, 0)
  validMin.value = formatLocalDateTime(now)
  validMax.value = formatLocalDateTime(max)
  if (!newGrant.valid_to) {
    newGrant.valid_to = formatLocalDateTime(def)
  }
}

async function lookupMentor() {
  mentorName.value = ''
  mentorLookupErr.value = ''
  const ident = newGrant.mentor_identifier.trim()
  if (!ident) return
  try {
    const res = (await api.get('/mentor-relations/lookup', { params: { identifier: ident } })).data.data
    mentorName.value = res.real_name || res.identifier
  } catch {
    mentorLookupErr.value = '未找到对应工号或 ID 的有效导师'
  }
}

async function load() {
  state.value = 'loading'
  try {
    const response = await api.get('/students/me/profile')
    form.consent_status = response.data.data.consent_status
    form.contact_visibility = response.data.data.contact_visibility
    state.value = 'ready'
  } catch (error) {
    state.value = error instanceof AxiosError && error.response?.status === 403 ? 'forbidden' : 'error'
  }
}

async function save() {
  saved.value = false
  const response = await api.put('/students/me/profile', {
    consent_status: form.consent_status,
    contact_visibility: form.contact_visibility,
  })
  form.consent_status = response.data.data.consent_status
  form.contact_visibility = response.data.data.contact_visibility
  saved.value = true
}

async function loadRelations() {
  showGrants.value = true
  initValidityBounds()
  relations.value = (await api.get('/mentor-relations')).data.data || []
}

async function createGrant() {
  grantMsg.value = ''
  grantErr.value = ''
  const scopes: string[] = []
  const cats: string[] = []
  if (newGrant.scopeProfile) { scopes.push('PROFILE_READ'); cats.push('PROFILE') }
  if (newGrant.scopePlan) { scopes.push('PLAN_READ'); cats.push('PLAN') }
  if (!scopes.length) { grantErr.value = '请至少选择一项授权范围'; return }
  const normalizedValidTo = newGrant.valid_to ? newGrant.valid_to.slice(0, 10) : null
  try {
    await api.post('/mentor-relations/student-grant', {
      mentor_identifier: newGrant.mentor_identifier.trim(),
      valid_to: normalizedValidTo,
      access_scopes: scopes,
      data_categories: cats,
      purpose: newGrant.purpose,
    })
    grantMsg.value = '导师授权已创建'
    await loadRelations()
  } catch (err: any) {
    grantErr.value = err?.response?.data?.message || '创建授权失败，请核对导师 ID 与有效期'
  }
}

async function toggleConsent(item: any, status: 'ACTIVE' | 'REVOKED') {
  grantMsg.value = ''
  await api.patch(`/mentor-relations/${item.relation_id}/consent`, {
    consent_status: status,
    reason: status === 'REVOKED' ? '学生主动撤回导师访问授权' : '学生重新恢复授权',
  })
  grantMsg.value = status === 'REVOKED' ? '已撤销授权，导师已失去访问权限' : '已恢复授权'
  await loadRelations()
}

onMounted(load)
</script>

<template>
  <section>
    <h2>隐私与导师授权</h2>
    <p class="lead">系统仅在最小必要范围内使用档案数据；导师访问还必须同时满足有效关系、数据范围和授权期限，学生可随时撤销。</p>
    <p v-if="state === 'loading'">正在加载隐私设置…</p>
    <p v-else-if="state === 'forbidden'" role="alert">当前账号无权访问学生隐私设置。</p>
    <p v-else-if="state === 'error'" role="alert">隐私设置加载失败，请稍后重试。</p>
    <template v-else>
      <form class="card" @submit.prevent="save">
        <label>数据使用授权
          <select v-model="form.consent_status" data-test="consent-status">
            <option value="GRANTED">已授权</option><option value="PENDING">待确认</option><option value="REVOKED">已撤回</option>
          </select>
          <small>撤回后不会新增基于档案的共享或分析，但依法留存的审计记录不受影响。</small>
        </label>
        <label>联系方式可见性
          <select v-model="form.contact_visibility" data-test="contact-visibility">
            <option value="MASKED">脱敏显示</option><option value="PRIVATE">仅本人可见</option><option value="AUTHORIZED">授权导师可见</option>
          </select>
          <small>建议保持“脱敏显示”，仅在确有协同需要时扩大范围。</small>
        </label>
        <div><button type="submit">保存隐私设置</button><span v-if="saved" role="status">隐私设置已保存</span></div>
      </form>

      <article class="grants-panel">
        <div class="grants-head">
          <div>
            <h3>导师关系与授权清单</h3>
            <p class="lead">可按导师工号创建授权，或一键撤销已生效的导师访问权限。</p>
          </div>
          <button type="button" data-test="load-grants" @click="loadRelations">{{ showGrants ? '刷新授权列表' : '管理导师授权' }}</button>
        </div>

        <div v-if="showGrants" class="grants-body">
          <div class="grant-create">
            <label class="grant-label">导师 ID
              <input
                v-model="newGrant.mentor_identifier"
                data-test="mentor-identifier"
                placeholder="如 T20260001"
                @blur="lookupMentor"
              />
              <small v-if="mentorName" class="ok" data-test="mentor-name">导师姓名：{{ mentorName }}</small>
              <small v-else-if="mentorLookupErr" class="warn">{{ mentorLookupErr }}</small>
            </label>
            <label class="grant-label">有效期至
              <input
                v-model="newGrant.valid_to"
                data-test="valid-to"
                type="datetime-local"
                :min="validMin"
                :max="validMax"
              />
            </label>
            <label class="wide">授权用途<input v-model="newGrant.purpose" /></label>
            <div class="checks">
              <label class="inline"><input v-model="newGrant.scopeProfile" type="checkbox" /> 能力画像与档案</label>
              <label class="inline"><input v-model="newGrant.scopePlan" type="checkbox" /> 规划方案与周报</label>
            </div>
            <button type="button" data-test="create-grant" @click="createGrant">创建导师授权</button>
          </div>
          <p v-if="grantErr" role="alert">{{ grantErr }}</p>
          <p v-if="grantMsg" class="ok">{{ grantMsg }}</p>

          <div v-if="relations.length" class="grant-list">
            <div v-for="item in relations" :key="item.relation_id" class="grant-item">
              <div>
                <strong>导师 ID {{ item.mentor_id }}</strong> · 授权状态：<span :class="item.consent_status === 'ACTIVE' ? 'ok' : 'warn'">{{ item.consent_status }}</span>
                <p>范围：{{ (item.access_scopes || []).join('、') }} · 有效期至：{{ item.valid_to || '长期' }} · 版本 {{ item.consent_version }}</p>
              </div>
              <div>
                <button v-if="item.consent_status === 'ACTIVE'" type="button" class="danger" @click="toggleConsent(item, 'REVOKED')">撤销授权</button>
                <button v-else type="button" @click="toggleConsent(item, 'ACTIVE')">重新授权</button>
              </div>
            </div>
          </div>
          <p v-else class="lead">当前暂无导师授权记录。</p>
        </div>
      </article>
    </template>
  </section>
</template>

<style scoped>
h2 { margin: 0 0 .5rem; font-size: 36px; line-height: 1.25; }
.lead { max-width: 760px; color: #64748b; line-height: 1.7; }
.card { display: grid; max-width: 820px; gap: 1.2rem; margin-top: 1.25rem; padding: 1.5rem; background: white; border: 1px solid #dbe4f0; border-radius: 14px; }
label { display: grid; gap: .5rem; }
.grant-label { font-size: 20px; font-weight: 600; color: #172554; align-content: start; }
.grant-label input { font-size: 16px; font-weight: 400; }
.grant-label small { font-size: 13px; }
.wide { grid-column: 1 / -1; }
small { color: #64748b; line-height: 1.5; }
button[type="submit"] { background: #0d9488; margin-right: 1rem; }
.grants-panel { max-width: 820px; margin-top: 1.5rem; padding: 1.5rem; background: white; }
.grants-head { display: flex; justify-content: space-between; align-items: center; gap: 1rem; }
.grants-body { margin-top: 1rem; display: grid; gap: 1rem; }
.grant-create { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .85rem; padding: 1rem; background: #f8fafc; border-radius: 10px; }
.checks { grid-column: 1 / -1; display: flex; gap: 1.5rem; }
.inline { display: inline-flex; align-items: center; gap: .4rem; }
.grant-list { display: grid; gap: .75rem; }
.grant-item { display: flex; justify-content: space-between; align-items: center; gap: 1rem; padding: 1rem; border: 1px solid #e2e8f0; border-radius: 10px; }
.ok { color: #0f766e; font-weight: 700; }
.warn { color: #b45309; font-weight: 700; }
.danger { background: #dc2626; }
</style>
