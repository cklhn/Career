# 前端图表与大按钮实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 增强关键页面的数据可视化并统一放大全站交互控件。

**Architecture:** 使用现有 Vue 页面数据，通过 CSS 与内联 SVG 渲染轻量图表。全局交互尺寸在 `App.vue` 统一管理，各页面仅负责业务指标布局。

**Tech Stack:** Vue 3、TypeScript、CSS、Vitest

**Spec:** `docs/superpowers/specs/2026-12-10-dashboard-visual-design.md`

## Global Constraints

- 不新增 npm 依赖。
- 不修改后端接口。
- 按钮最小高度 44px，图表包含文字标签。

## Review Focus

- 空数据时图表显示 0 而不报错。
- 超过 100% 的工时进度限制在图形边界内。
- 页面窄屏时图表和指标卡不横向溢出。
- 按钮禁用状态清晰可辨。
- 图表颜色之外必须提供数值文本。

---

### Task 1: 全局交互控件

**Files:**
- Modify: `frontend/src/App.vue`

- [ ] 增加全局按钮、输入框、页面卡片和响应式样式。
- [ ] 运行前端构建验证样式语法。

### Task 2: 学生概览与周报图表

**Files:**
- Modify: `frontend/src/features/profile/DashboardPage.vue`
- Modify: `frontend/src/features/reports/WeeklyReportsPage.vue`
- Test: `frontend/src/features/profile/dashboard.spec.ts`
- Test: `frontend/src/features/reports/reports.spec.ts`

- [ ] 先写指标与图表渲染测试并确认失败。
- [ ] 实现学生概览指标、完成环图和周报趋势柱。
- [ ] 运行相关测试确认通过。

### Task 3: 管理中心图表

**Files:**
- Modify: `frontend/src/features/admin/AdminOverviewPage.vue`
- Test: `frontend/src/features/admin/admin.spec.ts`

- [ ] 先补充管理指标柱状图测试并确认失败。
- [ ] 实现横向柱状图与响应式指标卡。
- [ ] 运行全量测试和生产构建。
