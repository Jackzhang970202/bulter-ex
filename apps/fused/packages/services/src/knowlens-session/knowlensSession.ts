import { ServiceChannels } from "@knowlens/shared";
import type {
  TraceId,
  KnowLensAgentMcpServer,
  KnowLensDeliveryKind,
  KnowLensMessageWithParts,
  ModelSelection,
  KnowLensPermissionRequestParams,
  KnowLensProviderRuntimeHeadersRequestParams,
  KnowLensUserInputRequestParams,
  KnowLensUserInputResponse,
  KnowLensSessionInfo,
  KnowLensSessionImportHistory,
  KnowLensSessionEvent,
  KnowLensSessionMode,
  KnowLensSessionPersistence,
  KnowLensSessionStateSnapshot,
  KnowLensStateUpdatedNotification,
  KnowLensWorkspacePresentation,
} from "@knowlens/shared";
import { createServiceDescriptor } from "#src/descriptors.js";
import type { ProviderRuntimeHeadersUiResponse } from "#src/knowlens-agent/knowlensAgent.js";

export interface KnowLensSessionWorkspaceTarget {
  workspacePath: string;
  workspaceIdentity?: string;
  remoteSessionId?: string;
}

export type KnowLensSessionReadWorkspacePresentationParams = KnowLensSessionWorkspaceTarget;

export interface KnowLensTaskTarget extends KnowLensSessionWorkspaceTarget {
  sessionId: string;
}

export interface KnowLensSessionCreateParams extends KnowLensSessionWorkspaceTarget {
  /** 仅导入事务使用的预分配 ID；普通新会话继续由 Agent 分配。 */
  sessionId?: string;
  sessionTraceId?: TraceId;
  parentSessionId?: string;
  mode?: KnowLensSessionMode;
  model?: ModelSelection;
  persistence?: KnowLensSessionPersistence;
  thoughtLevel?: string;
  mcpServers?: KnowLensAgentMcpServer[];
  importedHistory?: KnowLensSessionImportHistory;
}

export interface KnowLensSessionResumeParams extends KnowLensTaskTarget {
  model?: ModelSelection;
  thoughtLevel?: string;
  mcpServers?: KnowLensAgentMcpServer[];
  /**
   * 默认广播 resume 得到的历史快照，并让 shadow 订阅请求初始 snapshot。
   * 续聊发送前的 runtime 预恢复会关闭它，避免旧终态快照覆盖本地已开始的新输入运行态。
   */
  broadcastSnapshot?: boolean;
}

export interface KnowLensSessionListParams extends KnowLensSessionWorkspaceTarget {
  limit?: number;
}

export interface KnowLensSessionReadParams extends KnowLensTaskTarget {
  deliveryKind?: KnowLensDeliveryKind;
  messageLimit?: number;
  afterSeq?: number;
}

export interface KnowLensSessionMessagesParams extends KnowLensTaskTarget {
  afterMessageId?: string;
  limit?: number;
}

export interface KnowLensSessionEventsParams extends KnowLensTaskTarget {
  afterSeq?: number;
  limit?: number;
}

export interface KnowLensSessionSetModelParams extends KnowLensTaskTarget {
  model: ModelSelection;
  expectedRevision?: number;
  persistAsWorkspaceLastUsed?: boolean;
}

export interface KnowLensSessionSetThoughtLevelParams extends KnowLensTaskTarget {
  thoughtLevel?: string;
  expectedRevision?: number;
  persistAsWorkspaceLastUsed?: boolean;
}

export interface KnowLensSessionSetModeParams extends KnowLensTaskTarget {
  mode: KnowLensSessionMode;
  expectedRevision?: number;
}

export interface KnowLensSessionRespondProviderRuntimeHeadersParams extends KnowLensTaskTarget {
  requestId: string;
  response: ProviderRuntimeHeadersUiResponse;
}

export interface KnowLensSessionSubscribeParams extends KnowLensTaskTarget {
  deliveryKind: KnowLensDeliveryKind;
  afterSeq?: number;
  includeSnapshot?: boolean;
  eventCoalescing?: {
    mode: "background-summary";
    intervalMs?: number;
  };
}

export type KnowLensSessionServiceEvent =
  | { type: "session.event"; event: KnowLensSessionEvent }
  | { type: "state.updated"; notification: KnowLensStateUpdatedNotification }
  | { type: "permission.request"; request: KnowLensPermissionRequestParams }
  | { type: "userInput.request"; request: KnowLensUserInputRequestParams }
  | {
      type: "userInput.response";
      requestId: string;
      response: KnowLensUserInputResponse;
    }
  | { type: "providerRuntimeHeaders.request"; request: KnowLensProviderRuntimeHeadersRequestParams }
  | { type: "snapshot"; snapshot: KnowLensSessionStateSnapshot };

export interface KnowLensSessionInitializeResult {
  available: boolean;
  workspaceKey: string;
  protocolName?: string;
  protocolVersion?: number;
  transportKind?: "stdio" | "websocket";
  reason?: string;
  reasonCode?: "provider_not_ready";
}

export interface KnowLensSessionWorkspaceRuntimeIdentity {
  generation: number;
  identity: string;
  processId?: number;
  workspaceKey: string;
}

export interface IKnowLensSessionService {
  initializeWorkspace(params: KnowLensSessionWorkspaceTarget): Promise<KnowLensSessionInitializeResult>;
  getWorkspaceRuntimeIdentity(
    params: KnowLensSessionWorkspaceTarget,
  ): Promise<KnowLensSessionWorkspaceRuntimeIdentity>;
  readWorkspacePresentation(
    params: KnowLensSessionReadWorkspacePresentationParams,
  ): Promise<KnowLensWorkspacePresentation>;
  createSession(params: KnowLensSessionCreateParams): Promise<KnowLensSessionStateSnapshot>;
  resumeSession(params: KnowLensSessionResumeParams): Promise<KnowLensSessionStateSnapshot>;
  listSessions(params: KnowLensSessionListParams): Promise<KnowLensSessionInfo[]>;
  readSession(params: KnowLensSessionReadParams): Promise<KnowLensSessionStateSnapshot>;
  readSessionMessages(params: KnowLensSessionMessagesParams): Promise<KnowLensMessageWithParts[]>;
  readSessionEvents(params: KnowLensSessionEventsParams): Promise<KnowLensSessionEvent[]>;
  promoteDeferredDraftSession(params: KnowLensTaskTarget): Promise<void>;
  closeSession(params: KnowLensTaskTarget): Promise<void>;
  closeDeferredDraftSession(params: KnowLensTaskTarget): Promise<boolean>;
  setModel(params: KnowLensSessionSetModelParams): Promise<KnowLensSessionStateSnapshot>;
  setThoughtLevel(params: KnowLensSessionSetThoughtLevelParams): Promise<KnowLensSessionStateSnapshot>;
  setMode(params: KnowLensSessionSetModeParams): Promise<KnowLensSessionStateSnapshot>;
  respondProviderRuntimeHeaders(
    params: KnowLensSessionRespondProviderRuntimeHeadersParams,
  ): Promise<void>;
  // M5 删波次 2：onDynamicSessionEvent（旧 session/subscribe 词表的 renderer 订阅面）
  // 已删除——v4 UI 走 agentService 的 conversation/sessions-index 帧通道，
  // 该方法在 renderer 侧已无任何调用者（grep packages/ui packages/desktop 为零）。
}

export const IKnowLensSessionService = createServiceDescriptor<IKnowLensSessionService>(
  ServiceChannels.KnowLensSession,
);
