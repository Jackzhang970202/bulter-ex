// 平台能力面收敛：设置页「插件管理」的薄服务接口。
//
// 背景：pluginManagementStore / usePluginUninstall 过去直接注入 IKnowLensAgentService，
// UI 层因此散布 13 个 plugins/* 旧协议词的消费点。收敛为独立薄 service 后，UI 只依赖
// 本接口；plugins/* 词表的 host 侧消费点收拢到 pluginManagementService 一处（插件的
// 事实源在 knowlens-cli 进程，服务实现仍经 agent 协议往返——plugins 词表的收口归属
// 插件能力面自身的协议演进，不在会话 v4 词表范围内）。
// 注意与既有 IPluginsService（已 retired 的 marketplace pluginStore 通道）区分：
// 那套接口按 pluginName+marketplace 寻址且方法语义过时，不复用避免签名冲突。
import type { Event } from "@knowlens/rpc";
import type {
  KnowLensPluginOperationProgressNotification,
  KnowLensPluginsConfigureResult,
  KnowLensPluginsCancelOperationResult,
  KnowLensPluginsDescribeResult,
  KnowLensPluginsInstallResult,
  KnowLensPluginsListResult,
  KnowLensPluginsMarketplaceMutationResult,
  KnowLensPluginsOverviewResult,
  KnowLensPluginsReferenceCatalogResult,
  KnowLensPluginsRestoreBuiltinResult,
  KnowLensPluginsSetEnabledResult,
  KnowLensPluginsUninstallResult,
  KnowLensPluginsValidateResult,
} from "@knowlens/shared";
import { ServiceChannels } from "@knowlens/shared";
import { createServiceDescriptor } from "../descriptors.js";
import type {
  KnowLensAgentAddPluginMarketplaceParams,
  KnowLensAgentConfigurePluginParams,
  KnowLensAgentCancelPluginOperationParams,
  KnowLensAgentDescribePluginParams,
  KnowLensAgentInstallPluginParams,
  KnowLensAgentPluginReferenceCatalogParams,
  KnowLensAgentResolveSuggestedPluginReferenceParams,
  KnowLensAgentResetPluginConfigParams,
  KnowLensAgentPluginViewParams,
  KnowLensAgentRemovePluginMarketplaceParams,
  KnowLensAgentRestoreBuiltinPluginParams,
  KnowLensAgentSetPluginEnabledParams,
  KnowLensAgentUninstallPluginParams,
  KnowLensAgentUpdatePluginMarketplaceParams,
  KnowLensAgentUpdatePluginParams,
  KnowLensAgentValidatePluginParams,
} from "../knowlens-agent/knowlensAgentPluginParams.js";

export interface IPluginManagementService {
  listPlugins(params: KnowLensAgentPluginViewParams): Promise<KnowLensPluginsListResult>;
  /**
   * Plugin 对话引用 catalog：
   * 带 sessionId → session-owned 冻结 catalog；不带 → workspace 当前 catalog。
   * 实现路由到 workspace 级 agent client，不走插件管理独立进程。
   */
  getPluginReferenceCatalog(
    params: KnowLensAgentPluginReferenceCatalogParams,
  ): Promise<KnowLensPluginsReferenceCatalogResult>;
  resolveSuggestedPluginReference(
    params: KnowLensAgentResolveSuggestedPluginReferenceParams,
  ): Promise<import("@knowlens/shared").KnowLensPluginsResolveSuggestedReferenceResult>;
  onDynamicPluginOperationProgress(
    operationId: string,
  ): Event<KnowLensPluginOperationProgressNotification>;
  getPluginsOverview(params: KnowLensAgentPluginViewParams): Promise<KnowLensPluginsOverviewResult>;
  addPluginMarketplace(
    params: KnowLensAgentAddPluginMarketplaceParams,
  ): Promise<KnowLensPluginsMarketplaceMutationResult>;
  removePluginMarketplace(
    params: KnowLensAgentRemovePluginMarketplaceParams,
  ): Promise<KnowLensPluginsMarketplaceMutationResult>;
  updatePluginMarketplace(
    params: KnowLensAgentUpdatePluginMarketplaceParams,
  ): Promise<KnowLensPluginsMarketplaceMutationResult>;
  installPlugin(params: KnowLensAgentInstallPluginParams): Promise<KnowLensPluginsInstallResult>;
  cancelPluginOperation(
    params: KnowLensAgentCancelPluginOperationParams,
  ): Promise<KnowLensPluginsCancelOperationResult>;
  uninstallPlugin(params: KnowLensAgentUninstallPluginParams): Promise<KnowLensPluginsUninstallResult>;
  updatePlugin(params: KnowLensAgentUpdatePluginParams): Promise<KnowLensPluginsInstallResult>;
  restoreBuiltinPlugin(
    params: KnowLensAgentRestoreBuiltinPluginParams,
  ): Promise<KnowLensPluginsRestoreBuiltinResult>;
  configurePlugin(params: KnowLensAgentConfigurePluginParams): Promise<KnowLensPluginsConfigureResult>;
  resetPluginConfig(
    params: KnowLensAgentResetPluginConfigParams,
  ): Promise<KnowLensPluginsConfigureResult>;
  validatePlugin(params: KnowLensAgentValidatePluginParams): Promise<KnowLensPluginsValidateResult>;
  describePlugin(params: KnowLensAgentDescribePluginParams): Promise<KnowLensPluginsDescribeResult>;
  setPluginEnabled(params: KnowLensAgentSetPluginEnabledParams): Promise<KnowLensPluginsSetEnabledResult>;
}

export const IPluginManagementService = createServiceDescriptor<IPluginManagementService>(
  ServiceChannels.PluginManagement,
);

/** 入口只附加观测上下文；RPC 方法由 Proxy 动态提供，不能通过对象展开复制。 */
export function withPluginTelemetry(
  service: IPluginManagementService,
  telemetry: NonNullable<KnowLensAgentInstallPluginParams["telemetry"]>,
): IPluginManagementService {
  const mutations = new Set<PropertyKey>([
    "addPluginMarketplace",
    "removePluginMarketplace",
    "updatePluginMarketplace",
    "installPlugin",
    "uninstallPlugin",
    "updatePlugin",
    "restoreBuiltinPlugin",
    "configurePlugin",
    "resetPluginConfig",
    "setPluginEnabled",
  ]);
  return new Proxy(service, {
    get(target, property) {
      const method = Reflect.get(target, property, target);
      if (typeof method !== "function") return method;
      if (!mutations.has(property)) return method.bind(target);
      return (params: KnowLensAgentInstallPluginParams) =>
        method.call(target, { ...params, telemetry });
    },
  });
}
