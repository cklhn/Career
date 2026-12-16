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
  <div class="layout">
    <aside>
      <strong>学生成长中心</strong>
      <RouterLink to="/">概览</RouterLink>
      <RouterLink to="/profile">个人档案</RouterLink>
      <RouterLink to="/privacy">隐私授权</RouterLink>
      <RouterLink to="/assessments">职业测评</RouterLink>
      <RouterLink to="/competencies">能力画像</RouterLink>
      <RouterLink to="/targets">职业目标</RouterLink>
      <RouterLink to="/planning">智能规划</RouterLink>
      <RouterLink to="/tasks">成长任务</RouterLink>
      <RouterLink to="/reports">成长周报</RouterLink>
      <RouterLink to="/outcomes">去向跟踪</RouterLink>
      <button type="button" @click="logout">退出登录</button>
    </aside>
    <main><RouterView /></main>
  </div>
</template>

<style scoped>
.layout { min-height: calc(100vh - 74px); }
aside {
  position: fixed;
  top: 74px;
  left: 0;
  width: 430px;
  height: calc(100vh - 74px);
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: .85rem;
  padding: 2rem;
  color: white;
  background: #1e3a8a;
  z-index: 10;
}
aside strong { font-size: 24px; line-height: 1.3; margin-bottom: .5rem; }
aside a { color: #dbeafe; text-decoration: none; font-size: 16px; padding: .45rem .75rem; border-radius: 8px; }
aside a.router-link-exact-active { background: rgba(255, 255, 255, .14); color: white; font-weight: 700; }
button { margin-top: auto; }
main { margin-left: 430px; min-width: 0; padding: 2rem; }
@media (max-width: 1023px) {
  aside { position: static; width: 100%; height: auto; padding: 1.25rem; }
  main { margin-left: 0; padding: 1rem; }
}
</style>
