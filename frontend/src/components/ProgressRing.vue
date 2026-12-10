<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(defineProps<{ value: number; label?: string }>(), { label: '完成率' })
const safeValue = computed(() => Math.min(100, Math.max(0, Number(props.value) || 0)))
</script>

<template>
  <div
    class="progress-ring"
    role="img"
    :aria-label="`${label} ${safeValue}%`"
    :style="{ '--value': safeValue }"
  >
    <div class="progress-ring__center">
      <strong>{{ safeValue }}%</strong>
      <span>{{ label }}</span>
    </div>
  </div>
</template>

<style scoped>
.progress-ring {
  --value: 0;
  display: grid;
  width: 148px;
  height: 148px;
  flex: 0 0 auto;
  place-items: center;
  border-radius: 50%;
  background: conic-gradient(#2563eb calc(var(--value) * 1%), #dbeafe 0);
  box-shadow: inset 0 0 0 1px rgba(37, 99, 235, .08);
}
.progress-ring__center {
  display: grid;
  width: 108px;
  height: 108px;
  place-content: center;
  text-align: center;
  border-radius: 50%;
  background: white;
}
strong { color: #1e3a8a; font-size: 1.65rem; }
span { color: #64748b; font-size: .82rem; }
</style>
