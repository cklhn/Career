# 部署与运维说明（Docker Desktop）

本系统采用独立 Docker Compose 项目 `career-ai-v2`，包含 PostgreSQL 16、Redis 7、FastAPI 后端（`career-ai-v2-backend:latest`）与 Nginx + Vue 3 前端（`career-ai-v2-frontend:latest`）四个容器，默认对外端口为 **`8081`**（不覆盖原项目 `career_planning` 及其 `8080` 端口）。

## 快速启动步骤

1. 在 `Career/` 根目录执行 `cp .env.example .env`，配置随机 `JWT_SECRET`（至少 32 位）以及 AI 模型网关参数：
   - `MODEL_BASE_URL=http://aigw.dlut.edu.cn/v1`
   - `MODEL_API_KEY=<你的模型网关 API Key>`
   - `MODEL_NAME=DeepSeek-V4-Flash-0731-W8A8`
   - `MODEL_TIMEOUT_SECONDS=600`
2. 构建并启动服务：`docker compose up --build -d`
3. 确认四个容器全部健康：`docker compose ps`
4. 初始化演示种子数据：`docker compose exec backend python -m app.cli.seed`
5. 访问 `http://localhost:8081` 及 `http://localhost:8081/api/health`

## 演示账号（统一密码 `Demo!2026`）

| 角色 | 账号 | 密码 |
| :--- | :--- | :--- |
| 学生 | `20260001` | `Demo!2026` |
| 职业导师/辅导员 | `T20260001` | `Demo!2026` |
| 就业中心管理员 | `E20260001` | `Demo!2026` |
| 系统管理员 | `admin` | `Demo!2026` |
