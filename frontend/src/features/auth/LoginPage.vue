<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import { api } from '../../app/http'
import { useSessionStore } from '../../app/session'

const identifier = ref('')
const password = ref('')
const showPassword = ref(false)
const submitting = ref(false)
const errorMessage = ref('')
const showReset = ref(false)
const resetMsg = ref('')
const resetError = ref('')
const resetForm = reactive({ identifier: '', recovery_value: '', new_password: '' })
const session = useSessionStore()
const router = useRouter()

async function submit() {
  submitting.value = true
  errorMessage.value = ''
  try {
    await session.login(identifier.value, password.value)
    const destination = session.role === 'student'
      ? '/'
      : ['mentor', 'counselor'].includes(session.role ?? '') ? '/mentor' : '/admin'
    await router.push(destination)
  } catch {
    errorMessage.value = '登录失败，请检查账号或密码'
  } finally {
    submitting.value = false
  }
}

async function submitReset() {
  resetMsg.value = ''
  resetError.value = ''
  try {
    await api.post('/auth/password/reset', {
      identifier: resetForm.identifier.trim(),
      recovery_value: resetForm.recovery_value.trim(),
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
    <h2>登录职业规划系统</h2>
    <p class="hint">演示账号：学生 20260001、导师 T20260001、就业中心 E20260001、系统管理员 admin；统一密码 Demo!2026。</p>
    <form @submit.prevent="submit">
      <label>学号或账号<input v-model="identifier" data-test="identifier" autocomplete="username" placeholder="请输入学号或工号" /></label>
      <label>密码
        <div class="pwd-row">
          <input v-model="password" data-test="password" :type="showPassword ? 'text' : 'password'" autocomplete="current-password" placeholder="请输入密码" />
          <button type="button" class="toggle-btn" @click="showPassword = !showPassword">{{ showPassword ? '隐藏' : '显示' }}</button>
        </div>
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
      <label>身份校验码<input v-model="resetForm.recovery_value" placeholder="如 2004-01-01" /></label>
      <label>新密码（至少 8 位）<input v-model="resetForm.new_password" type="password" placeholder="请输入新密码" /></label>
      <p v-if="resetError" role="alert">{{ resetError }}</p>
      <p v-if="resetMsg" class="ok">{{ resetMsg }}</p>
      <button type="button" @click="submitReset">确认重置密码</button>
    </div>
  </section>
</template>

<style scoped>
.login-card { width: min(460px, calc(100% - 2rem)); margin: 3.5rem auto; padding: 2rem; border-radius: 16px; background: white; box-shadow: 0 16px 40px #1e3a8a1f; }
.hint { color: #64748b; line-height: 1.6; font-size: .9rem; }
form, label { display: grid; gap: .6rem; }
form { gap: 1rem; margin-top: 1rem; }
.pwd-row { display: grid; grid-template-columns: 1fr auto; gap: .5rem; }
.toggle-btn { background: #f1f5f9; color: #334155; box-shadow: none; padding: 0 .9rem; }
button[type="submit"] { background: #0d9488; }
[role="alert"] { color: #b91c1c; }
.ok { color: #0f766e; font-weight: 600; }
.reset-toggle { margin-top: 1rem; text-align: right; }
.link-btn { background: transparent; color: #2563eb; box-shadow: none; min-height: auto; padding: .25rem; }
.reset-box { margin-top: 1rem; padding-top: 1rem; border-top: 1px solid #e2e8f0; display: grid; gap: .75rem; }
</style>
