<script setup lang="ts">
import { computed, getCurrentInstance } from 'vue'

const props = defineProps<{ targets: any[] }>()

const label: Record<string, string> = {
  SATISFIED: '已满足',
  DEVELOPABLE_GAP: '可发展差距',
  HARD_UNMET: '硬性要求未满足',
  UNKNOWN: '证据不足，待核验',
}

const skillLabels: Record<string, string> = {
  programming: '编程开发',
  data_analysis: '数据分析',
  communication: '沟通协作',
  project_execution: '项目执行',
  research_analysis: '科研与算法分析',
  product_requirements: '产品需求分析',
}

const hasUnknown = computed(() =>
  props.targets.some((t) => (t.requirements || []).some((r: any) => r.status === 'UNKNOWN')),
)

const instance = getCurrentInstance()
function go(path: string) {
  const router = instance?.appContext.config.globalProperties.$router
  if (router) router.push(path)
  else window.location.assign(path)
}
</script>

<template>
  <section class="cmp-wrap">
    <div v-if="hasUnknown" class="unknown-banner">
      <div>
        <strong>为什么部分能力显示「证据不足，待核验」？</strong>
        <p>本系统遵循“证据驱动”原则：当你尚未在「能力画像」上传并确认某项能力的简历证据，或个人档案中未登记相关技能时，系统不会凭空记 0 分，而是标注为「证据不足，待核验」。</p>
      </div>
      <div class="banner-actions">
        <button type="button" @click="go('/competencies')">去能力画像上传简历 →</button>
        <button type="button" class="secondary" @click="go('/profile')">去个人档案补充技能</button>
      </div>
    </div>

    <div class="comparison">
      <article v-for="target in targets" :key="target.target_id" class="cmp-card">
        <div class="head">
          <h3>{{ target.target_name }}</h3>
          <span v-if="target.is_stale" class="stale" title="该目标的最近核验日期距今已超过 1 年，提示关注最新要求">数据待更新</span>
        </div>
        <p v-if="target.org_name || target.salary_range" class="meta">
          {{ target.org_name }} {{ target.salary_range ? `· ${target.salary_range}` : '' }}
        </p>

        <section data-test="preference-section">
          <h4>目标要求逐项对照</h4>
          <p class="meta">对照仅提供客观证据状态，不给出唯一职业结论。</p>

          <div v-if="target.assessment_fit" class="fit-box">
            <strong>兴趣与价值观契合参考：</strong>
            <p class="fit-text">{{ target.assessment_fit.summary }}</p>
            <p v-if="!target.assessment_fit.has_assessment" class="fit-link">
              <button type="button" class="link-btn" @click="go('/assessments')">前往完成职业测评 →</button>
            </p>
          </div>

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
          <div v-for="gap in target.requirements" :key="gap.code" class="gap-row">
            <div class="gap-head">
              <strong>{{ gap.name || skillLabels[gap.code] || gap.code }}</strong>
              <span :class="['status-pill', `st-${gap.status}`]">{{ label[gap.status] || gap.status }}</span>
            </div>
            <p class="gap-meta">
              目标要求 L{{ gap.required_level ?? '-' }} · 当前 {{ gap.current_level ? `L${gap.current_level}` : '暂无证据' }}
              · 来源 {{ gap.source }}
            </p>
            <p v-if="gap.evidence_source" class="gap-src">依据：{{ gap.evidence_source }}</p>
            <p v-else-if="gap.gap_hint" class="gap-hint">{{ gap.gap_hint }}</p>
          </div>
        </section>
      </article>
    </div>
  </section>
</template>

<style scoped>
.cmp-wrap { display: grid; gap: 1rem; margin-top: 1rem; }
.unknown-banner { display: flex; justify-content: space-between; align-items: center; gap: 1rem; flex-wrap: wrap; padding: 1rem 1.25rem; background: #eff6ff; border: 1px solid #bfdbfe; border-radius: 12px; color: #1e3a8a; }
.unknown-banner p { margin: .35rem 0 0; font-size: .9rem; color: #334155; }
.banner-actions { display: flex; gap: .5rem; flex-wrap: wrap; }
.secondary { background: white; color: #334155; border: 1px solid #cbd5e1; box-shadow: none; }
.comparison { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 1rem; }
.cmp-card { padding: 1.25rem; background: white; display: grid; gap: .6rem; align-content: start; }
.head { display: flex; justify-content: space-between; align-items: center; gap: .5rem; }
.stale { padding: .15rem .5rem; border-radius: 999px; background: #fef3c7; color: #b45309; font-size: .78rem; font-weight: 700; }
.meta { color: #64748b; font-size: .9rem; margin: .25rem 0; }
.fit-box { padding: .65rem .8rem; background: #f0fdfa; border-left: 3px solid #0d9488; border-radius: 8px; font-size: .88rem; margin-top: .45rem; }
.fit-text { margin: .25rem 0 0; color: #115e59; }
.fit-link { margin: .3rem 0 0; }
.link-btn { background: transparent; color: #0f766e; box-shadow: none; min-height: auto; padding: 0; font-weight: 700; text-decoration: underline; }
.sub-box { padding: .6rem; background: #f8fafc; border-radius: 8px; font-size: .88rem; margin-top: .5rem; }
[data-test="ability-section"] { border-top: 1px solid #cbd5e1; padding-top: .75rem; display: grid; gap: .6rem; }
.gap-row { padding: .65rem .75rem; background: #f8fafc; border-radius: 10px; display: grid; gap: .25rem; }
.gap-head { display: flex; justify-content: space-between; align-items: center; gap: .5rem; }
.status-pill { padding: .12rem .55rem; border-radius: 999px; font-size: .78rem; font-weight: 700; }
.st-SATISFIED { background: #dcfce7; color: #166534; }
.st-DEVELOPABLE_GAP { background: #dbeafe; color: #1d4ed8; }
.st-HARD_UNMET { background: #fee2e2; color: #b91c1c; }
.st-UNKNOWN { background: #e2e8f0; color: #475569; }
.gap-meta { margin: 0; font-size: .86rem; color: #475569; }
.gap-src { margin: 0; font-size: .82rem; color: #0f766e; }
.gap-hint { margin: 0; font-size: .82rem; color: #64748b; }
</style>
