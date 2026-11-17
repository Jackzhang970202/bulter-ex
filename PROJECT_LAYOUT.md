# KnowLens 仓库结构

> 2026-11-17 重整。根目录只保留“在用的东西”，历史版本与一次性产物统一进 `_archive/`。

## 在用目录

| 路径 | 用途 |
|---|---|
| `apps/fused/` | **新产品**：ZCode 3.18.2 派生工作区（Electron + React + Agent） |
| `knowlens/` | **Python 知识服务**：知识库、解析、分块、检索、经验中心后端参考实现 |
| `web/` | 0.3.0 的旧 Web 页面；知识服务联调期保留，接入新 UI 后归档 |
| `catalog/` | 技能目录（后续打成技能包） |
| `vendor/` | Python 依赖源码 |
| `data/` | 本地数据（`kb.db` 等），不提交 |
| `scripts/` | Python 侧构建/维护脚本 |
| `tests/` | Python 侧测试 |
| `assets/brand/` | 新品牌资产（图标各尺寸） |
| `docs/` | 仅保留当前计划文档 |
| `.tools/` | 本地 Node 24 / pnpm / bsdtar，工具链，不提交 |
| `.tmp/` | 本地临时产物，不提交 |

## 归档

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

## 规则

1. 新产品代码只进 `apps/fused/`，不再往根目录堆脚本。
2. Python 知识服务只保留 `knowlens/`、`web/`、`vendor/`、`catalog/`、`data/`、`tests/`。
3. 一次性构建产物、旧版本、实验骨架一律进 `_archive/`。
4. 本地工具链只放 `.tools/`，不写系统目录。
5. 品牌资产只放 `assets/brand/`。