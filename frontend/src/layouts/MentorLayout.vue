<script setup lang="ts">
import { useRouter } from 'vue-router'
import { useSessionStore } from '../app/session'

const session = useSessionStore()
const router = useRouter()
async function logout() {
  await session.logout()
  await router.push('/login')
}
</script>

<template>
  <main class="role-layout">
    <div class="role-bar">
      <div>
        <span class="badge">MENTOR WORKSPACE</span>
        <h2>导师工作台</h2>
      </div>
      <button type="button" class="secondary" @click="logout">退出登录</button>
    </div>
    <RouterView />
  </main>
</template>

<style scoped>
.role-layout { padding: 1.5rem 2rem; border-top: 3px solid #0d9488; }
.role-bar { max-width: 1280px; margin: 0 auto 1.25rem; display: flex; justify-content: space-between; align-items: center; }
.role-bar h2 { margin: .2rem 0 0; font-size: 36px; line-height: 1.25; }
.badge { color: #0d9488; font-size: .75rem; font-weight: 800; letter-spacing: .12em; }
.secondary { background: white; color: #334155; border: 1px solid #cbd5e1; box-shadow: none; }
</style>
