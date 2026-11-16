# 知鉴 KnowLens

[English](README.md) | 简体中文

**有出处的回答，会进化的知识。**

部门级知识问答与经验演进智能体：把部门文档、图片、录音变成可检索、可引用、可核验的知识，并通过“候选 → 审核 → 规则 / 画像 → 发行版”的闭环持续进化；提供 193 项功能、驾驶舱总览、智能体平台（智能体、1,137 个可安装开源技能、专家、团队、工作流、自动化），以及自研的事件驱动智能体运行时（Harness）。

![License](https://img.shields.io/badge/license-MIT-blue.svg)
![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)
![Version](https://img.shields.io/badge/version-0.3.0-green.svg)

## 截图

| 驾驶舱 | 知识空间 |
|---|---|
| ![驾驶舱](docs/images/dashboard.png) | ![知识空间](docs/images/knowledge.png) |

| 智能问答 | 经验中心 |
|---|---|
| ![问答](docs/images/chat.png) | ![经验中心](docs/images/experience.png) |

| 数字员工工作台 |
|---|
| ![任务中心](docs/images/tasks.png) |

## 功能

| 能力 | 说明 |
|---|---|
| 空间 / 库隔离 | 空间为物理与权限边界；空间内可勾选多库联合检索，跨空间不可联合 |
| 五阶段问答 | 范围路由 → 逐页取证 → 充分性检查 → 四段式回答 → 引用核验 |
| 可核验引用 | 引用精确到文档页码，可展开原文；无效引用自动剔除 |
| 双窗口问答 | 库内问答与临时资料问答；库详情右下角提供单库迷你问答 |
| 知识空间可溯源问答 | 在当前库/当前文档内直接提问；选中任意文字或数字可问"这个数怎么来的"；溯源卡给出文档/页码/段落/图片、计算公式与输入出处，并可跳回原文高亮；面板会话按范围持久化 |
| 网页入库 | 粘贴公开网页链接，预览抽取的 Markdown，打标签后进入当前库的索引流程 |
| 多模态入库 | PDF（文本 / 扫描 / 图文混排）、Word、PPT、Excel、Markdown、图片、录音 |
| 图片理解 | 逐张转写文字并生成语义说明，按版面 / 文档顺序写入正文，参与检索与引用 |
| 录音管线 | ffmpeg 归一 → ASR → 带时间码转录 → 结构化会议纪要（议程 / 结论 / 行动项 / 术语） |
| 经验演进 | 候选抽取、三级去重、人工审核、规则 / 画像、空间级发行版、版本化与回滚、证据回放 |
| 驾驶舱 | 知识健康、问答判定、入库趋势、库健康、风险待办、模型调用量 |
| 智能体运行时（Harness） | 事件驱动的追加式会话日志：turn → step → 工具循环，逐步流式输出、审批、取消、回放与 JSONL 导出；每一步都可见、可审计 |
| 数字员工工作台 | `/tasks`：三栏任务工作台——左侧任务与能力导航，中间任务对话与执行步骤，右侧产物 / 全部文件 / 变更 / 预览；每个任务独占 Harness 会话与工作区 |
| 模式、技能与自动化 | Ask（只读）/ Craft（执行）/ Plan（先计划再确认）；已安装技能自动匹配；cron 周期任务或单次任务、Webhook 入站、应用内 / 企微 / Slack 连接器 |
| 办公文档交付 | `office_write` 生成 Word / Excel / PPT；二进制产物可提取文本预览并下载 |
| 项目协作 | 项目内成员与 owner/editor/viewer 角色、成员管理、项目动态、按成员过滤任务 |
| 远程助理 | 企微 / QQ / 通用 IM Webhook 通道，可远程列任务、查看、继续、接受、重试和直接下任务，支持 HMAC 签名 |
| 文档源连接器 | 腾讯文档 / ima / 乐享：配置网关地址与 access token，或 OAuth2 client credentials 自动换取 token，把账号文档同步到共享工作区 |
| 工作区与差异 | 选择/新建服务端工作区，或从本机导入文件夹；文件修订生成行级红绿 diff |
| 桌面与移动 | `python run_desktop.py` 使用 pywebview 原生窗口并内嵌服务；`dist/KnowLens/KnowLens.exe` 是 PyInstaller 打包版；同时保留 Tauri 2 壳 + PWA manifest/service worker |


## 智能体平台（0.3.0）

知识内核同时就是一个智能体平台：智能体、技能、专家、团队、工作流与自动化，和知识问答共用同一个进程、同一个数据库、同一个界面。

| 能力 | 说明 |
|---|---|
| 智能体 | 配置角色、模型、温度、推理步数、知识范围、技能与工具权限；发布时生成版本快照，可回滚 |
| 统一工作台 | 知识、智能体、专家、团队、工作流、Excel 问数共用一个输入区；附件、运行表单、轨迹同屏 |
| AI 创建 | 说一句目标，AI 生成可校验的工作流/智能体/团队草稿，最多追问 3 个问题，不自动发布 |
| 分享与产物 | 只读对话分享链接、产物独立页面、智能体版本对比 |
| 外部运行时 | 可选接入 zdata-agent-starter：发现其智能体/团队/工作流，在同一对话中运行（`ZDATA_BASE_URL`） |
| Excel 问数 | 上传 xlsx/xls/csv，识别工作表与列，用自然语言提问；生成的 pandas 在 AST 校验后的子进程执行，返回结果表与可选图表 |
| 技能市场 | 集成 **1,137 个开源技能**（来自 4 个开源仓库，仅存元数据）；按需安装、分类/许可筛选、链接导入，也可自定义提示词 / HTTP / 脚本 / MCP 技能，并组合成一级对象“技能包” |
| 专家广场 | 把已发布智能体包装成可检索的专家，支持专长标签、评分与咨询次数 |
| 团队协作 | 圆桌、主管调度、交接三种策略，可指定综合智能体与最大轮次 |
| 工作流 | 类型化 DAG（LLM / 智能体 / 技能 / 工具 / 知识 / 条件 / 并行 / 审批 / 延时），JSON 编辑、实时流程图、运行追踪、审批后继续 |
| MCP 注册表 | 浏览官方 MCP 服务目录，读取工具列表，把远程服务接入为可执行技能 |
| 工具 | 服务端白名单：知识检索、计算器、JSON 查询、时间、HTTP（防 SSRF）、文件读取、网页搜索；每次调用留痕；支持带深度上限的智能体互相委派 |
| 记忆与进化 | 会话历史、用户/智能体/空间/全局记忆、从纠正与失败运行中抽取候选、人工审核后注入提示词 |
| 评测 | 每个智能体可建评测集，关键词命中计分，得分绑定版本 |
| 自动化 | 五段式 cron 定时运行智能体或工作流，支持立即运行、下次时间与历史记录 |
| 运营 | X-User-Id 身份与 admin/editor/viewer 角色、发布审核、审计日志、产物与用量概览 |
| 全局搜索 | `Ctrl/Cmd+K` 搜索文档、智能体、技能、专家、团队、工作流、会话与记忆 |
| 中英界面 | 所有界面文案集中在 `web/i18n.js`，在设置中一键切换，无需构建 |

平台层是增量实现：原有路由与数据表不变；设置 `KNOWLENS_PLATFORM=0` 可恢复纯 0.2.0 行为。

## 架构

```
浏览器（原生 JS + ECharts，无构建步骤）
   │ REST / SSE
FastAPI 服务（单进程、单端口）
   ├─ 知识：问答路由 → PageIndex 工具循环 → 引用核验
   ├─ 入库管线：PDF / Office / 图片 / 录音 → 层级树 → 索引
   ├─ 经验引擎：候选 → 审核 → 规则 / 画像 → 发行版 → 注入
   ├─ 平台：智能体 / 技能 / 专家 / 团队 / 工作流 / 工具 / 记忆
   └─ 存储：SQLite（WAL）+ 文件（索引 / 原文 / OCR 缓存 / 运行产物）
```

```
knowlens/            后端包（FastAPI、问答、入库、演进、视觉、音频）
knowlens/platform/   智能体平台（智能体、技能、运行时、工具、工作流、运营）
catalog/             开源技能目录（1,137 条，仅元数据）
design/              五轮设计推演与功能清单
web/                 前端（index.html / app.js / 主题与组件样式 / vendor）
vendor/pageindex/    内嵌 PageIndex 检索引擎（MIT）
scripts/             启动、发行版注入、发布构建
tests/               不依赖模型的核心测试
docs/                架构、使用指南、运维手册、图片
data/                运行时数据（不入库）
```

## 快速开始

要求：Python 3.10+；可选 ffmpeg（录音转写）。

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # 填写模型端点与密钥
python run.py                      # 打开 http://127.0.0.1:8633
```

Windows 也可直接运行 `scripts\start.bat`。

### Docker

```bash
cp .env.example .env               # 填写模型配置
docker compose up -d --build
# http://127.0.0.1:8633，数据持久化在 ./data
```

服务默认只监听 `127.0.0.1`。如需局域网访问，请设置 `KNOWLENS_HOST=0.0.0.0` 并在反向代理层增加认证与 TLS。

## 配置

所有配置通过环境变量或项目根目录 `.env` 提供，代码中不含密钥。

| 变量 | 默认值 | 说明 |
|---|---|---|
| `LLM_MODEL` | `mimo-v2.6-pro` | 主模型（OpenAI 兼容） |
| `LLM_API_KEY` | 空 | 主模型密钥 |
| `LLM_BASE_URL` | 空 | 主模型端点（OpenAI 兼容 `/v1`） |
| `FALLBACK_MODEL` / `FALLBACK_API_KEY` / `FALLBACK_BASE_URL` | 空 | 备用 Anthropic 兼容通道，启动探测失败时回退 |
| `KNOWLENS_HOST` | `127.0.0.1` | 监听地址 |
| `KNOWLENS_PORT` | `8633` | 端口 |
| `KNOWLENS_HOME` | `./data` | 数据目录 |
| `KNOWLENS_PDF_BACKEND` | 自动 | `pdfplumber` 强制宽松许可后端；安装 PyMuPDF 时默认用其加速 |

## 使用流程

1. **建空间**：空间是知识隔离边界的最高层级。
2. **建库**：库是空间内的检索单元；问答时可勾选多库联合。
3. **上传**：支持多选、整文件夹（递归子目录）与拖拽；可勾选标签；可选择是否启用图片理解。
4. **查看内容**：文档抽屉提供逐页浏览 / 结构树 / 标签编辑 / 图片理解清单（预览、转写、说明、单图重识别）。
5. **提问**：输入卡中选择库与标签后提问。回答分四段：结论（能 / 不能 / 有条件 / 未覆盖）、依据（带引用）、方法或改进（推断内容明确标注）、缺失资料。展开“中间过程”可查看路由、工具调用与人话化的原始数据。
6. **经验中心**：审核候选（支持证据回放）、维护规则、查看与回滚发行版、查看蒸馏历史。
7. **驾驶舱**：查看知识健康、问答质量、入库趋势、风险待办与模型调用量。
8. **知识空间内问答**：在库详情右侧打开助手，或直接选中正文中的文字/数字问"这个数怎么来的"；回答带溯源卡，点"打开原文"跳页并高亮；面板会话按库/文档范围持久化。

## 多模态说明

| 输入 | 处理方式 | 引用页码 |
|---|---|---|
| 独立图片 | 视觉模型转写文字 + 语义说明，作为文档入库 | 第 1 页 |
| 扫描 / 图片型 PDF | 自动判定后逐页渲染整页 OCR | 原始 PDF 页码 |
| 文字 PDF + 内嵌图片 | 文本块与图片块按阅读顺序（含双栏启发式）拼装，图片逐张理解 | 原始 PDF 页码 |
| Word | 按正文 XML 顺序提取段落 / 表格 / 图片 | 伪页 |
| PPT | 按幻灯片内形状位置排序，图片逐张理解 | 幻灯片即页 |
| 录音 | ffmpeg + ASR + 结构化纪要，作为文档入库 | 伪页 |

图片理解结果以 `【图片理解 · 第N页 · 图M（类型）】转写/说明` 写入正文，因此可被正常检索与引用。OCR 结果按图片 SHA-256 缓存在数据目录，重建索引不会重复调用。单图失败会记录并显示“图片部分失败”，不影响其他内容。

PDF 默认使用 **pdfplumber + pypdfium2**（宽松许可）；如自行安装 PyMuPDF，可获得更快的版面分析（其 AGPL 许可由使用者自行承担）。

## 经验演进

- **来源**：文档入库（含会议纪要）、问答纠正。
- **去重**：已批准 / 已拒绝同义候选静默；与生效规则同义时记一次纠偏；待审同义候选合并证据。
- **人工把关**：候选必须审核通过才进入问答提示词；模型不会自动改写规则。
- **发行版**：每次问答注入当前 digest；版本化、可回滚、超 20KB 拒绝渲染并保留旧版。

## 智能体运行时（Harness）

`knowlens/harness/` 是纯 Python 的事件驱动运行时（不依赖 Node、不依赖任何外部 CLI）：

- 追加式会话事件日志（`harness_sessions / harness_events / harness_approvals / harness_artifacts`），可导出 JSONL。
- turn → step → 流式模型 → 工具流水线，支持审批、取消、重试与确定性上下文压缩。
- 工具风险分级（`read / write / external / danger`），高风险需审批，大输出落 artifact。
- `/api/harness/*` 提供会话、SSE 运行、事件回放、审批、取消与导出；运行控制台位于 `/harness`。

## 本地文件、Office 与桌面客户端

- `/tasks` 的「本地文件」页可授权本机目录，支持浏览、文件名/内容搜索、文本编辑、版本与回收站。
- Office 文档通过 Windows Office COM 直接打开/修改/保存，保留样式与加粗等格式；支持 docx / xlsx / pptx 与 PDF 导出。
- 数字员工工具：`local_grants / local_list / local_read / local_write / office_open / office_edit / office_commit`。
- 桌面启动：

```bash
pip install -r requirements.txt -r requirements-desktop.txt
python run_desktop.py            # pywebview 原生窗口，内嵌服务
python run_desktop.py --browser  # Chrome/Edge 应用窗口
python scripts/build_desktop.py  # PyInstaller，产物 dist/KnowLens/KnowLens.exe
```

- 窗口先显示启动画面，服务就绪后自动进入工作台；关窗收到托盘，托盘菜单可退出；重复启动会聚焦已有窗口。
- 安装版注册 `knowlens://tasks/42` 深链接；代码签名、更新清单与发布检查见 `docs/release.md`。

- 首次使用桌面版会要求初始化本机管理员；Web 端登录页为 `/login`，设置页可改密、创建/撤销 API Key。
- 本地文件 API 位于 `/api/localfiles/*`，Office API 位于 `/api/office/*`；所有路径限于已授权目录。
- 共享/服务器部署请设置 `KNOWLENS_AUTH_MODE=enforced`，并在首次启动完成管理员初始化；桌面版默认强制初始化。
- 模型网关：`/api/gateway/providers|models|usage`，支持 OpenAI/Anthropic 兼容提供商、租户凭证与成本统计。模型菜单已接入网关。
- 终端页：在授权目录内运行测试/构建命令与 Git；不支持 shell 元字符与依赖安装，Agent 调用默认需要审批。指标：`/api/observability/metrics`。

## 数据与安全

- 默认无遥测；数据只保存在本机数据目录。
- 上传内容与问题会发送给你配置的模型端点；请遵守组织的数据合规要求。
- 密钥只从环境变量 / `.env` 读取，不进入仓库。
- 备份：停止服务后备份整个数据目录即可。
- 漏洞报告：请使用 GitHub Security Advisory，详见 [SECURITY.md](SECURITY.md)。

## API 概览

| 方法 | 路径 | 用途 |
|---|---|---|
| GET | `/api/status` | 服务与模型状态 |
| GET | `/api/dashboard?space_id=` | 驾驶舱聚合 |
| GET/POST | `/api/spaces` | 空间 |
| GET/POST | `/api/spaces/{id}/libraries` | 库 |
| POST | `/api/documents/upload` | 上传（多文件 / 文件夹，`vision=1/0`） |
| GET | `/api/documents/{id}/pages/{n}` | 读取页面原文 |
| GET | `/api/documents/{id}/images` | 图片理解记录 |
| POST | `/api/qa/stream` | 问答（SSE） |
| POST | `/api/feedback` | 采纳 / 纠正 |
| GET/POST | `/api/candidates/...` | 候选审核与证据 |
| GET/POST | `/api/spaces/{id}/digest` | 发行版 |
| POST | `/api/harness/sessions` | 创建 Harness 会话 |
| POST | `/api/harness/sessions/{id}/run` | 运行一轮（SSE 事件流） |
| GET | `/api/harness/sessions/{id}/events` | 回放事件日志 |
| POST | `/api/harness/sessions/{id}/resume` | 从最后一个完整步骤续跑 |
| POST | `/api/harness/sessions/{id}/fork` | 分叉会话历史 |
| POST | `/api/harness/approvals/{id}` | 批准 / 拒绝工具调用 |
| POST | `/api/harness/questions/{id}` | 回答 `ask_user` 提问 |
| GET/POST | `/api/orchestrator/tickets` | 任务看板与创建任务 |
| POST | `/api/orchestrator/tickets/{id}/{action}` | 接受 / 重试 / 停止 / 追问 |
| GET/POST | `/api/orchestrator/triggers` | 周期自动化 |
| POST | `/api/orchestrator/hooks/{token}` | Webhook 入站触发 |
| GET/POST | `/api/orchestrator/connectors` | 结果推送连接器与文档源 |
| POST | `/api/orchestrator/connectors/{id}/sync` | 同步腾讯文档 / ima / 乐享文档 |
| GET/POST | `/api/orchestrator/projects` | 项目、成员、角色与动态 |
| GET/POST | `/api/orchestrator/remote/channels` | 远程助理通道 |
| POST | `/api/orchestrator/remote/hooks/{token}` | IM Webhook 入站 |
| GET | `/api/harness/sessions/{id}/changes` | 行级文件差异 |
| GET/POST | `/api/harness/workspaces` | 工作区选择与导入 |
| GET/POST | `/api/platform/agents` | 智能体 CRUD、发布、版本、运行（SSE） |
| GET | `/api/platform/skills/catalog` | 检索 1,137 个开源技能 |
| POST | `/api/platform/skills/install` | 安装目录技能 |
| GET/POST | `/api/platform/experts`、`/teams` | 专家与团队，运行（SSE） |
| GET/POST | `/api/platform/workflows` | 类型化 DAG、校验、运行（SSE） |
| GET | `/api/platform/runs/{id}` | 运行步骤与产物 |
| GET/POST | `/api/platform/schedules` | cron 自动化 |
| GET | `/api/platform/search?q=` | 全局搜索（命令面板） |
| GET | `/api/platform/overview` | 平台指标与 14 天趋势 |

## 开发与测试

```bash
python -m compileall -q knowlens scripts tests
python -m unittest discover -s tests -v     # 58 个测试：核心、平台 API、单元
node --check web/app.js
node --check web/platform.js
node --check web/i18n.js
```

CI 在 GitHub Actions 中执行以上检查，不调用真实模型。

## 发版规则

- 仓库只包含源码、前端、内嵌依赖、脚本、测试与文档。
- **禁止提交**：`data/`、`.env`、`_probe/`、日志、缓存、任何 `.exe` 或其他构建产物。
- 发布包由 `python scripts/build_release.py` 生成（`dist/knowlens-<version>.zip`），构建时会校验是否存在疑似密钥与 `.exe`。
- GitHub Release 由 `.github/workflows/release.yml` 在打 `v*` 标签时自动构建并上传 zip；可执行文件与部署包只放在 Release，不进入 git 历史。

## 路线图

- 大库检索的词法 / 向量混合召回
- 空间导出与导入（整库迁移）
- 技能目录的向量召回
- 图片理解结果的人工校正回写
- 更多类型的驾驶舱指标与告警
- 暂缓：SSO/JWT、PostgreSQL、Milvus、拖拽式工作流画布

发布说明：[`docs/release-notes-0.3.0.md`](docs/release-notes-0.3.0.md)。

使用指南：[`docs/user-guide.zh-CN.md`](docs/user-guide.zh-CN.md)；产品内右上角 `?` 也可打开。

运维手册：[`docs/platform-operations.md`](docs/platform-operations.md)，涵盖启停、模型通道、备份、权限、技能、MCP、调度与排障。

## 许可证与第三方

本项目使用 [MIT License](LICENSE)。

- PageIndex：MIT（内嵌于 `vendor/pageindex/`，附许可证）
- ECharts：Apache-2.0（`web/vendor/echarts.min.js`）
- marked：MIT（`web/vendor/marked.min.js`）
- pdfplumber：MIT；pypdfium2：Apache-2.0 / BSD-3-Clause；PDFium 第三方组件声明随依赖分发
- PyMuPDF：AGPL-3.0 或商业许可；**默认不安装**，如需使用请自行评估许可
- python-docx / python-pptx / openpyxl / FastAPI / LiteLLM 等遵循各自许可证