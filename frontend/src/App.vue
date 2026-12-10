<template>
  <header class="app-header">
    <h1>AI智能体大学生职业生涯规划系统</h1>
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
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 1rem;
  padding: 1rem 2rem;
  color: white;
  background: #172554;
}

h1 {
  margin: 0;
  color: white;
}

p {
  margin: 0;
  color: #bfdbfe;
}

@media (max-width: 760px) {
  .app-header { align-items: flex-start; flex-direction: column; padding: 1rem; }
  .app-header h1 { font-size: 1.25rem; }
  :global(button) { width: 100%; }
}
</style>

