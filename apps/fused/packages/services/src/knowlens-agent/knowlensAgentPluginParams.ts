import type {
  ModelSelection,
  KnowLensAgentMcpServer,
  KnowLensAutomationScheduleRule,
  KnowLensMcpListMode,
} from "@knowlens/shared";
import type { McpAppsAppToolCallResult, McpAppsAppToolDescriptor } from "@knowlens/shared/mcp-apps";

export interface KnowLensAgentWorkspaceTarget {
  workspacePath: string;
  workspaceIdentity?: string;
  /** 远程 workspace 的运行时会话身份；只用于隔离/路由，不能替代 workspacePath。 */
  remoteSessionId?: string;
}

export interface KnowLensAgentPluginMutationTarget extends KnowLensAgentWorkspaceTarget {
  /** 仅 Host 观测使用；不会传给 CLI。 */
  telemetry?: {
    entry?:
      | "store_list"
      | "store_detail"
      | "side_pane_market"
      | "recommended_prompt"
      | "recommended_ui"
      | "component_settings";
    client_kind?: "desktop" | "mobile";
    trigger?: "user" | "automatic" | "dependency" | "restore" | "sync";
  };
}

export interface KnowLensAgentPluginViewParams extends KnowLensAgentWorkspaceTarget {
  configScope?: "user" | "workspace";
}

export interface KnowLensAgentListMcpServerStatusesParams extends KnowLensAgentWorkspaceTarget {
  mcpServers?: KnowLensAgentMcpServer[];
  mode?: KnowLensMcpListMode;
}

export interface KnowLensAgentAddPluginMarketplaceParams extends KnowLensAgentPluginMutationTarget {
  dryRun?: boolean;
  operationId?: string;
  source: string;
}

export interface KnowLensAgentRemovePluginMarketplaceParams extends KnowLensAgentPluginMutationTarget {
  marketplace: string;
}

export interface KnowLensAgentUpdatePluginMarketplaceParams extends KnowLensAgentPluginMutationTarget {
  marketplace?: string;
  operationId?: string;
}

export interface KnowLensAgentInstallPluginParams extends KnowLensAgentPluginMutationTarget {
  dryRun?: boolean;
  marketplace: string;
  operationId?: string;
  pluginName: string;
  scope?: "user" | "workspace";
}

export interface KnowLensAgentCancelPluginOperationParams {
  operationId: string;
}

export interface KnowLensAgentUninstallPluginParams extends KnowLensAgentPluginMutationTarget {
  marketplace?: string;
  pluginId?: string;
  pluginName?: string;
  removeCache?: boolean;
}

export interface KnowLensAgentUpdatePluginParams extends KnowLensAgentPluginMutationTarget {
  pluginId?: string;
  marketplace?: string;
}

export interface KnowLensAgentRestoreBuiltinPluginParams extends KnowLensAgentPluginMutationTarget {
  pluginId: string;
}

export interface KnowLensAgentConfigurePluginParams extends KnowLensAgentPluginMutationTarget {
  clearOptionKeys?: string[];
  dryRun?: boolean;
  options: Record<string, unknown>;
  pluginId: string;
  scope?: "user" | "workspace";
}

export interface KnowLensAgentResetPluginConfigParams extends KnowLensAgentPluginMutationTarget {
  pluginId: string;
  scope?: "user" | "workspace";
}

export interface KnowLensAgentValidatePluginParams extends KnowLensAgentWorkspaceTarget {
  marketplace?: string;
  pluginName?: string;
  source?: string;
}

export interface KnowLensAgentDescribePluginParams extends KnowLensAgentWorkspaceTarget {
  marketplace: string;
  pluginName: string;
}

export interface KnowLensAgentSetPluginEnabledParams extends KnowLensAgentPluginMutationTarget {
  enabled: boolean;
  operationId?: string;
  pluginId: string;
  scope?: "user" | "workspace";
}

// Plugin 对话引用 catalog：
// 带 sessionId → session-owned 冻结 catalog（必须路由到持有该 session 的 workspace client）；
// 不带 → workspace 当前 catalog（新建草稿 Picker）。
export interface KnowLensAgentPluginReferenceCatalogParams extends KnowLensAgentWorkspaceTarget {
  sessionId?: string;
}

// Composer Skill catalog：与 Plugin 引用相同，以 sessionId 区分 workspace 当前目录和
// resident Session runtime 快照；不参与 Settings 管理目录。
export interface KnowLensAgentSkillReferenceCatalogParams extends KnowLensAgentWorkspaceTarget {
  sessionId?: string;
}

/** 插件 UI：UI 发起的 `ui://` 资源读取。 */
export interface KnowLensAgentReadMcpResourceParams extends KnowLensAgentWorkspaceTarget {
  instance: import("@knowlens/shared/mcp-apps").McpAppInstance;
  sessionId: string;
  pluginId: string;
  serverName: string;
  uri: string;
}

/** 插件 UI 页面发起的 `resources/read`；参数与 readMcpResource 同形，结果受 8 MiB 与 mimeType 白名单约束。 */
export type KnowLensAgentReadMcpResourceForUiParams = KnowLensAgentReadMcpResourceParams;

/** 插件 UI：UI 回调本插件工具；不进审批流，归属由 agent 侧 catalog fail closed。 */
export interface KnowLensAgentCallMcpToolForUiParams extends KnowLensAgentWorkspaceTarget {
  instance: import("@knowlens/shared/mcp-apps").McpAppInstance;
  sessionId: string;
  pluginId: string;
  serverName: string;
  toolName: string;
  arguments?: Record<string, unknown>;
  /** 宿主生成的调用 id，配合 cancelMcpToolCallForUi。 */
  callId: string;
}
/** 插件 UI 页面发起的 resources/list、resources/templates/list、subscribe、unsubscribe。 */
export interface KnowLensAgentListMcpResourcesForUiParams extends KnowLensAgentWorkspaceTarget {
  instance: import("@knowlens/shared/mcp-apps").McpAppInstance;
  sessionId: string;
  pluginId: string;
  serverName: string;
  cursor?: string;
}
/** App-Provided Tools：实例身份 = 会话 + 沙箱作用域 + 代际。 */
export interface KnowLensAgentAppToolInstanceForUiParams extends KnowLensAgentWorkspaceTarget {
  instance: import("@knowlens/shared/mcp-apps").McpAppInstance;
  sessionId: string;
  pluginId: string;
  serverName: string;
  scopeId: string;
  generation: number;
}
export interface KnowLensAgentRegisterAppToolsForUiParams extends KnowLensAgentAppToolInstanceForUiParams {
  tools: McpAppsAppToolDescriptor[];
}
export interface KnowLensAgentAppToolCallForUiParams extends KnowLensAgentAppToolInstanceForUiParams {
  callId: string;
}
export interface KnowLensAgentResolveAppToolCallForUiParams extends KnowLensAgentAppToolCallForUiParams {
  result?: McpAppsAppToolCallResult;
  error?: { message: string };
}
export interface KnowLensAgentMcpResourceSubscriptionForUiParams extends KnowLensAgentWorkspaceTarget {
  instance: import("@knowlens/shared/mcp-apps").McpAppInstance;
  sessionId: string;
  pluginId: string;
  serverName: string;
  scopeId: string;
  generation: number;
  uri: string;
}
export interface KnowLensAgentCancelMcpToolCallForUiParams extends KnowLensAgentWorkspaceTarget {
  instance: import("@knowlens/shared/mcp-apps").McpAppInstance;
  sessionId: string;
  pluginId: string;
  serverName: string;
  callId: string;
}
export interface KnowLensAgentResolveSuggestedPluginReferenceParams extends KnowLensAgentWorkspaceTarget {
  stableId: string;
  operationId: string;
  clientMode: "desktop-continuous" | "web-remote-replayable";
  deliveryKind: "desktop-continuous" | "web-remote-replayable";
}

// ---- 定时任务(automation)管理参数 ----

export interface KnowLensAgentCreateAutomationParams extends KnowLensAgentWorkspaceTarget {
  projectId?: string | null;
  title: string;
  cronExpr: string;
  relativeDelayMinutes?: number;
  prompt: string;
  modelSelection?: ModelSelection;
  mode?: string;
  recurring?: boolean;
  maxRuns?: number;
  endAt?: number;
  scheduleRule?: KnowLensAutomationScheduleRule;
}

export interface KnowLensAgentUpdateAutomationParams extends KnowLensAgentWorkspaceTarget {
  automationId: string;
  title?: string;
  cronExpr?: string;
  prompt?: string;
  modelSelection?: ModelSelection | null;
  mode?: string | null;
  recurring?: boolean;
  maxRuns?: number | null;
  endAt?: number | null;
  scheduleRule?: KnowLensAutomationScheduleRule | null;
  scheduleEditedByUser?: boolean;
}

export interface KnowLensAgentAutomationIdParams extends KnowLensAgentWorkspaceTarget {
  automationId: string;
}

export interface KnowLensAgentSetAutomationEnabledParams extends KnowLensAgentWorkspaceTarget {
  automationId: string;
  enabled: boolean;
}

export interface KnowLensAgentDeleteAutomationRunParams extends KnowLensAgentWorkspaceTarget {
  runId: string;
}
