# KnowLens 仓库结构

> 2026-11-17 重整。根目录只保留 `apps/`、`services/`、`assets/`、`docs/`、`_archive/` 五块。

## 在用目录

| 路径 | 用途 |
|---|---|
| `apps/fused/` | **新产品**：ZCode 3.18.2 派生工作区（Electron + React + Agent），含品牌、主题、本地优先改造 |
| `services/knowledge/` | **Python 知识服务**：知识库、解析、分块、检索、经验中心参考实现；后续以本地服务/MCP 方式接入 |
| `services/knowledge/knowlens/` | 知识库核心包（kbstore、chunker、ingest、qa、evolution 等） |
| `services/knowledge/web/` | 0.3.0 的旧 Web 页面；知识服务联调期保留，新 UI 接入后归档 |
| `services/knowledge/catalog/` | 技能目录（后续打成技能包） |
| `services/knowledge/vendor/` | Python 依赖源码 |
| `services/knowledge/data/` | 本地数据（`kb.db` 等），不提交 |
| `services/knowledge/tests/` | Python 侧测试 |
| `services/knowledge/scripts/` | Python 侧维护脚本 |
| `assets/brand/` | 新品牌资产（图标各尺寸） |
| `docs/` | 当前计划文档（融合计划、功能融合计划） |
| `.tools/` | 本地 Node 24 / pnpm / bsdtar 工具链，不提交 |
| `.tmp/` | 本地临时产物，不提交 |

## 归档（不提交、不打包）

| 路径 | 内容 |
|---|---|
| `_archive/releases/0.3.0/` | 0.3.0 安装包、便携包、气隙包、SBOM |
| `_archive/legacy-0.3.0/desktop-shell/` | 旧 pywebview 启动器、桌面依赖、Docker 部署 |
| `_archive/legacy-0.3.0/desktop-tauri/` | 旧 Tauri 骨架 |
| `_archive/legacy-0.3.0/installer/` | 旧 NSIS 安装器 |
| `_archive/legacy-0.3.0/deploy/` | 旧 k8s 部署 |
| `_archive/legacy-0.3.0/design/`、`specs/` | 旧设计/规格文档 |
| `_archive/legacy-0.3.0/docs/` | 0.3.0 用户与运维文档 |
| `_archive/legacy-0.3.0/caches/` | 旧缓存目录 |
| `_archive/butler/`、`probe/`、`docs-audit/`、`legacy-docs/` | 更早的历史归档 |

## Git 规则

- `_archive/`、`services/knowledge/data/`、`.tools/`、`.tmp/`、`dist/`、`release/` 不进版本库。
- 新产品代码只进 `apps/fused/`。
- Python 知识服务只进 `services/knowledge/`。
- 一次性构建产物、旧版本、实验骨架一律进 `_archive/`。
- 构建产物统一输出到 `release/<version>/`：安装版 `.exe` + 绿色 `.zip` + `sha256.txt`。

## 发布物

| 形态 | 路径 | 说明 |
|---|---|---|
| 安装版 | `release/<version>/KnowLens-Setup-<version>-win-x64.exe` | NSIS，写入开始菜单/卸载项 |
| 绿色版 | `release/<version>/KnowLens-Portable-<version>-win-x64.zip` | 解压即用，不写注册表 |
| 校验 | `release/<version>/sha256.txt` | 两份产物 + SBOM |
| SBOM | `release/<version>/sbom.json` | 依赖与许可证清单 |