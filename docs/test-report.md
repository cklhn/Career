# 完整版（M1–M10 + DeepSeek AI）发布验证报告

验证日期：2026-12-11（Asia/Shanghai）
Docker Compose 项目：`career-ai-v2`（默认端口 `8081`，与旧版 `career_planning` 完全隔离）

## 一、自动化测试结果

- **后端全量测试（`pytest -q -p no:cacheprovider`）**：**141 passed, 0 failed**
  - 覆盖领域规则单元测试、M1–M10 全链路集成测试、学生/导师自主注册与档案自动初始化、简历增量确认与档案技能对照、就业中心与系统管理员 RBAC 强隔离、72 题真实测评库及自定义套卷增删改、DeepSeek 客户端与降级兜底。
- **前端组件测试（`pnpm test --run`）**：**14 个测试文件，27 passed, 0 failed**
  - 已内置于 `frontend/Dockerfile` 构建阶段，确保每次生产镜像构建均通过全部组件测试。
- **前端类型检查与生产构建（`vue-tsc -b && vite build`）**：通过，生成完整生产静态资源包。
- **数据库迁移（Alembic）**：后端容器启动时自动执行 `alembic upgrade head`，数据库处于 `0012_rebuild_v1_schema (head)`，完整构建 16 张核心 PostgreSQL 业务表。

## 二、Docker Desktop 部署与实时 DeepSeek 冒烟测试

通过 `docker compose up --build -d` 构建并启动 `career-ai-v2-postgres-1`、`career-ai-v2-redis-1`、`career-ai-v2-backend-1`、`career-ai-v2-frontend-1`，四个服务健康检查全部为 `Up (healthy)`。执行 `python -m app.cli.seed` 后运行 `bash scripts/smoke.sh`，6 项实时端到端验证全部通过：

1. **健康检查**：`GET /api/health` 返回 `200 OK`。
2. **四角色认证**：学生（`20260001`）、职业导师（`T20260001`）、就业中心管理员（`E20260001`）、系统管理员（`admin`）登录与 JWT 鉴权全部通过。
3. **DeepSeek 连通性测试**：`POST /api/admin/ai-config/test` 实测联通 DeepSeek OpenAI 兼容接口，返回延迟与模型名称。
4. **DeepSeek 真实智能规划**：`POST /api/agent-runs` 成功通过白名单工具读取学生画像与目标要求并调用 DeepSeek 生成结构化规划草稿，通过 Pydantic、周工时负荷与合规校验，`mode = AGENT`。
5. **规划激活、打卡与 AI 成长周报**：幂等激活规划并自动生成周任务、完成任务打卡后生成自然周成长周报，由数据库聚合精确事实并调用 DeepSeek 生成个性化建议，`mode = AI`。
6. **导师协同与脱敏导出**：导师按授权获取学生列表与详情；管理员预览统计并成功下载脱敏 CSV，同时写入审计日志。

## 三、历史版本记录

- 2026-11-05 MVP 基线：完成 `0001`–`0011` 迁移、92 项后端测试、25 项前端测试及 50 并发幂等激活/打卡验证。
