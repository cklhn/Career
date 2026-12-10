<script setup lang="ts">
defineProps<{ targets: any[] }>()
const label: Record<string, string> = {
  SATISFIED: '已满足',
  DEVELOPABLE_GAP: '可发展差距',
  HARD_UNMET: '硬性要求未满足',
  UNKNOWN: '证据不足，待核验',
}
</script>

<template>
  <section class="comparison">
    <article v-for="target in targets" :key="target.target_id" class="cmp-card">
      <div class="head">
        <h3>{{ target.target_name }}</h3>
        <span v-if="target.is_stale" class="stale">数据待更新</span>
      </div>
      <p v-if="target.org_name || target.salary_range" class="meta">
        {{ target.org_name }} {{ target.salary_range ? `· ${target.salary_range}` : '' }}
      </p>
      <section data-test="preference-section">
        <h4>目标要求逐项对照</h4>
        <p class="meta">对照仅提供客观证据状态，不给出唯一职业结论。</p>
        <div v-if="target.deadlines?.length" class="sub-box">
          <strong>关键申请批次：</strong>
          <ul><li v-for="(d, i) in target.deadlines" :key="i">{{ d.batch }}：{{ d.deadline }}（{{ d.note }}）</li></ul>
        </div>
        <div v-if="target.materials?.length" class="sub-box">
          <strong>申请材料参考：</strong>
          <span>{{ target.materials.map((m: any) => m.name).join('、') }}</span>
        </div>
      </section>
      <section data-test="ability-section">
        <h4>能力差距</h4>
        <p v-for="gap in target.requirements" :key="gap.code" class="gap-row">
          <strong>{{ gap.code }}</strong>：{{ label[gap.status] || gap.status }} · 来源 {{ gap.source }}
        </p>
      </section>
    </article>
  </section>
</template>

<style scoped>
.comparison { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 1rem; margin-top: 1rem; }
.cmp-card { padding: 1.25rem; background: white; display: grid; gap: .6rem; }
.head { display: flex; justify-content: space-between; align-items: center; }
.stale { padding: .15rem .5rem; border-radius: 999px; background: #fef3c7; color: #b45309; font-size: .78rem; font-weight: 700; }
.meta { color: #64748b; font-size: .9rem; }
.sub-box { padding: .6rem; background: #f8fafc; border-radius: 8px; font-size: .88rem; margin-top: .5rem; }
[data-test="ability-section"] { border-top: 1px solid #cbd5e1; padding-top: .75rem; }
.gap-row { margin: .35rem 0; }
</style>
