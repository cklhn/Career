# 基于 AI 智能体的大学生职业生涯规划系统（DeepSeek 完整版）

一套面向高校大学生、职业导师/辅导员与就业指导中心的**证据驱动、可解释、可动态迭代**的智能职业生涯规划 Web 系统。系统严格按照软件工程《需求定义书》《需求跟踪矩阵》《概要设计说明书》《数据库设计说明书》实现 **M1–M10 全 10 个核心业务模块**与 **16 张 PostgreSQL 核心表**，内置基于 **DeepSeek（OpenAI 兼容协议）** 的生涯规划 AI 智能体，并具备白名单工具权限控制、结构与合规校验、自动自修复和确定性规则降级兜底能力。

---

## 一、核心亮点与业务闭环

```text
自我探索与测评（M2） ──▶ 简历智能解析与五维能力画像（M3） ──▶ 岗位与升学院校检索对照（M4）
        │                                                                      │
        ▼                                                                      ▼
成长周报与AI复盘（M7） ◀── 阶段任务拆解与幂等打卡（M6） ◀── DeepSeek 智能规划/对话/重规划（M5）
        │
        ▼
求职投递与升学日历/复盘（M8） ◀──▶ 导师授权协同与帮扶工单（M9） ◀──▶ 就业中心大屏/配置/审计（M10）
```

- **DeepSeek AI 智能体深度赋能**：
  - **智能生涯规划（M5）**：基于状态机（`QUEUED → PROFILE_LOADING → RETRIEVING → GAP_ANALYZING → PLANNING → TASK_DECOMPOSING → VALIDATING → WAITING_CONFIRMATION`）与白名单只读工具调用 DeepSeek 生成阶段里程碑、可执行周任务、验收标准、风险与未知项，支持草稿在线编辑、确认激活与版本化动态重规划。
  - **AI 生涯规划多轮对话（M5）**：自动关联学生档案、目标、当前规划与知识库片段，提供可追溯引用来源的多轮咨询。
  - **AI 简历结构化抽取（M3）**：支持 `PDF / DOCX / MD / TXT` 简历上传，由 DeepSeek 抽取经历条目并标注置信度，低置信度自动提醒学生人工核对确认。
  - **AI 成长周报复盘（M7）**：统计事实严格由数据库流水聚合（禁止模型篡改），由 DeepSeek 撰写个性化复盘与下周建议，学生可选择采纳、修改或驳回。
  - **安全边界与降级兜底**：强制 Pydantic Schema 校验、周工时与截止日期负荷校验、违禁词拦截（禁止“心理诊断”“确保录用”等表述）、失败自动修复一次；当未配置 API Key 或外部模型异常时无缝降级至 Gap 驱动的确定性规则引擎。
- **隐私合规与四重权限控制**：
  - 角色隔离（学生 / 职业导师 / 就业中心管理员 / 系统管理员）+ 行级归属校验。
  - 导师访问学生数据必须同时满足**有效指导关系 + 学生主动授权 + 数据类别在范围内 + 未撤回未过期**，撤权即时生效。
  - 所有关键写操作、脱敏导出、配置变更统一记录于只增不改的 `sys_event` 审计表。

---

## 二、功能模块全景（M1–M10）

| 模块 | 核心功能 | 已实现要点 |
| :--- | :--- | :--- |
| **M1 用户与权限管理** | 统一认证、自主注册、RBAC、档案、导师授权与撤回 | 学生与职业导师自助注册（自动初始化学生档案）；四角色登录/刷新令牌轮换/退出/密码重置；就业中心管理员与系统管理员前后端权限与界面严格隔离；学生按导师工号即时授权与一键撤权；脱敏审计日志 |
| **M2 职业测评与自我探索** | 高质量场景化题库、自定义套卷管理、深度报告与 AI 联动 | 内置霍兰德 RIASEC（36 题）、职业价值观（21 题）、非临床工作方式（15 题）共 72 道情境化题目；系统管理员支持自定义新增套卷、在线增删改题目与归档/删除；测评结果深度解读并自动驱动「目标对照」与「DeepSeek 规划/对话」 |
| **M3 简历解析与胜任力画像** | 简历解析、逐条/批量确认、五维画像、版本对比 | 支持 PDF/DOCX/MD/TXT（≤10MB）；DeepSeek 智能抽取 + 规则降级；支持逐条连续确认与批量确认入库；ECharts 五维胜任力雷达图（缺失标“证据不足”不记 0 分）与任意双版本差异对比 |
| **M4 目标岗位与院校库管理** | 就业岗位 & 升学项目库、来源与时效核验、多目标深度对照 | 同时覆盖 `POSITION` 与 `PROGRAM`（含材料与批次截止）；过期自动标注“数据待更新”；2–3 个目标并列中文能力名称/要求等级/证据来源对照（融合简历画像与档案自述技能）+ 职业测评兴趣/价值观契合参考 |
| **M5 规划智能体与目标匹配** | 主/备目标管理、DeepSeek 规划、SSE 进度、草稿编辑、重规划与对话 | 主目标/备选目标与约束设置；DeepSeek 状态机规划 + SSE 事件流；激活前在线编辑草稿；二次确认幂等事务激活；版本历史与动态重规划（保留已完成任务）；多轮 AI 生涯对话 |
| **M6 阶段任务拆解与打卡** | 里程碑、周任务看板、状态机、延期原因、正常/补卡 | 规划激活自动生成周任务；支持手工新增任务；状态机管控流转；延期/取消须填原因；幂等打卡（支持正常打卡与补卡原因、证明链接）与历史打卡流水展开 |
| **M7 成长周报与动态迭代** | 自然周聚合、DeepSeek 复盘、建议反馈、停滞预警 | 自然周任务/工时精确聚合；DeepSeek AI 复盘与规则兜底；学生采纳/修改/驳回建议；历史趋势图；滞后/停滞预警列表与标记已处理 |
| **M8 求职投递与升学路径** | 投递 Pipeline、升学材料、面试日历冲突检测、面经复盘 | 求职与升学全阶段流转；升学材料清单勾选维护；笔试/面试日程排程与**自动时间重叠冲突检测**；面试复盘知识卡并支持**一键生成补强成长任务** |
| **M9 导师协同与辅导约谈** | 授权画像查看、方案批注、约谈记录、重点帮扶工单 | 导师按授权查看学生脱敏档案、能力画像、规划与任务进展；提交规划批注与约谈记录；创建与闭环重点帮扶工单（关闭须填处置结论）；学生端可查看并回复导师批注 |
| **M10 就业中心看板与系统配置** | 业务运营与系统治理双控制台严格隔离 | **就业中心管理员（`employment_admin`）**：统计大屏与脱敏 CSV 导出、岗位与院校库维护、导师关系分配、帮扶预警规则；**系统管理员（`system_admin`）**：测评套卷自定义增删改、用户与账号治理、DeepSeek AI 参数与连通测试、数据字典发布、只读安全审计日志 |

---

## 三、技术栈与项目结构

- **前端**：Vue 3.5 + TypeScript + Vite 5 + Vue Router 4 + Pinia + Axios + ECharts 5 + Element Plus
- **后端**：Python 3.11 + FastAPI + Pydantic v2 + SQLAlchemy 2.0 (AsyncSession) + Alembic + httpx
- **AI 智能体**：DeepSeek API（OpenAI 兼容 `/chat/completions`）+ 自研白名单工具注册表、状态机编排器、Schema/合规校验器与确定性降级引擎
- **数据与基础设施**：PostgreSQL 16（16 张核心业务表）+ Redis 7 + Nginx 1.27 + Docker Compose

```text
Career/
├── compose.yaml                  # Docker Compose 四服务编排（独立项目 career-ai-v2，默认端口 8081）
├── .env.example                  # 环境变量模板（含 DeepSeek 默认地址与模型名）
├── backend/
│   ├── Dockerfile
│   ├── alembic/                  # 数据库迁移（0012_rebuild_v1_schema 严格按设计建齐 16 张表）
│   ├── sql/v1_schema.sql         # 16 张核心表 PostgreSQL DDL 脚本
│   ├── app/
│   │   ├── agents/               # deepseek_agent.py（DeepSeek客户端、白名单工具、状态机、校验与降级）
│   │   ├── api/v1/               # M1–M10 REST & SSE 路由（统一 /api 前缀与 Result<T> 响应）
│   │   ├── services/             # 业务服务层（认证、测评、简历画像、目标、规划任务周报、去向导师管理）
│   │   ├── repositories/         # SQLAlchemy 2.0 异步仓储 + 测试用内存仓储
│   │   ├── models/v1/            # 16 张核心表 ORM 模型
│   │   ├── seed/ & cli/seed.py   # 幂等演示种子数据初始化工具
│   └── tests/                    # 单元测试 + 全链路 API 集成测试
├── frontend/
│   ├── Dockerfile                # Node 22 构建 + Nginx 1.27 静态托管
│   └── src/
│       ├── components/           # EChartBox.vue、ProgressRing.vue
│       ├── layouts/              # 学生 / 导师 / 管理员三角色布局
│       └── features/             # M1–M10 页面组件与 Vitest 单元测试
├── infra/nginx/default.conf      # 反向代理、SSE 无缓冲与 15MB 上传配置
├── scripts/
│   ├── smoke.sh                  # macOS/Linux 一键全链路冒烟测试脚本（含 DeepSeek 实测）
│   └── smoke.ps1                 # Windows PowerShell 冒烟测试脚本
└── docs/
    ├── design/                   # 需求定义书、需求跟踪矩阵、概要设计说明书、数据库设计 SQL/XLSX/ER图
    ├── deployment.md             # 详细部署与运维说明
    ├── demo-script.md            # 演示脚本
    └── requirements-traceability.md
```

---

## 四、快速部署指南（Docker Desktop 推荐）

### 4.1 前置环境
- 已安装 **Docker Desktop**（支持 Docker Compose v2）
- 如需启用 DeepSeek AI 规划、多轮对话、智能简历解析和 AI 周报复盘，请准备一个有效的 **DeepSeek API Key**（从 [DeepSeek 开放平台](https://platform.deepseek.com/) 获取）。未配置密钥时系统仍可 100% 正常运行并自动降级为规则引擎。

### 4.2 第一步：配置环境变量 `.env`

在项目根目录复制环境变量模板：

```bash
cp .env.example .env
```

编辑 `.env` 文件，填入至少 32 位随机 `JWT_SECRET` 以及你的 DeepSeek API Key：

```env
# JWT 签名密钥（至少 32 位随机字符，生产环境务必替换）
JWT_SECRET=请替换为至少32位随机安全字符串例如openssl_rand_hex_32

# 前端对外访问端口（默认 8081；如需改为 8080 直接修改即可）
FRONTEND_PORT=8081

# 统一 AI 模型网关配置（OpenAI 兼容接口）
MODEL_BASE_URL=http://aigw.dlut.edu.cn/v1
MODEL_API_KEY=sk-你的模型网关密钥
MODEL_NAME=DeepSeek-V4-Flash-0731-W8A8
MODEL_TIMEOUT_SECONDS=60
MODEL_TEMPERATURE=0.3
MODEL_TOP_P=1.0
MODEL_MAX_TOKENS=2048
MODEL_FREQUENCY_PENALTY=0.0
MODEL_PRESENCE_PENALTY=0.0
MODEL_STREAM=false
```

> **支持参数说明**：后端客户端完整兼容 `temperature`（0–2）、`top_p`（0–1）、`max_tokens`（≥1）、`frequency_penalty`（-2–2）、`presence_penalty`（-2–2）、`stop`（≤4 项）、`seed`、`n`（≥1）、`stream`（自动兼容 JSON 与 SSE 分块响应）、`response_format`、`tools` / `tool_choice`、`logprobs` / `top_logprobs`（0–20）、`logit_bias` 及审计用 `user` 标识。

> **安全提醒**：`.env` 已在 `.gitignore` 中忽略，**切勿将包含真实 `MODEL_API_KEY` 或生产 `JWT_SECRET` 的 `.env` 提交至 Git 仓库**。

### 4.3 第二步：一键构建并启动四服务容器栈

```bash
docker compose up --build -d
```

等待约 15–30 秒后检查容器健康状态：

```bash
docker compose ps
```

当 `postgres`、`redis`、`backend`、`frontend` 四个服务均显示 `Up (healthy)` 时即启动成功（后端容器启动时会自动执行 `alembic upgrade head` 建立全部 16 张数据表）。

### 4.4 第三步：初始化演示种子数据

执行一次幂等种子脚本（可重复执行，不会产生重复记录）：

```bash
docker compose exec backend python -m app.cli.seed
```

脚本会自动初始化：
- 4 个演示角色账号与角色字典
- 3 套职业探索测评量表（RIASEC 职业兴趣、职业价值观、工作方式倾向）
- 6 项基础技能词典、学院/专业/行业字典、3 条预警规则、提示词模板
- 4 个就业岗位目标 + 2 个升学院校项目目标
- 默认学生与导师的初始授权关系

### 4.5 第四步：验证访问

- **浏览器访问前端**：打开 [http://localhost:8081](http://localhost:8081)
- **接口健康检查**：打开 [http://localhost:8081/api/health](http://localhost:8081/api/health)（返回 `{"code":0,"message":"成功","data":{"status":"ok"},...}`）
- **交互式 API 文档（Swagger）**：后端内部暴露 `/docs`，可通过容器调试查看全部 OpenAPI 契约。
- **一键全链路冒烟测试**（自动验证健康检查、四角色登录、DeepSeek 连通性、AI 规划/激活/打卡/AI 周报、导师协同与脱敏 CSV 导出）：
  ```bash
  bash scripts/smoke.sh
  ```

### 4.6 常用运维命令

```bash
# 查看实时日志
docker compose logs -f backend

# 修改 .env（如更换 DeepSeek API Key）后立即生效
docker compose up -d

# 停止容器（保留 PostgreSQL 数据与上传简历）
docker compose down

# 彻底重置演示环境（清空数据卷并重新初始化演示数据）
docker compose down -v && docker compose up -d && docker compose exec backend python -m app.cli.seed
```

---

## 五、本地源码开发与自动化测试

### 5.1 后端开发与测试（Python 3.11+）

```bash
cd backend
python -m venv .venv
source .venv/bin/activate      # Windows: .\.venv\Scripts\activate
pip install -e ".[dev]"

# 运行全部后端单元测试与集成测试
pytest -q -p no:cacheprovider

# 启动本地开发服务（内存装配，无需外部数据库即可调试）
uvicorn app.main:create_app --factory --reload --port 8000
```

### 5.2 前端开发与测试（Node 22+ / pnpm）

```bash
cd frontend
pnpm install

# 运行全部前端 Vitest 组件测试
pnpm test --run

# 类型检查与生产构建
pnpm build

# 启动本地开发服务器（自动代理 /api 至 127.0.0.1:8000）
pnpm dev
```

---

## 六、演示账号与完整使用指南

### 6.1 内置演示账号（统一密码：`Demo!2026`）

| 角色 | 登录账号 | 密码 | 密码找回校验码 | 登录后首页 |
| :--- | :--- | :--- | :--- | :--- |
| **学生** | `20260001` | `Demo!2026` | `2004-01-01` | `/`（学生成长中心） |
| **职业导师/辅导员** | `T20260001` | `Demo!2026` | `MENTOR-2026` | `/mentor`（导师工作台） |
| **就业中心管理员** | `E20260001` | `Demo!2026` | `EMPLOY-2026` | `/admin`（管理数据中心） |
| **系统管理员** | `admin` | `Demo!2026` | `ADMIN-RESET` | `/admin`（管理数据中心） |

> 以上演示账号仅用于教学与评估演示，上线生产前请务必禁用或重置密码。

### 6.2 推荐全流程体验路径

#### 1. 学生端闭环体验（登录 `20260001`）
1. **完善个人档案（`/profile`）**：填写院系、专业、GPA、**每周可用学习小时**（如 `12`）、期望城市和技能标签并保存。
2. **职业测评与工作偏好（`/assessments`）**：完成任一量表（支持断点续答）并查看 ECharts 维度报告、提交自我修订反馈；在「工作偏好与反思」标签页记录协作/节奏/课程偏好。
3. **简历解析与五维画像（`/competencies`）**：上传个人 `.pdf` / `.docx` / `.md` / `.txt` 简历（可使用 `backend/tests/fixtures/smoke_resume.txt`），由 DeepSeek 自动抽取能力条目，人工核对修改等级后确认入库，点击「更新能力画像」查看 ECharts 五维雷达图，支持加载历史版本做双版本对比。
4. **职业目标探索与对照（`/targets`）**：按「就业岗位 / 升学项目」筛选，勾选 2–3 个目标点击「比较所选目标」，查看硬性门槛、可发展差距、未知项与升学批次/材料；选定一个主目标（也可额外保存备选目标）。
5. **DeepSeek 智能规划、对话与动态重规划（`/planning` & `/plans/history`）**：
   - 点击「生成规划草稿」，查看智能体状态机轨迹、DeepSeek 生成的阶段里程碑、预拆解周任务、来源依据、未知项与风险；
   - 点击「编辑规划草稿」在线微调标题/摘要，确认无误后点击「准备激活 → 确认激活」；
   - 点击「AI 生涯对话助手」与 DeepSeek 进行多轮生涯规划咨询；
   - 进入「规划版本与重规划」填写调整原因生成 `2.0` 新版本，验证历史已完成任务完整保留。
6. **周任务看板与幂等打卡（`/tasks`）**：筛选任务、新增手工任务、流转任务状态、执行正常打卡或补卡（记录工时与证明链接）、展开查看打卡流水，或填写延期原因调整截止日。
7. **成长周报与停滞预警（`/reports`）**：点击「生成本周复盘」查看数据库精确聚合的指标与 DeepSeek 复盘建议，提交「采纳 / 修改 / 驳回」反馈，并查看/处理进度滞后预警。
8. **求职与升学路径管理（`/outcomes`）**：创建求职投递或升学申请记录、推进流程阶段、勾选申请材料清单、录入面试日程并切换到「面试日历与冲突检测」查看时间冲突提示、填写面试复盘卡并一键生成补强成长任务。
9. **隐私授权与撤权（`/privacy`）**：点击「管理导师授权」，可按导师工号（如 `T20260001`）创建授权或一键撤销已有授权。

#### 2. 导师端协同与安全验证（无痕窗口登录 `T20260001`）
1. 在「导师工作台」点击已授权学生（如 `#1001`），查看脱敏档案、能力画像摘要、规划版本与任务完成度；
2. 提交「规划批注」、登记「辅导约谈记录」、创建并填写处置结论关闭「重点帮扶工单」；
3. 切回学生端「概览 → 查看导师批注与约谈」即可看到并回复导师批注；若学生在「隐私授权」中点击「撤销授权」，导师端再次点击该学生将立即返回 `403` 拦截提示。

#### 3. 就业指导中心工作台（登录 `E20260001`）
1. **统计大屏与脱敏导出**：查看实时业务指标、ECharts 分布图、脱敏学生预览与一键下载脱敏 CSV（自动写入审计日志）；
2. **岗位与院校库维护**：新增就业岗位或升学项目草稿并一键发布或置为过期；
3. **导师关系分配**：为指定导师与学生建立指导关系；
4. **帮扶预警规则**：启停基于任务延期/打卡停滞等可核验业务事实的帮扶提醒规则。

#### 4. 系统管理与安全配置台（登录 `admin`）
1. **测评套卷管理**：自定义新增测评套卷、在线新增/编辑/删减题目与反向计分、停用或删除套卷（存在历史答卷自动归档保护历史报告）；
2. **用户与账号管理**：查看全站注册学生/导师/管理员账号，支持启停与锁定解锁；
3. **AI 参数与数据字典**：发布新版本学院/专业/技能字典、查看脱敏 DeepSeek 配置并点击**「测试 DeepSeek 连通性」**实时验证模型接口；
4. **安全审计日志**：系统管理员专属只读检索脱敏后的全站安全审计流水；
5. **全站运行概览**：查看系统整体业务规模。

---

## 七、16 张核心 PostgreSQL 数据表一览

| 模块 | 表名 | 用途说明 |
| :--- | :--- | :--- |
| 基础/M10 | `sys_dict` | 版本化数据字典（角色、量表题库、技能词典、学院专业、预警规则、提示词模板） |
| M1 | `sys_user` | 四角色统一用户、密码哈希、失败锁定、脱敏联系方式 |
| M1 | `student_profile` | 学生学业背景、每周可用工时、技能/经历/约束、职业偏好与自我反思 |
| M1/M9 | `mentor_relation` | 导师指导关系、授权范围、数据类别、有效期与撤回记录 |
| M2 | `assessment_record` | 测评草稿与提交记录、确定性维度得分、冻结报告快照与学生反馈 |
| M3 | `resume_document` | 简历文件元数据、解析状态、抽取草稿与确认时间 |
| M3 | `competency_profile` | 五维胜任力画像版本快照、证据引用、覆盖率与规则版本 |
| M4 | `career_target` | 就业岗位（`POSITION`）与升学院校（`PROGRAM`）统一目标库 |
| M5 | `career_goal` | 主/备职业目标、优先级权重、截止日期、工时与硬/软约束 |
| M5 | `agent_run` | AI 规划与对话运行记录、状态轨迹、模型/Token/耗时、检索引用与校验结果 |
| M5 | `career_plan` | 生涯规划版本链、里程碑定义、确认与激活时间戳 |
| M6 | `growth_task` | 里程碑拆解任务与手工任务、状态机、延期原因与打卡次数 |
| M6 | `task_checkin` | 幂等打卡流水（当日/补卡、实际小时、证明材料） |
| M7 | `growth_weekly_report` | 自然周聚合指标、AI/规则复盘建议、学生反馈与版本号 |
| M8 | `outcome_track` | 求职投递与升学申请记录、阶段流水、面试日程、材料清单与复盘 |
| 横切 | `sys_event` | 统一事件中心（只增安全审计、进度预警、导师批注/约谈/帮扶工单） |

---

## 八、常见问题排查（FAQ）

1. **访问 `http://localhost:8081` 被本机代理拦截（提示 403 / Port not allowed）？**
   - 若电脑开启了全局 HTTP 代理软件，请将 `localhost,127.0.0.1` 加入代理绕过列表（Bypass/No-Proxy）；命令行测试时使用 `curl --noproxy '*' http://localhost:8081/api/health`。
2. **智能规划页显示“规则生成”而不是“DeepSeek AI 生成”？**
   - 检查 `.env` 中 `MODEL_API_KEY` 是否正确填写并执行了 `docker compose up -d` 重载环境变量；也可登录管理员账号在「字典/预警与 AI 参数」页点击「测试 DeepSeek 连通性」查看具体原因（如余额不足、超时或网络受限）。
3. **如何避免与原项目容器（8080 端口）冲突？**
   - 本仓库 [compose.yaml](compose.yaml) 已使用独立项目名 `career-ai-v2`、独立镜像名（`career-ai-v2-backend:latest`、`career-ai-v2-frontend:latest`）、独立数据卷与默认端口 `8081`，可与旧版 `career_planning`（`8080`）同时运行互不干扰。
4. **如何备份或重置演示数据库？**
   - 重置：`docker compose down -v && docker compose up -d && docker compose exec backend python -m app.cli.seed`
   - 备份：`docker compose exec -T postgres pg_dump -U career career > backup.sql`
