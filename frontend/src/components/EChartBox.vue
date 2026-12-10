<script setup lang="ts">
import * as echarts from 'echarts'
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

const props = defineProps<{ option: Record<string, any>; height?: string }>()
const el = ref<HTMLDivElement | null>(null)
let chart: echarts.ECharts | null = null

function canRender(): boolean {
  if (!el.value || typeof window === 'undefined') return false
  if (typeof navigator !== 'undefined' && /jsdom/i.test(navigator.userAgent)) return false
  return true
}

function renderChart() {
  if (!canRender() || !el.value) return
  try {
    if (!chart) {
      chart = echarts.init(el.value, undefined, { renderer: 'svg' })
    }
    chart.setOption(props.option, true)
  } catch {
    // Degrade silently in headless/non-canvas environments
  }
}

function onResize() {
  chart?.resize()
}

onMounted(() => {
  renderChart()
  window.addEventListener('resize', onResize)
})

watch(
  () => props.option,
  () => renderChart(),
  { deep: true },
)

onBeforeUnmount(() => {
  window.removeEventListener('resize', onResize)
  chart?.dispose()
  chart = null
})
</script>

<template>
  <div ref="el" class="echart-box" :style="{ height: height || '280px' }" />
</template>

<style scoped>
.echart-box {
  width: 100%;
  min-height: 220px;
}
</style>
