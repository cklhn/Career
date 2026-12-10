# 完整系统重构第一阶段 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将现有 MVP 的持久化层、公共 API 契约和 M1 用户权限模块重构为新版设计，为 M2–M10 提供稳定基础。

**Architecture:** 在现有 FastAPI/Vue 仓库内原地重构，不兼容旧演示数据。先用一条基线迁移创建新版 16 表并建立对应 SQLAlchemy 模型，再统一响应、错误、幂等、事件审计和认证授权接口，最后更新前端登录/档案/隐私页面及容器化种子数据。

**Tech Stack:** Python 3.11、FastAPI、Pydantic v2、SQLAlchemy 2.0 AsyncSession、Alembic、PostgreSQL 14、Redis 7、Vue 3.4、Vite 5、Pinia、Element Plus、pytest、Vitest、Docker Compose

**Spec:** `docs/superpowers/specs/2026-12-08-full-system-rebuild-design.md`

## Global Constraints

- 数据结构以新版数据库设计 SQL/XLSX 的 16 张表、字段、索引、外键和部分唯一索引为准。
- HTTP 接口统一以 `/api` 开头，响应为 `Result<T>{code,message,data,trace_id}`。
- 时间字段使用 UTC，API 输出 ISO 8601 字符串。
- 后端必须保持 Router → Service → Repository 分层，数据库访问使用 AsyncSession。
- 关键写操作写入 `sys_event`，幂等写操作接受 `Idempotency-Key`。
- Git 提交信息使用中文。
- 不保留旧开发数据库中的演示数据。

## Review Focus

- 旧 Access Token、旧刷新令牌或已锁定账号请求必须被拒绝，且不得泄露账号是否存在。
- 导师关系已过期、被撤回或授权范围不足时，导师读取学生数据必须返回 403。
- 相同幂等键重复提交导师授权或档案写入时只产生一次业务写入和一次审计事件。
- JSONB 档案、授权范围和事件快照必须能在 PostgreSQL 与测试数据库间稳定序列化。
- 全新数据库升级、重复执行种子和容器重启后必须仍可登录且不会生成重复账号。

---

### Task 1: 新版数据库基线与 16 个领域模型

**Files:**
- Create: `backend/alembic/versions/0012_rebuild_v1_schema.py`
- Create: `backend/app/models/dict_item.py`
- Create: `backend/app/models/event.py`
- Create: `backend/app/models/outcome.py`
- Modify: `backend/app/models/user.py`
- Modify: `backend/app/models/profile.py`
- Modify: `backend/app/models/mentor.py`
- Modify: `backend/app/models/assessment.py`
- Modify: `backend/app/models/resume.py`
- Modify: `backend/app/models/competency.py`
- Modify: `backend/app/models/target.py`
- Modify: `backend/app/models/goal.py`
- Modify: `backend/app/models/ai_run.py`
- Modify: `backend/app/models/plan.py`
- Modify: `backend/app/models/task.py`
- Modify: `backend/app/models/report.py`
- Modify: `backend/app/models/__init__.py`
- Test: `backend/tests/integration/test_v1_schema.py`

**Interfaces:**
- Consumes: 新版 SQL/XLSX 中的字段、约束和索引。
- Produces: 与 `sys_dict` 至 `sys_event` 一一对应的 ORM 类，以及可在空 PostgreSQL 上升级的 Alembic revision `0012`。

- [ ] **Step 1: 编写失败的 schema 集成测试**，断言升级后恰有 16 张业务表，并验证 `uk_career_goal_primary`、`uk_career_plan_current`、`uk_competency_profile_student_id_current` 和关键外键。
- [ ] **Step 2: 运行 `pytest tests/integration/test_v1_schema.py -v`**，确认因新版表/模型不存在而失败。
- [ ] **Step 3: 实现基线迁移和 16 个 ORM 模型**，字段类型、默认值、JSONB、外键及索引与新版 SQL 一致；迁移明确删除旧 MVP 表后重建。
- [ ] **Step 4: 运行 schema 测试与 `alembic upgrade head`**，确认空库和旧 MVP 开发库均可得到一致结构。
- [ ] **Step 5: 提交**：`重构：按新版设计建立十六张核心表`。

### Task 2: 统一 API 响应、错误、追踪与审计事件

**Files:**
- Create: `backend/app/schemas/result.py`
- Create: `backend/app/repositories/events.py`
- Create: `backend/app/services/events.py`
- Modify: `backend/app/core/errors.py`
- Modify: `backend/app/main.py`
- Modify: `backend/app/api/v1/router.py`
- Test: `backend/tests/integration/test_api_contract.py`
- Test: `backend/tests/unit/test_event_service.py`

**Interfaces:**
- Consumes: Task 1 的 `SysEvent` 模型。
- Produces: `Result[T]`、`BizError(code, message, http_status)`、每请求 `trace_id`、`EventService.record(...)`。

- [ ] **Step 1: 编写失败测试**，断言成功和失败响应都含 `code/message/data/trace_id`，未知异常不泄露堆栈，并验证事件前后快照和 trace_id。
- [ ] **Step 2: 运行对应测试**，确认旧裸响应契约失败。
- [ ] **Step 3: 实现统一响应中间件、异常处理器和事件服务**，保留文件/SSE 等非 JSON 响应的旁路能力。
- [ ] **Step 4: 运行 `pytest tests/integration/test_api_contract.py tests/unit/test_event_service.py -v`**。
- [ ] **Step 5: 提交**：`重构：统一接口响应与审计事件`。

### Task 3: M1 认证、令牌轮换和账号安全

**Files:**
- Modify: `backend/app/core/security.py`
- Modify: `backend/app/core/dependencies.py`
- Modify: `backend/app/repositories/users.py`
- Modify: `backend/app/services/auth.py`
- Modify: `backend/app/api/v1/auth.py`
- Create: `backend/app/api/v1/users.py`
- Modify: `backend/app/schemas/auth.py`
- Test: `backend/tests/unit/test_account_security.py`
- Test: `backend/tests/integration/test_auth_v1_api.py`

**Interfaces:**
- Consumes: `SysUser`、`SysEvent`、统一 Result 契约。
- Produces: `/api/auth/login|refresh|logout|password/reset`、`/api/users/me` 和可复用 `CurrentUser` 权限依赖。

- [ ] **Step 1: 编写失败测试**，覆盖登录、失败计数与锁定、刷新令牌轮换、退出吊销、密码重置强制失效旧令牌、当前用户权限码。
- [ ] **Step 2: 运行测试**，确认旧模型和旧路径不满足新版契约。
- [ ] **Step 3: 实现认证仓储/服务/路由**；密码重置使用学号/工号与档案校验信息，本地环境不依赖短信。
- [ ] **Step 4: 运行认证单元和集成测试，并执行安全回归测试**。
- [ ] **Step 5: 提交**：`功能：完成新版认证与账号安全`。

### Task 4: M1 学生档案和隐私偏好

**Files:**
- Modify: `backend/app/repositories/profiles.py`
- Modify: `backend/app/services/profiles.py`
- Modify: `backend/app/api/v1/profiles.py`
- Modify: `backend/app/schemas/profile.py`
- Test: `backend/tests/integration/test_student_profile_v1_api.py`
- Modify: `frontend/src/features/profile/ProfilePage.vue`
- Modify: `frontend/src/features/profile/PrivacyPage.vue`
- Test: `frontend/src/features/profile/profile.spec.ts`

**Interfaces:**
- Consumes: `StudentProfile`、`EventService`、`CurrentUser`。
- Produces: `GET|PUT /api/students/me/profile`，返回档案主体、完整度、内容版本和更新时间。

- [ ] **Step 1: 编写后端失败测试**，覆盖本人读写、角色拒绝、JSONB 字段、完整度和审计快照。
- [ ] **Step 2: 实现档案 Repository/Service/Router**，更新时递增 `content_version` 并写事件。
- [ ] **Step 3: 编写前端失败测试**，验证新版字段、保存反馈、隐私说明和无权限状态。
- [ ] **Step 4: 更新档案/隐私页面并运行后端与前端测试**。
- [ ] **Step 5: 提交**：`功能：完成学生档案与隐私设置`。

### Task 5: M1 导师关系、授权范围和审计查询

**Files:**
- Modify: `backend/app/repositories/grants.py`
- Modify: `backend/app/services/grants.py`
- Create: `backend/app/schemas/mentor_relation.py`
- Create: `backend/app/api/v1/mentor_relations.py`
- Create: `backend/app/api/v1/audit_events.py`
- Modify: `backend/app/domain/access.py`
- Test: `backend/tests/unit/test_mentor_relation_policy.py`
- Test: `backend/tests/integration/test_mentor_relation_v1_api.py`

**Interfaces:**
- Consumes: `MentorRelation`、`SysEvent`、`CurrentUser`。
- Produces: `POST|GET /api/mentor-relations`、`PATCH /api/mentor-relations/{relation_id}/consent`、`GET /api/audit-events`、`require_mentor_scope(scope)`。

- [ ] **Step 1: 编写失败测试**，覆盖管理员分配、学生撤回、版本递增、有效期、授权范围、越权查询和幂等重放。
- [ ] **Step 2: 运行测试**，确认旧 mentor_grants 语义不满足要求。
- [ ] **Step 3: 实现关系仓储、授权策略、接口和审计检索**；管理员审计查询不得返回超出角色允许的敏感 payload。
- [ ] **Step 4: 运行策略与 API 测试，并回归导师旧功能测试**。
- [ ] **Step 5: 提交**：`功能：完成导师关系授权与审计查询`。

### Task 6: 新版种子、前端会话和部署验证

**Files:**
- Modify: `backend/app/cli/seed.py`
- Modify: `backend/app/bootstrap.py`
- Modify: `frontend/src/app/http.ts`
- Modify: `frontend/src/app/session.ts`
- Modify: `frontend/src/app/router.ts`
- Modify: `frontend/src/features/auth/LoginPage.vue`
- Modify: `frontend/src/features/auth/LoginPage.spec.ts`
- Modify: `scripts/smoke.ps1`
- Modify: `README.md`
- Modify: `docs/deployment.md`
- Test: `backend/tests/integration/test_seed_idempotency.py`

**Interfaces:**
- Consumes: Tasks 1–5 的数据库与 `/api` 契约。
- Produces: 幂等开发种子、四类角色演示账号、前端自动刷新/退出、容器化 M1 冒烟流程。

- [ ] **Step 1: 编写失败测试**，断言种子重复运行不重复账号/字典，前端正确解包 Result 并在 401 时仅刷新一次。
- [ ] **Step 2: 实现新版种子与前端会话适配**，移除 `/api/v1` 和旧裸响应假设。
- [ ] **Step 3: 更新冒烟脚本**，覆盖健康检查、四角色登录、档案更新、导师分配、学生授权撤回和审计查询。
- [ ] **Step 4: 运行全量后端/前端测试、构建与 Docker 冒烟测试**，记录真实输出。
- [ ] **Step 5: 更新 README/部署说明并提交**：`功能：完成新版基础平台与权限闭环`。

## 后续阶段

第一阶段通过后，按同一 TDD/中文提交流程连续创建并执行：

1. `M2–M4 自我认知、能力画像和目标库` 实施计划。
2. `M5–M7 规划、执行和复盘闭环` 实施计划。
3. `M8–M10 去向、导师协同和管理中心` 实施计划。
4. `全前端、端到端验收和发布` 实施计划。

