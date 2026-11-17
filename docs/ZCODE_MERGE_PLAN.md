# KnowLens × ZCode 融合实施计划 v3（纯净版）

> 决策：技术栈整体采用 ZCode（Electron + Node + React + TS）；我们的 Python 功能不再进入发布链路；视觉保留 KnowLens 羊皮纸风格；移除认证、套餐支付、手机远控；用户可见零 ZCode 字样。
> 目标：交付一个与 ZCode 3.18.2 功能一致、品牌与配色完全属于 KnowLens 的 Windows 成品。
> 日期：2026-11-17。本文只做计划，不含代码改动。

---

## 0. 相对 v2 的变更

| 项 | v2 | v3 |
|---|---|---|
| 技术栈 | Electron + Python 双栈 | **纯 Node/Electron 单栈** |
| Python 服务 | 随包、必须 | **移出发布链路**（保留代码，后续可选） |
| 我们的功能 | 三层接入 | **首版不保留**，按 ZCode 原生能力为准 |
| 包体 | 350–450 MB | **约 220–280 MB** |
| 工期 | 102 人日 | **约 68 人日** |
| 主要风险 | 双栈集成 | **去云、去品牌、换肤、上游维护** |

---

## 1. 最终形态

```
KnowLens.exe (Electron)
  ├─ Renderer: React 19 + ZCode UI 组件（换肤为羊皮纸）
  ├─ Local Host (Node)：窗口/终端/浏览器/Git/文件服务
  ├─ Agent: app-server --stdio（原样保留）
  └─ 数据：%LOCALAPPDATA%\KnowLens
       ├─ agent\db.sqlite
       ├─ agent\credentials.json
       ├─ settings / logs / cache
       └─ 不创建 ~/.zcode
```

- 单进程树、单技术栈、单构建链。
- 模型配置沿用 ZCode 的 Model Provider 设置（API Key 型），可用我们现有的 provider 清单做默认种子。
- 无登录、无账号、无云端依赖；断网可启动、可配置、可执行本地任务。

---

## 2. 我们的功能：保留/放弃

| 能力 | 首版 | 说明 |
|---|---|---|
| 知识库 / 文档解析 / 检索 | **放弃** | ZCode 有 PDF/DOCX/XLSX 预览与 Document Skills，但没有我们的知识库。若业务必须，作为 P2 选装 |
| Office 打开/编辑/版本 | **放弃** | 保留其预览与文档技能 |
| 任务中心 / 交付 DAG | **放弃** | 用 ZCode 的会话、自动化、工作流替代 |
| 多租户 / RBAC / SCIM | **放弃** | 桌面单用户产品，不需要 |
| DLP / 注入防护 | 部分保留 | ZCode 自带权限与审批；DLP 后续可做 |
| 本地文件授权沙箱 | **放弃** | 用 ZCode 的 workspace + 权限模式 |
| 模型网关 / 预算 | 部分 | 用其 Provider 设置 + 本地 usage |
| 监控 / 诊断包 | 部分 | 保留其日志导出与 Resource Manager |
| 现有 8 个 Web 页面 | **放弃** | 由 ZCode 界面替代 |

> 结论：v1 是"KnowLens 品牌的 ZCode"，不是"两个产品的并集"。这是达到"零差异"成本最低的路线。失去的能力在 P2 再决定是否以插件/自定义服务补回。

---

## 3. 羊皮纸设计系统

### 3.1 设计原则

- **纸感只在容器层**：侧栏、窗口背景、空状态、欢迎页使用暖纸色与极轻噪点；对话正文、代码块、表格保持干净底色，保证可读性。
- **结构不动**：布局、间距、圆角层级、字号层级完全沿用 ZCode，只替换颜色、材质、品牌资产。
- **克制**：不加大面积渐变、不做拟物纹理叠字、不用重阴影。
- **可访问性**：正文对比度 ≥ 4.5:1；纸纹透明度 ≤ 3%；暗色同样成立。

### 3.2 色板

| Token | 亮色 | 暗色 | 用途 |
|---|---|---|---|
| `--color-background` | `#f7f3eb` | `#171512` | 窗口/主背景（纸） |
| `--color-background-alt` | `#f1ece1` | `#1e1b17` | 侧栏/次级面板 |
| `--color-panel` | `#fffdf8` | `#211e19` | 卡片/浮层 |
| `--color-sidebar` | `#f3eee4` | `#1b1814` | 侧栏 |
| `--color-foreground` | `#211f1a` | `#f2ecdf` | 主文本（墨） |
| `--color-foreground-subtle` | `#575247` | `#c3b9a7` | 次文本 |
| `--color-foreground-subtlest` | `#8f8778` | `#8c8273` | 弱文本 |
| `--color-border` | `#e3dccd` | `#34302a` | 边框 |
| `--color-border-hover` | `#d3c9b6` | `#454039` | 悬停边框 |
| `--color-brand` | `#c0663f` | `#e08a63` | 主色（陶土） |
| `--color-brand-hover` | `#a9542f` | `#eba07c` | 主色悬停 |
| `--color-brand-soft` | `#f6e6dc` | `#33231b` | 选中底 |
| `--color-accent` | `#a9823c` | `#c9a45e` | 黄铜强调（少量） |
| `--color-success` | `#3f7a5e` | `#6ea88a` | 成功 |
| `--color-warning` | `#a97a2f` | `#d3a45c` | 警告 |
| `--color-destructive` | `#a33d26` | `#d97762` | 危险 |
| `--diff-added` | `#e9f1e9` | `#223026` | 新增 |
| `--diff-removed` | `#f9e8e3` | `#33211d` | 删除 |
| `--color-code-bg` | `#fbf8f1` | `#14120f` | 代码块 |

### 3.3 字体

- UI：`"Segoe UI", "PingFang SC", "Microsoft YaHei", system-ui, sans-serif`
- 品牌标题/欢迎页/空状态标题：`"Songti SC", "STSong", "SimSun", Georgia, serif`（仅标题，正文不用衬线）
- 代码/路径/ID：`"Cascadia Mono", "Consolas", monospace`
- 字号层级沿用 ZCode `text-ui-*`（默认 14px 基准），不整体放大。

### 3.4 材质与形状

- 纸纹：仅 `body` 与侧栏，SVG 噪点，透明度 2–3%，`background-blend-mode: multiply`；对话区不加。
- 圆角：沿用其层级 14/10/8/6/4 px；输入框与卡片不再额外加大。
- 阴影：`0 8px 30px rgba(33,31,26,.07)`；浮层 `0 18px 50px rgba(33,31,26,.14)`。
- 分割线：1px 暖灰，不用纯黑。
- 选中态：`--color-brand-soft` 底 + `--color-brand` 文字，不用整块高饱和。
- 焦点环：`0 0 0 2px rgba(192,102,63,.35)`。

### 3.5 品牌资产

- Logo：羊皮纸底 + 墨色字标；侧栏 20px、欢迎页 96px、安装器 256px。
- 应用图标：暖纸底 + 陶土色标记，提供 `.ico/.icns/.png` 16–1024。
- 托盘：单色墨线图标，适配深浅任务栏。
- 启动画面：纸底 + 品牌字标，不出现 ZCode。
- 空状态插画：低饱和线稿，不用第三方素材。

### 3.6 换肤落点

- 主文件：`packages/ui/src/styles.css` 的 `:root` 与 `.dark` 变量段。
- 新增：`packages/ui/src/theme-parchment.css`，只覆盖 token 与少量材质。
- 禁止改组件内部硬编码颜色；先扫描登记，再统一替换。
- 默认主题：跟随系统；暗色为"墨夜纸"。

### 3.7 视觉验收

- 20 张对照截图：主界面、对话、工具卡、审批、设置、终端、Git、浏览器、空状态、暗色各两张。
- 结构位移 ≤2px；颜色差异全部来自 token；正文对比度检查通过。

---

## 4. 去云清单

### 4.1 删除模块

- [ ] `packages/services/src/oauth/**`
- [ ] `packages/services/src/coding-plan-subscription/**`
- [ ] `packages/services/src/highspeed/**`、`marketing-touch/**`
- [ ] `packages/ui/src/components/coding-plan-quota-reset/**`、`packages/ui/src/rewards/**`
- [ ] 购买弹窗、嵌入式支付 webview、Team Plan 定价
- [ ] `packages/services/src/conversation-share/**`、`packages/web-share`、`packages/share-ui`
- [ ] `packages/ui/src/web-remote-control/**`、`packages/web/src/web-remote-control/**`
- [ ] 远控 relay、设备注册、配对、`/remote`
- [ ] `packages/services/src/feedback/**` 云端上传
- [ ] `packages/services/src/conversation-telemetry/**`、ARMS/RUM
- [ ] `packages/services/src/data-sync/**`
- [ ] `packages/services/src/off-peak/**`（依赖其服务端票据）
- [ ] `packages/android/**`
- [ ] 内置账号型 provider（`zhipu-account`、Start/Coding/Team Plan）
- [ ] 官方插件 CDN 与更新 feed

### 4.2 替换

| 原能力 | 替换 |
|---|---|
| 账号登录 | 首次启动 → 模型 Provider 配置向导（API Key） |
| Coding Plan 配额 | 删除；仅本地 token/费用 |
| 官方插件市场 | 内置清单 + 本地目录/zip/Git 安装 |
| 会话分享 | 删除（后续可接我们的只读分享） |
| 反馈上传 | 本地日志导出 + 诊断包 |
| 手机远控 | 删除 |
| 遥测 | 默认关闭，仅本地指标 |
| 自动更新 | 自有 Ed25519 清单 |

### 4.3 门禁

- [ ] 全局扫描 `z.ai`、`bigmodel`、`open.bigmodel.cn`、`relay`、`/api/v1/remote`、`coding-plan`、`subscription`、`stripe`、`arms`，逐项清零。
- [ ] 启动 5 分钟内网络白名单：只允许用户配置的模型端点。
- [ ] 未配置模型时进入配置向导，不崩溃、不死锁。

---

## 5. 去品牌清单

### 5.0 沿用的现有 KnowLens 身份（已定）

| 项 | 取值 | 来源 |
|---|---|---|
| 产品名 | `KnowLens` | 现有安装器/桌面标题 |
| 窗口标题 | `KnowLens 数字员工` | `run_desktop.py` `APP_TITLE` |
| 中文品牌 | `知鉴 KnowLens` | `web/index.html` |
| AppId | `com.knowlens.desktop` | 新增（沿用反向域名习惯） |
| 公司/作者 | `KnowLens Contributors` | `pyproject.toml` |
| 版权行 | `© 2026 KnowLens Contributors` | 新增 |
| 协议 scheme | `knowlens://` | 现有协议名 |
| 图标 | 黑底 + 陶土色「鉴」字 | `web/icons/icon-192.png`、`icon-512.png`、`apps/desktop/src-tauri/icons/icon.ico` |
| 品牌标记 | `✳`（界面内小标） | `web/login.html`、`web/share.html` |
| 主色 | `#d97757` 陶土 | `web/tasks.css` |
| 纸底色 | `#f5f2ec` / `#fbf9f5` | 同上 |
| 墨色 | `#1f1e1b` | 同上 |

> 首版直接复用以上资产，不做新 Logo。图标需要补 16/24/32/48/64/128/256 多尺寸 `.ico` 与 1024 PNG（由现有 512 放大/重排）。

### 5.1 应用身份

- [ ] `desktop-product-identity.mjs`：`appId` → `com.knowlens.desktop`；`productName` → `KnowLens`；Linux 名 → `knowlens`
- [ ] `packages/desktop/package.json` 的 `productName`
- [ ] `electron-builder.config.js` 产物名、NSIS 显示名、快捷方式
- [ ] Windows AUMID
- [ ] 安装目录、卸载注册表键、开始菜单组
- [ ] 可执行名、进程名、任务管理器描述
- [ ] `zcode://` → `knowlens://`（Windows 注册表、macOS plist、Linux desktop）
- [ ] 单实例 mutex / 管道名 / 窗口类名
- [ ] Logo、托盘、安装器、关于、启动画面
- [ ] 窗口标题、托盘 tooltip、通知标题、崩溃对话框

### 5.2 用户可见文案

总量：`ZCode` 7,667 处、`zcode` 6,752 处（renderer/shared/desktop）。

- [ ] 5 个语言包
- [ ] Welcome/引导/关于/帮助/更新
- [ ] 原生菜单与 caption 菜单
- [ ] 托盘菜单
- [ ] 设置页（数据目录、Provider、反馈、社区、文档链接）
- [ ] 命令面板与快捷键说明
- [ ] 分享/反馈/更新页面
- [ ] 错误信息与日志前缀
- [ ] 用户协议/隐私链接
- [ ] `zcode-source-headers.ts`：UA 与 `X-ZCode-*` → KnowLens；不冒充其客户端
- [ ] 官网/飞书/Discord/文档链接

### 5.3 内部标识（第二阶段机械替换）

- [ ] `@zcode/*` → `@knowlens/*`（包名、import、tsconfig、lockfile、patches）
- [ ] `ZCODE_*` → `KNOWLENS_*`（保留兼容读取）
- [ ] 数据目录 `~/.zcode` → `%LOCALAPPDATA%\KnowLens`
- [ ] 数据库/日志/缓存/锁文件
- [ ] 协议名 `"ZCode Protocol"` → `"KnowLens Protocol"`
- [ ] 插件清单兼容 `.zcode-plugin/` → `.knowlens-plugin/`（旧键只读兼容）
- [ ] 技能/命令/子代理目录 `.zcode/` → `.knowlens/`（`.zcode/`、`.claude/` 只读兼容）
- [ ] 对外文档零 ZCode

### 5.4 许可证保留（不可删）

- `LICENSE`、`NOTICE.md`、`THIRD-PARTY-NOTICES.md` 随包分发。
- 入口：关于 → 开源许可。
- 修改过的源文件保留版权头并标注 `Modified by KnowLens`。
- 产品名、Logo、营销物料不使用其商标。
- 若要彻底去掉版权声明，需版权方书面授权；口头同意不构成额外授权。

---

## 6. 功能 parity 清单

> 除第 4 节移除项外，全部保留。验收逐项填"通过/差异/不做"。

### 6.1 壳
- [ ] 侧栏：新建、自动化、插件商店、任务树（projects/grouped/timeline/unread）、footer
- [ ] 可拖拽分栏、布局持久化、键盘拖拽、ARIA
- [ ] 原生菜单 File/Edit/View/Window/Help
- [ ] Windows 无边框标题栏 + caption 菜单 + 窗口控制
- [ ] 命令面板（`>` `#` `@`）
- [ ] 快捷键全表 + 改绑 + 冲突检测
- [ ] 托盘、单实例、深链、通知、声音、任务栏 badge
- [ ] 多标签工作区、About/更新/资源管理器

### 6.2 Composer
- [ ] 文本/IME/自动高度/历史
- [ ] 附件 8 个、图片/视频/PDF/文本、拖拽/粘贴、分片上传、预览
- [ ] `@` 文件/会话/白板/插件，`#` 会话，`$` 技能，`/` 命令/技能/子代理
- [ ] 模型选择、思考档位、计划模式
- [ ] 发送/停止/排队/guide/队列编辑
- [ ] 草稿持久化、上下文占用环
- [ ] 语音输入（可选）

### 6.3 时间线
- [ ] 用户/助手/推理/工具/子代理/artifact 行
- [ ] Markdown/代码高亮/Mermaid/KaTeX/GFM/图片
- [ ] Diff、代码查看、代码评论
- [ ] 工具卡全家族
- [ ] 审批卡（once/always/project/session/deny/deny always + 反馈）
- [ ] AskUserQuestion / Elicitation
- [ ] fork / edit / rewind / retry / 查找
- [ ] Todo、上下文占用、错误横幅、Trace ID、流式 reveal、虚拟滚动

### 6.4 工作台
- [ ] 文件树（懒加载、Git 着色、搜索、虚拟列表）
- [ ] 预览：代码/图片/视频/PDF/DOCX/XLSX/PPTX/Markdown/Mermaid
- [ ] 代码查看器、图片注释
- [ ] 终端：多 tab、保活、ConPTY
- [ ] Git：变更、diff、提交、AI message、分支、提交图
- [ ] 内置浏览器：地址栏、前进后退、站点权限、多 tab、复用
- [ ] Node REPL、白板、工作流面板、模型轨迹、子代理面板

### 6.5 设置
- [ ] General / Appearance / Model Provider / Agent Behavior / Memory / Subagents / Hooks / MCP / Skills / Commands / Plugins / Shortcuts / Usage / Projects / Archives
- [ ] 设置搜索、面包屑、记忆

### 6.6 Agent 与扩展
- [ ] 全部内置工具
- [ ] 五档权限 + 危险命令 AST
- [ ] 压缩、记忆、AGENTS.md
- [ ] 子代理 profile、后台、steer、watchdog
- [ ] MCP（stdio/HTTP/SSE、OAuth、池、诊断）
- [ ] Skills、Hooks、Plugins
- [ ] 动态工作流、cron、后台 bash

### 6.7 稳定性
- [ ] 流式恢复（10 次锚点）
- [ ] 错误分类与重试
- [ ] 进程树清理（POSIX/Windows）
- [ ] resume/fork/rewind
- [ ] 断线重连、快照收敛
- [ ] 错误边界、启动门禁、崩溃捕获、日志导出

---

## 7. 阶段计划 W0–W6

### W0 基线（4 天）
- [ ] Node 24.14.0、pnpm 10.33.2
- [ ] fork 到 `apps/fused`，打 `upstream-3.18.2`
- [ ] `pnpm install` / `build:bootstrap` / `dev:desktop` / `bundle:desktop`
- [ ] 记录包体、启动时间、内存
- **验收**：原样可运行、可出包。

### W1 去云（8 天）
- [ ] 第 4 节模块与入口删除
- [ ] 登录改为模型配置向导
- [ ] 插件/更新改本地源
- [ ] 域名扫描清零
- [ ] 网络白名单验证
- **验收**：断网可启动；无外部请求；无登录拦截。

### W2 去品牌（7 天）
- [ ] 第 5.1/5.2 全部替换
- [ ] Logo/图标/托盘/安装器/关于
- [ ] 深链、数据目录、日志前缀
- **验收**：用户可见资源中 `zcode` 命中为 0（许可证目录除外）。

### W3 换肤（7 天）
- [ ] token 覆盖层 + 暗色
- [ ] 纸纹材质
- [ ] Logo/空状态/图标
- [ ] 20 张截图对照
- [ ] 硬编码颜色清理
- **验收**：视觉走查通过；对比度达标；结构位移 ≤2px。

### W4 parity 补齐（12 天）
- [ ] 第 6 节逐项打勾
- [ ] 差异修复
- **验收**：除"不做"外全部通过。

### W5 打包与更新（8 天）
- [ ] Electron 安装包、便携包、气隙包
- [ ] NSIS 品牌化、签名
- [ ] 自动更新（Ed25519、静默下载、重启、回滚）
- [ ] SBOM + 许可页
- [ ] 卸载清理
- **验收**：干净 Win11 安装→使用→升级→回滚→卸载无残留。

### W6 测试与发布（10 天）
- [ ] 12 个故障场景
- [ ] E2E：新建/附件/审批/队列/fork/rewind/终端/Git/浏览器/MCP/定时
- [ ] 性能：启动 <3s、1000 条消息滚动、内存 <800MB
- [ ] 安全：本地 token、路径穿越、CSP
- [ ] 发布说明、用户手册
- **验收**：无 P0/P1 缺陷。

**合计约 56 人日 + 20% 缓冲 = 68 人日**；单人约 3 个月；两人并行 6–7 周。

---

## 8. 构建与发布

```
pnpm install
pnpm build:bootstrap
pnpm build:zcode
pnpm bundle:desktop -- --os win --arch x64
scripts/brand_and_sign.py     # 可选：产物重命名/签名/SBOM
```

- 包体预估：安装包 220–280 MB，安装后 500–650 MB。
- 更新：自有清单 + Ed25519 签名，支持静默下载与回滚。
- 数据：全部在 `%LOCALAPPDATA%\KnowLens`。
- 卸载：清理应用目录、数据目录（可选保留）、协议注册。

---

## 9. 风险

| 风险 | 概率 | 影响 | 缓解 |
|---|---|---|---|
| 去云破坏启动链路 | 高 | 高 | W1 先做；feature flag；逐模块开关 |
| 去品牌遗漏 | 中 | 中 | 脚本扫描 + 人工走查 + 截图 |
| 换肤后可读性下降 | 中 | 中 | 纸纹仅容器层；对比度门禁 |
| 上游维护 | 高 | 高 | 固定 tag；季度 rebase；parity 回归 |
| 包体与签名 | 中 | 高 | EV 证书；便携包兜底 |
| 许可证 | 中 | 高 | 保留 NOTICE；关于页入口；SBOM |
| 失去我们的知识库/Office | 确定 | 业务 | 明确 v1 不含；P2 评估是否以插件补回 |

---

## 10. 开工清单（前 30 项）

- [ ] 1. 安装 Node 24.14.0 / pnpm 10.33.2
- [ ] 2. fork 到 `apps/fused`，打 tag
- [ ] 3–6. 跑通 install / build:bootstrap / dev:desktop / bundle:desktop
- [ ] 7. 记录基线指标
- [ ] 8. 删除 OAuth 入口
- [ ] 9. 删除 Coding Plan/支付/奖励
- [ ] 10. 删除手机远控
- [ ] 11. 删除云端分享
- [ ] 12. 删除反馈上传/遥测/数据同步
- [ ] 13. 插件市场与更新源本地化
- [ ] 14. 域名扫描清零
- [ ] 15. 网络白名单验证
- [ ] 16. AppId/productName/可执行名
- [ ] 17. 安装器/快捷方式/卸载键
- [ ] 18. URL scheme
- [ ] 19. 托盘/通知/窗口标题
- [ ] 20. 菜单/命令面板文案
- [ ] 21. 5 语言包
- [ ] 22. 关于页/链接
- [ ] 23. Logo/图标全套
- [ ] 24. 数据目录/日志前缀
- [ ] 25. UA 与来源头
- [ ] 26. 羊皮纸 token 覆盖
- [ ] 27. 暗色
- [ ] 28. 纸纹与空状态
- [ ] 29. 截图基线 20 张
- [ ] 30. 合并安装包 + 签名 + 更新清单

---

## 11. 后续可选（P2，不在 v1）

- 知识库：以 MCP server 形式接入，工具名 `knowledge_*`，界面用 webview 或原生页。
- Office 深度编辑：接 LibreOffice/OnlyOffice 服务。
- 多租户与审计：若转企业版再引入 Python 服务。
- 移动端：响应式 Web，不做远控。

---

*本计划以 ZCode 3.18.2 为基线。上游升级后需重新核对身份表、模块路径与设计 token。*