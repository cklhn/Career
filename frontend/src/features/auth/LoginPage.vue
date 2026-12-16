<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import { api } from '../../app/http'
import { useSessionStore } from '../../app/session'

const mode = ref<'login' | 'register'>('login')
const identifier = ref('')
const password = ref('')
const identifierInput = ref<HTMLInputElement | null>(null)
const passwordInput = ref<HTMLInputElement | null>(null)
const identifierError = ref('')
const passwordError = ref('')
const showPassword = ref(false)
const submitting = ref(false)
const errorMessage = ref('')
const showReset = ref(false)
const resetMsg = ref('')
const resetError = ref('')
const resetForm = reactive({ identifier: '', verification_value: '', new_password: '' })

const regSubmitting = ref(false)
const regError = ref('')
const regForm = reactive({
  role: 'student' as 'student' | 'mentor',
  identifier: '',
  real_name: '',
  password: '',
  confirm_password: '',
  verification_value: '',
  department: '计算机与软件学院',
})

const session = useSessionStore()
const router = useRouter()

function validateIdentifier() {
  const len = identifier.value.length
  const msg = len > 32 ? `学号或账号最多 32 个字符（当前 ${len}/32）` : ''
  identifierError.value = msg
  identifierInput.value?.setCustomValidity(msg)
}

function validatePassword() {
  const len = password.value.length
  const msg = len > 0 && len < 8 ? '密码长度不能少于 8 位' : ''
  passwordError.value = msg
  passwordInput.value?.setCustomValidity(msg)
}

function redirectByRole() {
  const destination = session.role === 'student'
    ? '/'
    : ['mentor', 'counselor'].includes(session.role ?? '') ? '/mentor' : '/admin'
  return router.push(destination)
}

async function submit() {
  submitting.value = true
  errorMessage.value = ''
  try {
    await session.login(identifier.value, password.value)
    await redirectByRole()
  } catch {
    errorMessage.value = '登录失败，请检查账号或密码'
  } finally {
    submitting.value = false
  }
}

async function submitRegister() {
  regError.value = ''
  const id = regForm.identifier.trim()
  const name = regForm.real_name.trim()
  const verify = regForm.verification_value.trim()
  if (!id || id.length < 3 || !/^[A-Za-z0-9_.-]+$/.test(id)) {
    regError.value = '学号/工号需为 3–64 位字母、数字或短横线'
    return
  }
  if (!name || name.length < 2) {
    regError.value = '请输入真实姓名（至少 2 个字）'
    return
  }
  if (regForm.password.length < 8 || !/[A-Za-z]/.test(regForm.password) || !/\d/.test(regForm.password)) {
    regError.value = '密码长度至少 8 位，且需同时包含字母和数字'
    return
  }
  if (regForm.password !== regForm.confirm_password) {
    regError.value = '两次输入的密码不一致'
    return
  }
  if (!verify || verify.length < 4) {
    regError.value = '请设置至少 4 位的密码找回校验码（如出生日期 2005-05-01）'
    return
  }
  regSubmitting.value = true
  try {
    await session.register({
      role: regForm.role,
      identifier: id,
      real_name: name,
      password: regForm.password,
      verification_value: verify,
      department: regForm.role === 'mentor' ? regForm.department.trim() || undefined : undefined,
    })
    await redirectByRole()
  } catch (err: any) {
    regError.value = err?.response?.data?.message || '注册失败，该学号或工号可能已存在'
  } finally {
    regSubmitting.value = false
  }
}

async function submitReset() {
  resetMsg.value = ''
  resetError.value = ''
  try {
    await api.post('/auth/password/reset', {
      identifier: resetForm.identifier.trim(),
      verification_value: resetForm.verification_value.trim(),
      new_password: resetForm.new_password,
    })
    resetMsg.value = '密码已重置，请使用新密码登录。'
    resetForm.new_password = ''
  } catch {
    resetError.value = '校验信息不正确或密码长度不足 8 位，请核对后重试。'
  }
}
</script>

<template>
  <section class="login-card">
    <div class="mode-tabs">
      <button type="button" data-test="tab-login" :class="{ active: mode === 'login' }" @click="mode = 'login'">账号登录</button>
      <button type="button" data-test="tab-register" :class="{ active: mode === 'register' }" @click="mode = 'register'">学生 / 导师注册</button>
    </div>

    <template v-if="mode === 'login'">
      <h2>登录职业规划系统</h2>
      <p class="hint">演示账号：学生 20260001、导师 T20260001、就业中心 E20260001、系统管理员 admin；统一密码 Demo!2026。</p>
      <form class="login-form" @submit.prevent="submit">
        <label>学号或账号
          <input
            ref="identifierInput"
            v-model="identifier"
            data-test="identifier"
            autocomplete="username"
            required
            placeholder="请输入学号或工号"
            @input="validateIdentifier"
            @blur="validateIdentifier"
          />
          <small v-if="identifierError" class="field-error" data-test="identifier-error">{{ identifierError }}</small>
        </label>
        <label>密码
          <div class="pwd-row">
            <input
              ref="passwordInput"
              v-model="password"
              data-test="password"
              :type="showPassword ? 'text' : 'password'"
              minlength="8"
              required
              autocomplete="current-password"
              placeholder="请输入密码"
              @input="validatePassword"
              @blur="validatePassword"
            />
            <button type="button" class="toggle-btn" @click="showPassword = !showPassword">{{ showPassword ? '隐藏' : '显示' }}</button>
          </div>
          <small v-if="passwordError" class="field-error" data-test="password-error">{{ passwordError }}</small>
        </label>
        <p v-if="errorMessage" role="alert">{{ errorMessage }}</p>
        <button :disabled="submitting" type="submit">{{ submitting ? '登录中…' : '登录' }}</button>
      </form>
      <div class="reset-toggle">
        <button type="button" class="link-btn" @click="showReset = !showReset">{{ showReset ? '收起重置密码' : '忘记密码？重置密码' }}</button>
      </div>
      <div v-if="showReset" class="reset-box">
        <h3>重置账号密码</h3>
        <p class="hint">演示恢复校验值：学生 `2004-01-01`，导师 `MENTOR-2026`，就业中心 `EMPLOY-2026`，管理员 `ADMIN-RESET`。</p>
        <label>学号或账号<input v-model="resetForm.identifier" placeholder="如 20260001" /></label>
        <label>身份校验码<input v-model="resetForm.verification_value" placeholder="如 2004-01-01" /></label>
        <label>新密码（至少 8 位）<input v-model="resetForm.new_password" type="password" placeholder="请输入新密码" /></label>
        <p v-if="resetError" role="alert">{{ resetError }}</p>
        <p v-if="resetMsg" class="ok">{{ resetMsg }}</p>
        <button type="button" @click="submitReset">确认重置密码</button>
      </div>
    </template>

    <template v-else>
      <h2>新用户注册</h2>
      <p class="hint">仅开放学生与职业导师/辅导员自主注册（管理账号由校级统一分配）。注册成功后将自动登录并初始化工作台。</p>
      <div class="role-switch">
        <button type="button" data-test="role-student" :class="{ active: regForm.role === 'student' }" @click="regForm.role = 'student'">我是学生</button>
        <button type="button" data-test="role-mentor" :class="{ active: regForm.role === 'mentor' }" @click="regForm.role = 'mentor'">我是职业导师</button>
      </div>
      <form data-test="register-form" @submit.prevent="submitRegister">
        <label>{{ regForm.role === 'student' ? '学号（登录账号）' : '工号（登录账号）' }}
          <input v-model="regForm.identifier" data-test="reg-identifier" :placeholder="regForm.role === 'student' ? '如 20260099' : '如 T20260099'" />
        </label>
        <label>真实姓名
          <input v-model="regForm.real_name" data-test="reg-name" placeholder="请输入姓名" />
        </label>
        <label v-if="regForm.role === 'mentor'">所属院系/单位
          <input v-model="regForm.department" data-test="reg-dept" placeholder="如 计算机与软件学院 / 就业指导中心" />
        </label>
        <label>设置密码（至少 8 位，含字母与数字）
          <input v-model="regForm.password" data-test="reg-password" type="password" autocomplete="new-password" placeholder="如 Career!2026" />
        </label>
        <label>确认密码
          <input v-model="regForm.confirm_password" data-test="reg-confirm" type="password" autocomplete="new-password" placeholder="再次输入密码" />
        </label>
        <label>密码找回校验码（用于日后重置密码）
          <input v-model="regForm.verification_value" data-test="reg-verify" placeholder="例如出生日期 2005-05-01 或个人口令" />
        </label>
        <p v-if="regError" role="alert">{{ regError }}</p>
        <button :disabled="regSubmitting" data-test="reg-submit" type="submit">{{ regSubmitting ? '提交注册中…' : '立即注册并进入系统' }}</button>
      </form>
    </template>
  </section>
</template>

<style scoped>
.login-card { width: min(830px, calc(100% - 2rem)); margin: 2.5rem auto; padding: 2.5rem; border-radius: 16px; background: white; box-shadow: 0 16px 40px #1e3a8a1f; }
.login-card h2 { font-size: 36px; margin: 0 0 .5rem; line-height: 1.25; }
.login-form label { font-size: 20px; font-weight: 600; color: #172554; }
.login-form input, .login-form .toggle-btn { font-size: 16px; font-weight: 400; }
.field-error { color: #b91c1c; font-size: 14px; font-weight: 500; }
.mode-tabs { display: grid; grid-template-columns: 1fr 1fr; gap: .5rem; margin-bottom: 1.25rem; }
.mode-tabs button, .role-switch button { background: #f1f5f9; color: #334155; box-shadow: none; font-weight: 700; }
.mode-tabs button.active { background: #1e3a8a; color: white; }
.role-switch { display: grid; grid-template-columns: 1fr 1fr; gap: .5rem; margin-top: .75rem; }
.role-switch button.active { background: #0d9488; color: white; }
.hint { color: #64748b; line-height: 1.6; font-size: .9rem; }
form, label { display: grid; gap: .5rem; }
form { gap: .9rem; margin-top: 1rem; }
.grid3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: .5rem; }
.pwd-row { display: grid; grid-template-columns: 1fr auto; gap: .5rem; }
.toggle-btn { background: #f1f5f9; color: #334155; box-shadow: none; padding: 0 .9rem; }
button[type="submit"] { background: #0d9488; }
[role="alert"] { color: #b91c1c; margin: 0; }
.ok { color: #0f766e; font-weight: 600; }
.reset-toggle { margin-top: 1rem; text-align: right; }
.link-btn { background: transparent; color: #2563eb; box-shadow: none; min-height: auto; padding: .25rem; }
.reset-box { margin-top: 1rem; padding-top: 1rem; border-top: 1px solid #e2e8f0; display: grid; gap: .75rem; }
@media (max-width: 520px) { .grid3 { grid-template-columns: 1fr; } }
</style>
