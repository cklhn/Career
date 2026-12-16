<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'

import { api } from '../../app/http'
import AsyncState from '../../shared/AsyncState.vue'

interface StudentProfile {
  student_no: string
  cohort_year: number
  college_code: string | null
  major_code: string | null
  grade_level: string | null
  degree_level: string
  gpa_value: number | null
  gpa_scale: number
  available_hours: number
  constraints: Record<string, unknown>
  experiences: Array<Record<string, unknown>>
  skills: Array<Record<string, unknown>>
  career_preference: Record<string, unknown>
  self_reflection: string | null
  contact_visibility: string
  consent_status: string
  profile_completeness: number
  content_version: number
  updated_at: string
}

const state = ref<'loading' | 'error' | 'ready'>('loading')
const error = ref('')
const saved = ref(false)
const metadata = reactive({ completeness: 0, version: 1, updatedAt: '' })
const newSkill = reactive({ name: '', level: 3 })
const newCity = ref('')
const form = reactive({
  college_code: '',
  major_code: '',
  grade_level: '',
  degree_level: 'BACHELOR',
  gpa_value: null as number | null,
  gpa_scale: 5,
  available_hours: 10,
  constraints: {} as Record<string, unknown>,
  experiences: [] as Array<Record<string, unknown>>,
  skills: [] as Array<Record<string, unknown>>,
  career_preference: {} as Record<string, unknown>,
  self_reflection: '',
  contact_visibility: 'MASKED',
  consent_status: 'PENDING',
})

function applyProfile(profile: StudentProfile) {
  Object.assign(form, profile)
  form.skills = Array.isArray(profile.skills) ? [...profile.skills] : []
  form.constraints = profile.constraints ? { ...profile.constraints } : {}
  const cities = form.constraints.preferred_cities
  newCity.value = Array.isArray(cities) ? cities.join('、') : ''
  metadata.completeness = profile.profile_completeness
  metadata.version = profile.content_version
  metadata.updatedAt = profile.updated_at
}

function addSkill() {
  if (!newSkill.name.trim()) return
  form.skills.push({ name: newSkill.name.trim(), level: Number(newSkill.level) })
  newSkill.name = ''
  newSkill.level = 3
}

function removeSkill(index: number) {
  form.skills.splice(index, 1)
}

async function load() {
  state.value = 'loading'
  try {
    const response = await api.get('/students/me/profile')
    applyProfile(response.data.data)
    state.value = 'ready'
  } catch {
    state.value = 'error'
  }
}

async function save() {
  saved.value = false
  error.value = ''
  const college = (form.college_code || '').trim()
  const major = (form.major_code || '').trim()
  const grade = (form.grade_level || '').trim()
  if (college.length > 50) {
    error.value = '院系长度不能超过 50 个字符'
    return
  }
  if (major.length > 50) {
    error.value = '专业长度不能超过 50 个字符'
    return
  }
  if (grade) {
    const match = grade.match(/^(\d+)级?$/)
    if (match) {
      const year = Number(match[1])
      const currentYear = new Date().getFullYear()
      if (match[1].length !== 4 || year < 2000 || year > currentYear) {
        error.value = `入学年份须在 2000 至 ${currentYear} 之间`
        return
      }
    }
  }
  if (form.available_hours < 1 || form.available_hours > 40) {
    error.value = '每周可用小时必须在 1–40 小时之间'
    return
  }
  const cities = newCity.value.split(/[、,，\s]+/).map((s) => s.trim()).filter(Boolean)
  form.constraints = { ...form.constraints, preferred_cities: cities }
  try {
    const response = await api.put('/students/me/profile', { ...form })
    applyProfile(response.data.data)
    saved.value = true
  } catch (err: any) {
    error.value =
      err?.response?.data?.message ||
      err?.response?.data?.detail?.[0]?.msg ||
      '保存失败，请核对档案输入范围'
  }
}

onMounted(load)
</script>

<template>
  <section>
    <header class="page-heading">
      <div><h2>个人档案</h2><p>用于生成与你实际情况一致的职业目标与行动计划。</p></div>
      <div class="metadata">档案完整度 {{ metadata.completeness }}% · 版本 {{ metadata.version }}</div>
    </header>
    <AsyncState :state="state" error="档案加载失败或当前账号无权访问" @retry="load">
      <form class="form-grid" @submit.prevent="save">
        <label>院系<input v-model="form.college_code" placeholder="如 计算机学院 或 CS" /></label>
        <label>专业<input v-model="form.major_code" data-test="major-code" placeholder="如 软件工程 或 SE" /></label>
        <label>年级<input v-model="form.grade_level" placeholder="如 2023 或 大四" /></label>
        <label>学历层次<select v-model="form.degree_level"><option value="BACHELOR">本科</option><option value="MASTER">硕士</option><option value="DOCTOR">博士</option></select></label>
        <label>GPA<input v-model.number="form.gpa_value" type="number" min="0" :max="form.gpa_scale" step="0.01" /></label>
        <label>GPA 满分<input v-model.number="form.gpa_scale" type="number" min="1" step="0.1" /></label>
        <label>每周可用小时<input v-model.number="form.available_hours" data-test="hours" type="number" min="1" max="40" step="0.5" /></label>
        <label>期望发展城市（逗号或顿号分隔）<input v-model="newCity" placeholder="如 上海、杭州、北京" /></label>

        <div class="wide skill-box">
          <strong>技能标签</strong>
          <div class="skill-tags">
            <span v-for="(s, idx) in form.skills" :key="idx" class="tag">
              {{ s.name }}（L{{ s.level }}）
              <button type="button" class="chip-del" @click="removeSkill(idx)">×</button>
            </span>
          </div>
          <div class="skill-add">
            <input v-model="newSkill.name" placeholder="添加技能，如 Python、SQL、Vue" />
            <select v-model.number="newSkill.level">
              <option :value="1">L1 入门</option>
              <option :value="2">L2 基础</option>
              <option :value="3">L3 熟练</option>
              <option :value="4">L4 精通</option>
            </select>
            <button type="button" class="secondary" @click="addSkill">添加技能</button>
          </div>
        </div>

        <label class="wide">自我反思<textarea v-model="form.self_reflection" rows="4" placeholder="记录你对课程、项目或职业方向的真实思考" /></label>
        <p v-if="error" role="alert" class="wide">{{ error }}</p>
        <div class="actions wide"><button type="submit">保存档案</button><span v-if="saved" role="status">已保存，版本 {{ metadata.version }}</span></div>
      </form>
    </AsyncState>
  </section>
</template>

<style scoped>
.page-heading { display: flex; justify-content: space-between; gap: 1rem; align-items: end; margin-bottom: 1.25rem; }
.page-heading h2 { margin: 0 0 .25rem; font-size: 36px; line-height: 1.25; } .page-heading p, .metadata { color: #64748b; }
.metadata { padding: .55rem .8rem; background: #ecfdf5; border-radius: 999px; white-space: nowrap; }
.form-grid { display: grid; max-width: 820px; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1rem; padding: 1.5rem; background: white; border-radius: 14px; border: 1px solid #dbe4f0; }
label { display: grid; gap: .4rem; color: #334155; font-size: 20px; font-weight: 600; }
label input, label select, label textarea { font-size: 16px; font-weight: 400; }
.wide { grid-column: 1 / -1; } .actions { display: flex; align-items: center; gap: 1rem; }
button[type="submit"] { background: #0d9488; }
.secondary { background: #e2e8f0; color: #1e293b; box-shadow: none; }
.skill-box { display: grid; gap: .6rem; padding: .9rem; background: #f8fafc; border-radius: 10px; }
.skill-tags { display: flex; flex-wrap: wrap; gap: .5rem; }
.tag { display: inline-flex; align-items: center; gap: .35rem; padding: .3rem .65rem; background: #dbeafe; color: #1e3a8a; border-radius: 999px; font-size: .88rem; }
.chip-del { min-height: auto; padding: 0 .35rem; background: transparent; color: #1e3a8a; box-shadow: none; }
.skill-add { display: grid; grid-template-columns: 1fr 140px auto; gap: .5rem; }
</style>
