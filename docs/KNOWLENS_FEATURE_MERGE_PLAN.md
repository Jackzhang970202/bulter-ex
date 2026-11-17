# KnowLens 旧功能融合计划（经验中心优先）

> 前提：产品主体已切换到 ZCode 技术栈，品牌、登录、数据根已开始改造。
> 本文回答三件事：① 还有哪些 Z 视觉要清；② 经验中心怎么融；③ 我们旧功能哪些值得融、怎么融、先后顺序。
> 日期：2026-11-17。

---

## 0. 已确认的范围（2026-11-17）

- 只融合三项：**经验中心、知识库、技能包**。
- 经验中心：支持 **工作区 / 全局** 两种作用域；在设置中增加控制模块；自动抽取默认 **手动**。
- 知识库：**继续使用 Python 服务**（`knowlens/`），不迁 TS。
- 团队协作：**不做**。
- 其余旧功能按第 3 节“放弃/保留 ZCode”处理。

## 0.1 结论

1. **Z 视觉残留还剩 9 处**，全部是组件内 SVG/资源，不涉及架构，1 天内可清完。
2. **经验中心值得融，而且应该原生融**：它是我们和 ZCode 差异最大、最有产品价值的部分。ZCode 只有“记忆 + AGENTS.md”，没有候选审核、规则版本、发行版回滚。建议把 `evolution.py` 的数据模型和流程移植为 TS 包 + 原生页面 + Agent 注入。
3. **旧功能按“保留 / 映射 / 移植 / 放弃”四类处理**：
   - 移植：经验中心、知识库（第二阶段）、技能目录。
   - 映射：专家 → 子代理 profile；任务中心 → 会话/自动化。
   - 保留：模型配置、成本统计。
   - 放弃：多租户/SCIM、交付 DAG、本地沙箱、自研工作流。
4. 经验中心预计 **21 人日**；清视觉 **1 人日**；知识库第二阶段 **12–18 人日**。

---

## 1. Z 视觉清零清单

### 1.1 已完成

| 位置 | 处理 |
|---|---|
| 安装包/可执行文件/窗口标题/托盘/关于 | 已换 KnowLens |
| 应用图标（ico/png/安装器） | 已换「鉴」 |
| 登录/欢迎页 | 已换羊皮纸 + KnowLens 文案 |
| 侧栏左上角标志 | 已换「鉴」 |
| 对话空态大 Z 水印 | 已换「鉴」水印 |

### 1.2 待处理（9 处）

| # | 文件 | 内容 | 处理 |
|---|---|---|---|
| 1 | `packages/ui/src/root/RootStartupLoading.tsx` | 启动加载动画里的 Z 标志 | 换成「鉴」或纯文字 |
| 2 | `packages/ui/src/DesktopTopOverlay.tsx` | 顶部浮层品牌标志 | 换成「鉴」 |
| 3 | `packages/ui/src/onboarding/OccupationOnboardingVisual.tsx` | 引导页 Logo 扫光动画 | 换成「鉴」+ 暖色扫光 |
| 4 | `packages/ui/src/components/mobile-ui/ZCodeAppLogo.tsx` | 移动端 Logo 组件 | 换成「鉴」 |
| 5 | `packages/ui/src/assets/Z.svg` | 深色 Z 水印资源 | 替换为「鉴」SVG 或删除引用 |
| 6 | `packages/web/src/auth/WebLoginPage.tsx` | Web 登录页 Logo | 换「鉴」；登录页本身后续删除 |
| 7 | `packages/web/src/share/ConversationShareLandingPage.tsx` | 分享页 Logo | 换「鉴」；分享云服务后续删除 |
| 8 | `packages/desktop/src/main/aboutWindow.ts` | 关于窗口图形 | 换「鉴」 |
| 9 | `packages/desktop/build/icon.icns`、`icon_installer.icns` | macOS 图标仍是 Z | 生成 KnowLens icns（Windows 首版可不处理） |

### 1.3 同步清理的文案

- “连接使用” → “本地模式”（`app.login`、`sidebar.profile.notLoggedIn`）。
- “当前没有可用模型。请开通编程套餐或配置自定义模型。” → “当前没有可用模型。请在设置中配置自定义模型。”，删除“升级”按钮。
- 命令面板的“移动端远程控制”入口删除。
- 快捷建议里的“闲时任务”删除。
- 分享文案里的 `https://zcode.z.ai` 删除。
- 启动日志、崩溃标题里的 `ZCode` 前缀。

**验收**：`grep -rI "ZCode" packages/ui/src packages/web/src packages/desktop/src` 在用户可见字符串中为 0；截图走查无 Z 图形。

---

## 2. 经验中心融合方案

### 2.1 它到底是什么

我们原来的“经验中心”（`knowlens/evolution.py` + `web/app.js` 的 evolve 视图）是一条完整闭环：

```text
问答/文档/纠正
   ↓ 抽取
候选经验 candidate（待审核）
   ↓ 人工通过 / 编辑 / 拒绝
规则 rule（active）
   ↓ 渲染
发行版 digest（Markdown，版本号 + 体积红线）
   ↓ 注入
Agent system prompt（当前生效版本）
   ↓ 反馈
新的候选（闭环）
```

能力点：

- 候选：去重、证据、来源、出现次数。
- 审核：通过、编辑后通过（带正反例）、拒绝。
- 规则：人工审核后的稳定规则，可删除。
- 认知画像：术语表、系统能力、部门习惯（JSON）。
- 发行版：版本号、字节数、激活版本、回滚。
- 蒸馏：模型生成候选 + 认知画像，超体积红线不覆盖旧版。
- 反馈：答错/纠正 → 自动生成候选。

### 2.2 为什么不直接用 ZCode Memory

| 能力 | ZCode Memory | 我们的经验中心 |
|---|---|---|
| 自动抽取 | ✅ | ✅ |
| 人工审核 | 弱（无候选队列） | ✅ 候选队列 |
| 规则版本 | ❌ | ✅ 发行版 + 回滚 |
| 正反例 | ❌ | ✅ |
| 体积红线 | 部分（索引截断） | ✅ |
| 团队共享 | 按 workspace | 可按 workspace + 全局 |
| 注入方式 | 文件 + 索引 | 编译成 Markdown 注入 |

结论：**保留 ZCode 的自动记忆，额外增加“经验中心”作为审核与发行层**，两者不冲突。

### 2.3 目标架构

```text
ZCode Agent (app-server)
   ↑ 注入：UserPromptSubmit Hook → additionalContext
   ↓ 工具：experience_search / experience_record
Experience Service (TS, 主进程/服务层)
   ├─ SQLite: %LOCALAPPDATA%\KnowLens\experience.sqlite
   ├─ 候选 / 规则 / 画像 / 发行版 / 蒸馏任务
   ├─ 模型调用：走现有 Provider Service
   └─ 与 workspaceKey 绑定
Experience UI (React)
   ├─ 侧栏一级入口「经验中心」
   ├─ 候选队列 / 规则库 / 发行版 / 注入预览
   └─ 消息行「记录为经验」/ 审批拒绝时「记入经验」
```

### 2.4 数据模型（从旧表 1:1 移植）

```sql
-- 作用域：workspace_key（ZCode workspace identity）+ scope（workspace|global）
exp_candidates(
  id TEXT PRIMARY KEY, workspace_key TEXT NOT NULL, scope TEXT DEFAULT 'workspace',
  kind TEXT NOT NULL,            -- experience | failure | preference | fact | profile
  statement TEXT, ex_bad TEXT, ex_good TEXT,
  evidence TEXT,                 -- JSON: [{type, ref, quote}]
  source TEXT, status TEXT DEFAULT 'pending',
  dedup_key TEXT, times_seen INTEGER DEFAULT 1,
  created_at TEXT, updated_at TEXT
);

exp_rules(
  id INTEGER PRIMARY KEY AUTOINCREMENT, workspace_key TEXT NOT NULL, scope TEXT,
  statement TEXT NOT NULL, ex_bad TEXT, ex_good TEXT,
  status TEXT DEFAULT 'active', source TEXT, created_at TEXT
);

exp_profiles(
  id TEXT PRIMARY KEY, workspace_key TEXT NOT NULL, scope TEXT,
  name TEXT NOT NULL, content TEXT, ttl_days INTEGER DEFAULT 90, updated_at TEXT
);

exp_digests(
  id TEXT PRIMARY KEY, workspace_key TEXT NOT NULL, scope TEXT,
  ver INTEGER NOT NULL, bytes INTEGER, content TEXT,
  active INTEGER DEFAULT 1, created_at TEXT
);

exp_distill_runs(
  id TEXT PRIMARY KEY, workspace_key TEXT, status TEXT DEFAULT 'running',
  detail TEXT, candidates_added INTEGER DEFAULT 0,
  started_at TEXT, finished_at TEXT
);
```

保留旧逻辑：`dedup_key` 去重、`times_seen` 累加、体积红线（建议 32KB，超过则保留旧版并记录失败原因）。

### 2.5 Agent 注入

**方式：内置 `UserPromptSubmit` Hook**

- Hook 读取当前 workspace 的 active digest（没有则用 active rules 现场拼）。
- 输出 JSON：

```json
{
  "hookSpecificOutput": {
    "hookEventName": "UserPromptSubmit",
    "additionalContext": "## 经验规则（已审核）\n- ..."
  }
}
```

- 截断策略：规则最多 80 条；总字符 ≤ 24,000；超出按“最近使用 + 权重”截断。
- 只在有规则/发行版时注入，空库不产生额外 token。
- Hook 注册在工作区配置里，随应用内置，不需要用户手写。

**工具（MCP server，应用内置）**

| 工具 | 作用 | 权限 |
|---|---|---|
| `experience_search` | 按关键词查规则/候选 | 只读 |
| `experience_record` | 记录一条候选（带证据） | 需确认 |
| `experience_rules` | 列当前生效规则 | 只读 |

工具名不带品牌，参数用 Pydantic/Zod schema。

### 2.6 反馈闭环

- 助手消息行新增“纠正/记录为经验”操作 → 弹出输入框 → 生成候选。
- 审批拒绝时填写理由 → 自动生成 `failure` 候选。
- 问答（如果有知识库）负反馈 → 候选（第二阶段接入）。
- 候选去重：`sha256(statement + kind)`，重复只加 `times_seen`。

### 2.7 蒸馏

- 手动“生成候选”按钮 + 可选定时（每周）。
- 输入：当前规则、最近 N 条会话摘要、知识库摘要（第二阶段）。
- 输出：候选列表 + 认知画像（术语/能力/习惯）。
- 模型：使用当前 workspace 选中的 provider；失败不阻塞，记录 `exp_distill_runs`。
- 体积红线：新发行版 > 32KB 时拒绝激活，保留旧版并提示。

### 2.8 UI

侧栏一级入口「经验中心」，四个 Tab：

1. **候选**：待审核列表，支持编辑、通过、拒绝、查看证据。
2. **规则**：生效规则列表，支持删除、停用。
3. **发行版**：版本列表、字节数、激活状态、回滚、预览。
4. **设置**：自动抽取开关、蒸馏频率、注入上限、作用域（工作区/全局）。

空状态、加载、错误与现有设置页保持一致；使用羊皮纸 token。

### 2.9 迁移

一次性导入旧库 `data/kb.db`：

- `candidates` → `exp_candidates`
- `rules` → `exp_rules`
- `profiles` → `exp_profiles`
- `digests` → `exp_digests`
- workspace_key 统一映射为导入时的默认工作区。

提供 CLI：`knowlens-experience import --db <path> --workspace <key>`；失败逐表报告，不中断。

### 2.10 验收

- 新建候选 → 审核通过 → 发行版 v1 → 新会话能看到规则被注入（日志可查）。
- 编辑规则后生成 v2，回滚到 v1 生效。
- 超过 32KB 时拒绝激活并保留旧版。
- 拒绝工具审批并填写理由 → 候选出现。
- 旧库导入后候选/规则/发行版数量一致。

---

## 3. 旧功能逐项评估

图例：**移植**（写进新栈）、**映射**（用 ZCode 现有能力承载）、**保留**（已有且够用）、**放弃**。

| 旧功能 | ZCode 对应 | 结论 | 方式 | 优先级 |
|---|---|---|---|---|
| **经验中心** | Memory + AGENTS.md（无审核/版本） | **移植** | TS 服务 + 原生页 + Hook/工具 | **P0** |
| **知识库**（解析/分块/检索/引用） | 无（只有文件读取） | **移植** | 第二阶段：MCP 工具 + 原生页；解析可复用现有 Python 服务或迁 TS | P1 |
| 技能市场（1,137 条目录） | Skills / Plugins | **导入** | 把目录转成插件市场源/内置技能包 | P1 |
| 专家 | 子代理 profile | **映射** | 导入为 `.knowlens/agents/*.md` | P2 |
| 团队（roundtable/supervisor/handoff） | 子代理 + 动态工作流 | **映射/放弃** | 只保留常用编排为示例 profile | P2 |
| 工作流 DAG | 动态工作流（更强） | **放弃自研** | 用 ZCode 工作流 | — |
| 任务中心 / 历史 / 评论 / 分享 | 会话列表 / 自动化 | **映射** | 用 ZCode 任务列表；评论/分享云不做 | — |
| 交付 DAG / 人工决策 | 无 | **放弃**（可选 P3） | 如业务需要，做成插件 | P3 |
| 自动化 / 触发器 | Automations + cron | **保留 ZCode** | 删除我们的触发器实现 | — |
| 本地文件授权沙箱 | workspace + 权限模式 | **放弃自研** | 用 ZCode 权限/审批 | — |
| Office 打开/编辑/版本 | 预览 + 文档技能 | **放弃编辑** | 保留预览；编辑后续接 OnlyOffice | P3 |
| PDF 工具 | pdf 插件 | **保留 ZCode** | 删除我们的 PDF 服务 | — |
| Excel 问数 | spreadsheet 插件/脚本 | **评估** | 若插件不够，再把我们的问数做成工具 | P2 |
| 模型网关 / 预算 | Provider + usage | **部分保留** | 预算做成插件；模型配置用 ZCode | P2 |
| 监控 / 诊断包 | 日志 / Resource Manager | **保留 ZCode** | 删除我们的 Prometheus/OTLP（可选保留） | — |
| DLP / 提示注入防护 | 权限/审批 | **评估** | 企业版再做 | P3 |
| 多租户 / RBAC / SCIM / OIDC | 无（单用户桌面） | **放弃** | 如做企业版另起服务端 | — |
| IM 助理 / 连接器 | Bots（飞书/Telegram/微信/Webhook） | **保留 ZCode** | 删除我们的 connector/outbox | — |
| 知识空间 / 文档引用 | 无 | 随知识库 P1 | 同上 | P1 |
| 音频/视觉解析 | 部分多模态 | **按需** | 知识库阶段再定 | P2 |

### 3.1 建议的首批融合范围

1. **经验中心**（P0）——差异化最大，体量可控。
2. **技能目录导入**（P1）——把 1,137 条技能变成 ZCode 可安装的技能包，成本低、感知强。
3. **知识库**（P1）——业务价值最高，但工作量最大；建议在经验中心稳定后启动。
4. **专家 → 子代理**（P2）——纯数据迁移，1–2 天可出效果。

---

## 4. 阶段计划

### E0 视觉清零（1 人日）
- [ ] 1.2 表中 9 处 Z 图形替换
- [ ] 文案清理（连接使用/升级/闲时任务/移动端远控/分享链接）
- [ ] 截图走查 10 张
- **验收**：用户可见零 Z 图形、零 ZCode 字样。

### E1 经验数据层（4 人日）
- [ ] `packages/experience` 包：SQLite、迁移、仓储
- [ ] 候选/规则/画像/发行版/蒸馏任务 5 张表
- [ ] 去重、体积红线、版本激活/回滚
- **验收**：单测覆盖 CRUD、去重、回滚、红线。

### E2 Agent 注入与工具（4 人日）
- [ ] 内置 `UserPromptSubmit` Hook
- [ ] 注入截断与优先级
- [ ] MCP 工具 `experience_search/record/rules`
- **验收**：新会话日志可见注入；工具可读写。

### E3 经验中心 UI（5 人日）
- [ ] 侧栏入口 + 四 Tab
- [ ] 候选审核/编辑/拒绝
- [ ] 发行版列表/预览/回滚
- [ ] 设置页
- **验收**：全流程可操作，羊皮纸风格一致。

### E4 反馈与蒸馏（4 人日）
- [ ] 消息行“记录为经验”
- [ ] 审批拒绝理由 → 候选
- [ ] 模型蒸馏 + 认知画像
- **验收**：负反馈生成候选；蒸馏生成 v1。

### E5 迁移与测试（3 人日）
- [ ] 旧 `data/kb.db` 导入
- [ ] E2E：候选 → 规则 → 发行版 → 注入 → 回滚
- [ ] 性能：1,000 条规则注入 < 50ms
- **验收**：迁移数量一致；E2E 全绿。

**合计：21 人日**（1 人约 4 周；2 人并行约 2.5 周）。

### 后续阶段（不在本次）

| 阶段 | 内容 | 估算 |
|---|---|---|
| K1 | 知识库：文档解析、分块、检索、引用 | 12–18 人日 |
| K2 | 技能目录导入 | 4 人日 |
| K3 | 专家 → 子代理 profile | 2 人日 |
| K4 | Excel 问数 / Office 编辑 | 6–10 人日 |
| K5 | 交付 DAG / 企业多租户 | 另立项 |

---

## 5. 技术风险

| 风险 | 影响 | 缓解 |
|---|---|---|
| Hook 注入不稳定 | 经验不生效 | 双通道：Hook + 工具；日志可查 |
| 注入过长挤占上下文 | 模型变慢/贵 | 24k 字符上限 + 规则优先级 |
| 与 ZCode Memory 重复 | 两套记忆冲突 | 明确分工：Memory 自动、经验中心人工审核；注入去重 |
| SQLite 并发 | 候选写入失败 | WAL + busy_timeout + 单写者 |
| 旧库迁移字段漂移 | 数据丢失 | 逐表校验 + 失败报告 |
| 上游升级破坏 Hook 接口 | 注入失效 | 固定版本 + 回归用例 |

---

## 6. 需要你确认

1. **经验作用域**：默认按工作区隔离，还是全应用共享一份？（建议：默认工作区，可在设置切全局）
2. **自动抽取**：是否默认开启？开启会产生额外模型调用（建议默认关闭，手动/每周）
3. **知识库**：是否确定要做？如果做，是继续用 Python 服务（快）还是迁 TS（干净）？
4. **专家/团队**：是否保留“团队协作”这种多角色编排，还是用 ZCode 子代理就够？

---

*本计划与 `ZCODE_MERGE_PLAN.md` 配套。视觉清零先做，经验中心随后。*