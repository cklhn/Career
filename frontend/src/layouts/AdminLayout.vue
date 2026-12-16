<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { useSessionStore } from '../app/session'

const session = useSessionStore()
const router = useRouter()

const isSystemAdmin = computed(() => session.role === 'system_admin' || session.role === 'admin')

async function logout() {
  await session.logout()
  await router.push('/login')
}
</script>

<template>
  <main :class="['role-layout', isSystemAdmin ? 'sys-theme' : 'emp-theme']">
    <div class="role-bar">
      <div>
        <span class="badge">{{ isSystemAdmin ? 'SYSTEM ADMIN · 系统管理与安全配置' : 'EMPLOYMENT CENTER · 就业指导中心业务运营' }}</span>
        <h2>管理员控制台</h2>
        <p class="readonly-note" data-test="readonly-note">以下信息仅供只读核验。</p>
        <p class="desc">
          {{ isSystemAdmin
            ? '系统治理职责：职业测评套卷管理、全站账号与权限管理、DeepSeek AI 参数配置、数据字典发布与只读安全审计。'
            : '业务运营职责：毕业生去向综合统计大屏、脱敏数据导出、目标岗位与升学院校库维护、导师关系分配与帮扶预警规则。' }}
        </p>
      </div>
      <button type="button" class="secondary" @click="logout">退出登录</button>
    </div>
    <RouterView />
  </main>
</template>

<style scoped>
.role-layout { padding: 1.5rem 2rem; }
.sys-theme { border-top: 3px solid #f59e0b; }
.emp-theme { border-top: 3px solid #f59e0b; }
.role-bar { max-width: 1280px; margin: 0 auto 1.25rem; display: flex; justify-content: space-between; align-items: start; gap: 1rem; flex-wrap: wrap; }
.role-bar h2 { margin: .2rem 0 .25rem; font-size: 36px; line-height: 1.25; }
.readonly-note { margin: 0 0 .25rem; color: #92400e; background: #fffbeb; border: 1px solid #fde68a; border-radius: 8px; padding: .25rem .65rem; display: inline-block; font-size: .88rem; font-weight: 600; }
.desc { margin: 0; color: #64748b; font-size: .9rem; }
.sys-theme .badge { color: #d97706; font-size: .75rem; font-weight: 800; letter-spacing: .12em; }
.emp-theme .badge { color: #0f766e; font-size: .75rem; font-weight: 800; letter-spacing: .12em; }
.secondary { background: white; color: #334155; border: 1px solid #cbd5e1; box-shadow: none; }
</style>
