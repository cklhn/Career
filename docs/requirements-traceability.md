# 需求追踪矩阵（完整版）

| 模块 | 覆盖需求编号 | 核心 API / 前端页面 | 状态 |
| :--- | :--- | :--- | :--- |
| **M1 用户与权限管理** | FR-M1-01 ~ FR-M1-05 | `/api/auth/*`（含密码重置）、`/api/users/me`、`/api/students/me/profile`、`/api/mentor-relations`（含学生主动授权与撤权）、`/api/audit-events`；`LoginPage`/`ProfilePage`/`PrivacyPage` | 已完成并验证 |
| **M2 职业测评与自我探索** | FR-M2-01 ~ FR-M2-04 | `/api/scales`（RIASEC + 价值观 + 非临床行为风格）、`/api/assessments`、`/api/assessments/{id}/feedback`、`/api/preferences`；`AssessmentCenterPage`/`AssessmentRunnerPage`/`AssessmentReportPage`（ECharts 图表） | 已完成并验证 |
| **M3 简历解析与胜任力画像** | FR-M3-01 ~ FR-M3-03 | `/api/resumes`（PDF/DOCX/MD/TXT + DeepSeek 智能抽取 + 重试）、`/api/competency/profiles/*`（五维画像 + 双版本对比）；`CompetencyPage`（ECharts 雷达图） | 已完成并验证 |
| **M4 目标岗位与院校库管理** | FR-M4-01 ~ FR-M4-03 | `/api/targets`（就业岗位 + 升学院校项目、过期核验标注）、`/api/targets/compare`、`/api/dict/skills`；`TargetExplorerPage`/`TargetComparePage` | 已完成并验证 |
| **M5 规划智能体与目标匹配** | FR-M5-01 ~ FR-M5-04 | `/api/goals`（CRUD）、`/api/agent-runs`（DeepSeek 状态机 + 白名单工具 + 规则兜底 + SSE `/stream`）、`/api/plans/{id}/draft`、`/api/plans/{id}/replan`、`/api/plans/{id}/activate`、`/api/agent/chat`；`PlanningPage`/`PlanHistoryPage` | 已完成并验证 |
| **M6 阶段任务拆解与打卡** | FR-M6-01 ~ FR-M6-04 | `/api/plans/{id}/milestones`、`/api/tasks`（查询/手工新增/状态机/延期原因 `/delay`）、`/api/tasks/{id}/checkins`（幂等正常/补卡）；`TaskBoardPage`/`CheckinDialog` | 已完成并验证 |
| **M7 成长周报与动态迭代** | FR-M7-01 ~ FR-M7-03 | `/api/weekly-reports`（自然周聚合 + DeepSeek 复盘建议）、`/api/weekly-reports/{id}/feedback`、`/api/events/alerts`；`WeeklyReportsPage` | 已完成并验证 |
| **M8 求职投递与升学路径** | FR-M8-01 ~ FR-M8-04 | `/api/outcomes`、`/stage`、`/events`、`/calendar`（时间冲突检测）、`/materials`、`/review`（一键生成补强任务）；`OutcomeTrackerPage` | 已完成并验证 |
| **M9 导师协同与辅导约谈** | FR-M9-01 ~ FR-M9-03 | `/api/mentor/students`、`/mentor/plans/{id}/comments`、`/appointments`、`/tickets`、`/mentor/engagements/{id}`（工单关闭/学生回复）、`/api/collaboration`；`MentorStudentsPage`/`DashboardPage` | 已完成并验证 |
| **M10 就业中心看板与系统配置** | FR-M10-01 ~ FR-M10-04 | `/api/admin/dashboard`、`/trend`、`/export/students(.csv)`、`/dict`、`/warning-rules/{id}`、`/ai-config`（含 DeepSeek 连通测试）；`AdminOverviewPage` | 已完成并验证 |
| **容器部署与持久化** | NFR-D-01 ~ NFR-D-04 | `compose.yaml`（独立项目 `career-ai-v2`，4 容器健康运行）、Alembic 16 表重建、详尽 `README.md` | 已完成并验证 |
