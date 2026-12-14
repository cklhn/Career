# Career 本地验收测试

在本机用演示账号跑通学生、导师、就业中心和系统管理员的主要操作，核对接口响应与页面表现。可独立运行，不改变现有 pytest、Vitest 和打包流程。

| 检查 | 范围 | 入口 |
| --- | --- | --- |
| F01–F42 | 概要设计 M1 至 M10 的 37 个功能编号，包括证据确认、规划激活、打卡、历史周报、面试冲突和管理端统计 | [verify_flows.py](verify_flows.py) |
| R01–R86 | 需求跟踪矩阵的 12 个页面，包括文案、尺寸、菜单跳转、输入边界、测评续答和导师授权 | [rtm.json](rtm.json) 和 [verify_ui.py](verify_ui.py) |

R 编号沿用矩阵“设计用RTM”的序号，每项只判断代码中列出的观察条件。例如 R09 检查四个角色登录后的页面，未计时验证锁定期限。R56 结合 F11 检查低覆盖率下的画像生成行为，两项可能指向同一问题。

## 从仓库根目录运行

使用 Python 3.11 至 3.13、Node.js 22 或更高版本和 pnpm。先创建并激活虚拟环境。已有后端开发环境可跳过此步。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

在 macOS 或 Linux 上可用 `python3 -m venv .venv` 和 `source .venv/bin/activate`。随后在已激活的环境中执行以下命令。

```sh
python -m pip install -e "./backend[dev]"
pnpm --dir frontend install --frozen-lockfile
pnpm --dir frontend run build
pnpm --dir qa install --frozen-lockfile
```

默认使用本机 Edge。若改用 Playwright 提供的 Chromium，先运行 `pnpm --dir qa exec playwright install chromium`，再设置环境变量 `QA_CHANNEL=chromium`。PowerShell 使用 `$env:QA_CHANNEL = "chromium"`，Bash 使用 `export QA_CHANNEL=chromium`。

```sh
python qa/run.py
```

[run.py](run.py) 为每次执行创建独立的 `qa/results/<时间戳>/` 目录。可通过 `QA_OUT` 更改输出根目录。修改前端后需重新执行构建。运行使用临时内存仓储和规则引擎，不需数据库服务或模型密钥。浏览器和接口场景使用相互独立的演示实例。[run_browser.py](run_browser.py) 在本机回环地址的临时端口提供前端和 API，调用 [browser.cjs](browser.cjs) 并在退出时关闭服务。

| 退出码 | 含义 |
| --- | --- |
| 0 | 两组共 128 项全部通过 |
| 1 | 两组均已跑完，至少一项 NG。接口组发现差异时仍会执行页面组 |
| 2 | 流程中断或记录不全。应先检查终端报错、前端构建、依赖和浏览器环境 |

## 复查结果

- `flows.json` 按 F 编号记录前置条件、步骤、预期、实测、请求路径和 HTTP 状态。
- `ui_cases.json` 按 R 编号记录判定、问题编号及截图索引。FN 表示功能行为差异，VR 表示版本差异，UI 表示样式或文案差异。
- `browser.json` 保存页面可见文字、控件测量、路由和操作结果。`screens/U*.png` 为 1440 × 960 截图。默认结果目录已被 Git 忽略。
- 仅复测接口可执行 `python qa/verify_flows.py`。分步运行时，三个脚本直接写入同一个 `QA_OUT` 目录，默认是 `qa/results/`。依次执行 `verify_flows.py`、`run_browser.py` 和 `verify_ui.py`，页面判定需要前两步的记录。

## 已知差异

在 [4727191](https://github.com/cklhn/Career/tree/4727191760e329c41cc37455f8032e0218d097b1) 的本地演示环境下，接口组 39 项通过、3 项未通过，页面组 36 项通过、50 项未通过。总计 75 项通过、53 项未通过。此处仅记录基准版本的结果，每次执行均按当前观察值重新判定。

优先复核 F11 的画像覆盖率门槛、F28 的历史周任务统计、F39 的激活规划计数和 R47 的重测冷却提示。原型与当前页面存在版本差异，浏览器和字体也会影响样式测量。需结合采用的需求版本判断每条差异。在线模型、生产数据库和负载性能需单独验证。
