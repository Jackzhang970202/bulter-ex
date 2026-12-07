# KnowLens 0.4.0 安全审计记录

审计日期：2026-12-03
审计对象：`apps/fused`（Electron 桌面端）、`services/knowledge`（Python 本地服务）、打包产物 `app.asar`、运行日志与本机网络连接。

## 结论摘要

- 未发现恶意后门、混淆载荷、隐藏下载命令或把文档/对话上传到固定第三方服务器的代码路径。
- 打包产物中事件上报端点为空，ARMS RUM 关闭，自动更新关闭，崩溃上报只落本地。
- 但继承了上游 ZCode 的多条“可选云端能力”调用；它们在默认配置下会主动访问 `knowlens.local`（占位域名），并携带设备标识、版本、语言等元数据。运行日志中记录到 50 次 `ENOTFOUND knowlens.local`，其中营销投放 13 次、套餐/账单 7 次、客户端配置 4 次等。它们没有成功发出数据，但属于不必要的出网面。
- 已将这些默认出网路径关闭，并在请求出口增加本地版硬边界。
- 除模型接口外，产品仍保留若干“用户主动使用才会出网”的能力（WebSearch/WebFetch、Bash、浏览器、机器人、插件/技能下载、URL 导入、反馈提交）。这些不是后门，但也不应被视为“绝对不出网”。

## 主要发现

| 级别 | 位置 | 行为 | 默认状态 | 处置 |
| --- | --- | --- | --- | --- |
| 高 | `marketing-touch` | 启动后轮询 `/api/v1/marketing/touch`，请求头含 `device_mid`、语言、版本、可选 Bearer token | 启用，目标 `knowlens.local`，DNS 失败 | 已固定关闭 |
| 高 | `off-peak` | 启动即同步 `/api/v1/off-peak/*`，携带票据、设备/来源头 | 启用，DNS 失败 | 已改为显式 `KNOWLENS_OFF_PEAK_SYNC=1` 才启动 |
| 中 | 套餐/账单 | `/api/v1/knowlens-plan/*` 查询权益、折扣、商品 | 启动时由侧栏触发，DNS 失败 | 请求出口统一拦截 |
| 中 | 客户端灰度/强制更新 | 启动请求 `/api/v1/client/configs`，携带 `device_mid`、版本、平台、语言 | 启用，DNS 失败 | 占位端点直接跳过 |
| 中 | 帮助配置 | 打开帮助菜单时请求 `/api/v1/client/configs` | 启用，DNS 失败 | 占位端点返回本地空配置 |
| 低 | OAuth 账号可用性 | 启动/设置页查询账号状态 | 目标 `knowlens.local`，DNS 失败 | 请求出口统一拦截；登录入口仍存在但非自动 |
| 低 | 远程资源 CDN | 远程工作区运行时从 CDN 下载运行时资产 | 默认本地工作区不触发 | 已把 `cdn.codegeex.cn` 改为占位域名 |
| 信息 | 事件埋点 | `/api/v1/event/report` | 构建期端点为空，代码提前返回 | 保持关闭 |
| 信息 | ARMS RUM | 浏览器/主进程性能与错误采集 | 构建期端点为空，SDK `enable=false` | 保持关闭 |
| 信息 | 自动更新 | electron-updater 检查/下载 | 构建期关闭 | 保持关闭 |
| 信息 | 崩溃上报 | Electron crashReporter | `uploadToServer:false` | 保持本地 |
| 信息 | 反馈/诊断上传 | 用户提交反馈、管理员上传诊断包 | 用户主动触发；反馈目标默认占位域名 | 保留，需用户明确操作 |

## 数据落盘位置（Windows）

- `%LOCALAPPDATA%\KnowLens`：知识服务数据、SQLite、索引、日志、备份、遥测状态。
- `%APPDATA%\KnowLens`：Electron userData、会话存储。
- `%USERPROFILE%\.knowlens`：CLI/MCP 配置、已安装技能。
- Python 服务只监听 `127.0.0.1`，默认端口 8633。
- 免安装 ZIP 不把数据写在 `KnowLens.exe` 同目录，仍然写入当前 Windows 用户配置目录；换电脑运行是全新本地数据，不会自动携带旧电脑数据。

## 已实施的加固

1. `isOfflineKnowLensEndpoint()`：默认占位域名/保留域名统一判定。
2. `NodeApiClient` 请求出口拦截 `knowlens.local`、`cdn-knowlens.local`、`*.invalid`。
3. 启动期客户端灰度、强制更新、帮助配置在占位端点直接跳过，不发送 `device_mid`。
4. 营销投放组件固定关闭，不再轮询或渲染活动横幅。
5. 闲时任务服务端轮询改为显式开启；off-peak 直连 `fetch` 也在占位端点前失败。
6. 远程资源 CDN 去掉 `cdn.codegeex.cn` 真实域名。
7. 更新 `SECURITY.md`，明确桌面/免安装版本的数据边界。

## 仍需注意的边界

- 模型端点：提示词、文档片段、图片等会发送到你配置的模型服务；这是产品功能，不是后门。
- `WebSearch`/`WebFetch`：模型或用户触发时会把查询/URL 发到模型厂商或目标站点。
- `Bash`/终端/浏览器自动化：代理拥有本机执行能力，任何“绝对不出网”的承诺都不适用于这些工具。
- 第三方技能/插件：安装后其脚本可能自行联网；只安装可信来源。
- Telegram/飞书/微信机器人：仅在用户配置后启用，会把消息发往对应平台。
- 通用 `OTEL_EXPORTER_OTLP_*` 环境变量：若运行环境预设了这些变量，桌面观测/Agent 追踪可能导出到该 OTLP 收集器；不需要时请清除这些环境变量。
- 若用户显式把 `knowlensEndpointOrigin` 配成真实后端，产品会按其配置访问该后端；本次加固只拦截默认占位域名。

## 复核方法

- 运行后查看 `%LOCALAPPDATA%\KnowLens\v2\logs\*.log`，不应再出现 `marketing-touch.query`、`off-peak-task.list`、`client/configs` 导致的 `ENOTFOUND knowlens.local`。
- 用 `netstat -ano | findstr <KnowLens PID>` 观察进程连接，除模型端点与本机回环外不应有稳定外联。
- 解包 `app.asar` 搜索 `api/v1/event/report`，应为 0 次；搜索 `cdn.codegeex.cn`，应为 0 次。