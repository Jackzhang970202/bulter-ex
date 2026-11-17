// Bootstrap public API surface.

export * from "./app/create-app.js";
export type {
  ListKnowLensSessionsOptions,
  PromptInput,
  ResolveLatestSessionOptions,
  ResumeOptions,
  RunKnowLensProtocolAgentOptions,
  SendInputOptions,
  SendInputResult,
  SetLocaleResult,
  SteerTurnOptions,
  SubmitPromptOptions,
  UserPromptInput,
  KnowLensApp,
  KnowLensAppOptions,
  KnowLensModelOption,
} from "./app/types.js";
export * from "./auth-login.js";
export {
  inspectKnowLensCustomCommand,
  listKnowLensCustomCommands,
  loadKnowLensCustomCommand,
} from "./custom-commands.js";
export type {
  InspectKnowLensCustomCommandOptions,
  ListKnowLensCustomCommandsOptions,
  KnowLensCustomCommandInspection,
} from "./custom-commands.js";
export { createModelAdapter } from "./model-factory.js";
export type { CreateModelAdapterOptions } from "./model-factory.js";
export {
  createDefaultProviderEndpointRoutingPort,
  resolveProcessProviderEndpointRoutingPort,
} from "./provider-endpoint-routing.js";
export type {
  CreateDefaultProviderEndpointRoutingPortOptions,
  ResolveProcessProviderEndpointRoutingPortOptions,
} from "./provider-endpoint-routing.js";
export { startProcessProviderRegistryRuntime } from "./app/process-provider-registry-runtime.js";
export type { ProcessProviderRegistryRuntimeOptions } from "./app/process-provider-registry-runtime.js";
export {
  addKnowLensPluginMarketplace,
  getKnowLensPluginsOverview,
  installKnowLensMarketplacePlugin,
  listKnowLensPlugins,
  removeKnowLensPluginMarketplace,
  resolveKnowLensPlugins,
  setKnowLensPluginEnabled,
  uninstallKnowLensMarketplacePlugin,
  updateKnowLensMarketplacePlugin,
  updateKnowLensPluginMarketplace,
  validateKnowLensPluginPath,
} from "./plugins.js";
export type {
  AddKnowLensMarketplaceOptions,
  InstallKnowLensMarketplacePluginOptions,
  ListKnowLensPluginsOptions,
  RemoveKnowLensMarketplaceOptions,
  ResolveKnowLensPluginsOptions,
  SetKnowLensPluginEnabledOptions,
  SetKnowLensPluginEnabledResult,
  UninstallKnowLensMarketplacePluginOptions,
  UpdateKnowLensMarketplaceOptions,
  UpdateKnowLensMarketplacePluginOptions,
  ValidateKnowLensPluginPathOptions,
  KnowLensAvailablePluginData,
  KnowLensInstalledPluginData,
  KnowLensMarketplaceSummaryData,
  KnowLensMarketplaceUpdateData,
  KnowLensPluginInstallData,
  KnowLensPluginUpdateData,
  KnowLensPluginsOverviewData,
} from "./plugins.js";
export { runKnowLensProtocolAgent } from "./knowlens-protocol-entrypoint.js";
// Exposed for the CLI's --output-format stream-json: it needs the same event
// shape the protocol server emits, rather than inventing a second one.
export { mapSessionEvent } from "./knowlens-protocol/session-mapper.js";
export { prepareKnowLensTelemetryEnv, shutdownKnowLensTelemetry } from "./telemetry-bootstrap.js";
export type { SessionTranscriptMessage, SessionTranscriptPart } from "./session-transcript.js";
export { listKnowLensSessions, resolveLatestSession } from "./sessions.js";
export { inspectKnowLensSkill, listKnowLensSkills } from "./skills.js";
export type {
  InspectKnowLensSkillOptions,
  ListKnowLensSkillsOptions,
  KnowLensSkillInspection,
} from "./skills.js";
// Exposed for the CLI's headless slash routing: it must decide "is this a real
// custom command?" with the *same* reserved-name gate the app facade's
// customCommandPromptResolver applies, or the two disagree and a reserved name
// reaches the model as literal prompt text. See prompt-command.ts.
export { isReservedKnowLensSlashCommandName } from "./slash-command-surface.js";
export {
  grantWorkspaceHookTrust,
  inspectWorkspaceHookTrust,
  revokeWorkspaceHookTrustCli,
} from "./workspace-hook-trust-cli.js";
export type {
  WorkspaceHookTrustCliItem,
  WorkspaceHookTrustCliStatus,
  WorkspaceHookTrustCliTarget,
} from "./workspace-hook-trust-cli.js";

export {
  createOfficialPluginPreparation,
  type OfficialPluginPreparation,
} from "./app/bundled-plugins.js";
// 嵌入式调用复用产品请求装配，避免来源头与网络配置漂移。
export { createRuntimeAiSdkModelExecutionConfig } from "./model-config.js";
