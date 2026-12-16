<script setup lang="ts">
import { computed, inject } from 'vue'
import { routeLocationKey } from 'vue-router'

const route = inject(routeLocationKey, null)
const isLoginRoute = computed(() => route?.path === '/login')
</script>

<template>
  <header :class="['app-header', { 'is-login': isLoginRoute }]">
    <h1>基于AI智能体<br v-if="isLoginRoute" />大学生职业生涯规划系统</h1>
    <p>从自我探索到行动复盘，建立可解释、可调整的成长计划。</p>
  </header>
  <RouterView />
</template>

<style scoped>
:global(*) {
  box-sizing: border-box;
}

:global(:root) {
  --primary: #1d4ed8;
  --primary-dark: #1e3a8a;
  --surface: #ffffff;
  --border: #dbe4f0;
  --muted: #64748b;
  --shadow: 0 12px 30px rgba(30, 58, 138, .08);
}

:global(body) {
  margin: 0;
  color: #172554;
  background: #f4f7fb;
  font-family: Inter, "Microsoft YaHei", sans-serif;
}

:global(section) {
  width: 100%;
  max-width: 1280px;
  margin: 0 auto;
}

:global(button) {
  min-height: 46px;
  padding: .8rem 1.25rem;
  border: 0;
  border-radius: 10px;
  color: white;
  background: var(--primary);
  box-shadow: 0 6px 14px rgba(29, 78, 216, .18);
  font: inherit;
  font-weight: 700;
  cursor: pointer;
  transition: transform .18s ease, background .18s ease, box-shadow .18s ease;
}

:global(button:hover:not(:disabled)) {
  background: var(--primary-dark);
  box-shadow: 0 8px 18px rgba(29, 78, 216, .25);
  transform: translateY(-1px);
}

:global(button:focus-visible),
:global(input:focus-visible),
:global(select:focus-visible),
:global(textarea:focus-visible) {
  outline: 3px solid #93c5fd;
  outline-offset: 2px;
}

:global(button:disabled) {
  opacity: .48;
  cursor: not-allowed;
  box-shadow: none;
}

:global(input),
:global(select),
:global(textarea) {
  min-height: 44px;
  padding: .7rem .85rem;
  border: 1px solid #cbd5e1;
  border-radius: 9px;
  color: #172554;
  background: white;
  font: inherit;
}

:global(textarea) {
  min-height: 96px;
  resize: vertical;
}

:global(article) {
  border: 1px solid var(--border);
  border-radius: 14px;
  box-shadow: var(--shadow);
}

.app-header {
  position: sticky;
  top: 0;
  z-index: 20;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  height: 74px;
  padding: 0 2rem;
  color: white;
  background: #172554;
}

.app-header.is-login {
  position: static;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: .85rem;
  height: 230px;
  padding: 1.5rem 2rem;
  text-align: center;
}

h1 {
  margin: 0;
  color: white;
  font-size: 24px;
  line-height: 1.25;
}

.app-header.is-login h1 {
  font-size: 44px;
  line-height: 1.25;
}

p {
  margin: 0;
  color: #E2E8F0;
}

.app-header.is-login p {
  font-size: 20px;
  color: #E2E8F0;
}

@media (max-width: 760px) {
  .app-header { align-items: flex-start; flex-direction: column; height: auto; padding: 1rem; }
  .app-header.is-login { align-items: center; height: auto; min-height: 200px; }
  .app-header h1 { font-size: 1.25rem; }
  .app-header.is-login h1 { font-size: 28px; }
  .app-header.is-login p { font-size: 16px; }
  :global(button) { width: 100%; }
}
</style>

