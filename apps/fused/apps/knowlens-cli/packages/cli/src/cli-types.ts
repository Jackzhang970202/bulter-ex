import type { TuiReadClipboardImage, TuiWriteClipboardText } from "@knowlens/tui";
import type { UiLocale } from "@knowlens/i18n";
import type { Logger } from "@knowlens/contracts";
import type {
  createManagedCdpBrowserRuntime,
  ManagedCdpBrowserRuntimeOptions,
} from "@knowlens/adapters/browser";
import type {
  createDefaultProviderEndpointRoutingPort,
  createModelAdapter,
  createKnowLensApp,
  CreateDefaultProviderEndpointRoutingPortOptions,
  CreateModelAdapterOptions,
  configureCodingPlanApiKey,
  ConfigureCodingPlanApiKeyOptions,
  inspectKnowLensSkill,
  inspectWorkspaceHookTrust,
  grantWorkspaceHookTrust,
  revokeWorkspaceHookTrustCli,
  inspectKnowLensCustomCommand,
  InspectKnowLensCustomCommandOptions,
  InspectKnowLensSkillOptions,
  loginKnowLensCli,
  loginBigmodelCodingPlan,
  LoginBigmodelCodingPlanOptions,
  LoginKnowLensCliOptions,
  listKnowLensCustomCommands,
  ListKnowLensCustomCommandsOptions,
  loadKnowLensCustomCommand,
  listKnowLensSessions,
  listKnowLensSkills,
  ListKnowLensSessionsOptions,
  ListKnowLensSkillsOptions,
  logoutKnowLensCli,
  LogoutKnowLensCliOptions,
  resolveLatestSession,
  ResolveLatestSessionOptions,
  RunKnowLensProtocolAgentOptions,
  prepareKnowLensTelemetryEnv,
  startProcessProviderRegistryRuntime,
  shutdownKnowLensTelemetry,
  KnowLensAppOptions,
} from "@knowlens/bootstrap";
import type { CliEnv, DotenvLoadResult, LoadCliDotenvOptions } from "./env.js";
import type { PluginsCommandOverrides } from "./plugins-command.js";
import type { CliShutdownProcess } from "./shutdown.js";
import type { resolveWorkspaceGitBranch } from "./tui-workspace-git.js";

export type BootstrapModule = typeof import("@knowlens/bootstrap");

export interface RunDependencies extends PluginsCommandOverrides {
  migrateStorage?: () => Promise<import("@knowlens/shared/sqlite-migrations").MigrationResult>;
  protocolLifecycle?: RunKnowLensProtocolAgentOptions["lifecycle"];
  protocolInput?: NodeJS.ReadableStream;
  createManagedCdpBrowserRuntime?: (
    options?: ManagedCdpBrowserRuntimeOptions,
  ) => ReturnType<typeof createManagedCdpBrowserRuntime>;
  createModelAdapter?: (
    options?: CreateModelAdapterOptions,
  ) => ReturnType<typeof createModelAdapter>;
  createProviderEndpointRoutingPort?: (
    options: CreateDefaultProviderEndpointRoutingPortOptions,
  ) => ReturnType<typeof createDefaultProviderEndpointRoutingPort>;
  createKnowLensApp?: (
    options?: KnowLensAppOptions,
  ) => Awaited<ReturnType<typeof createKnowLensApp>> | ReturnType<typeof createKnowLensApp>;
  /**
   * Session-event shaper for --output-format stream-json. Defaults to the
   * bootstrap module's, which is also what the protocol server uses; injectable
   * so a caller that supplies its own `createKnowLensApp` (tests, embedders) can
   * still stream, since the bootstrap module is not loaded on that path.
   */
  mapSessionEvent?: BootstrapModule["mapSessionEvent"];
  cwd?: () => string;
  env?: CliEnv;
  inspectSkill?: (options: InspectKnowLensSkillOptions) => ReturnType<typeof inspectKnowLensSkill>;
  inspectWorkspaceHookTrust?: typeof inspectWorkspaceHookTrust;
  grantWorkspaceHookTrust?: typeof grantWorkspaceHookTrust;
  revokeWorkspaceHookTrustCli?: typeof revokeWorkspaceHookTrustCli;
  inspectCustomCommand?: (
    options: InspectKnowLensCustomCommandOptions,
  ) => ReturnType<typeof inspectKnowLensCustomCommand>;
  loginKnowLensCli?: (options?: LoginKnowLensCliOptions) => ReturnType<typeof loginKnowLensCli>;
  loginBigmodelCodingPlan?: (
    options?: LoginBigmodelCodingPlanOptions,
  ) => ReturnType<typeof loginBigmodelCodingPlan>;
  configureCodingPlanApiKey?: (
    options: ConfigureCodingPlanApiKeyOptions,
  ) => ReturnType<typeof configureCodingPlanApiKey>;
  loadDotenv?: (options?: LoadCliDotenvOptions) => DotenvLoadResult;
  prepareKnowLensTelemetryEnv?: typeof prepareKnowLensTelemetryEnv;
  projectConfigPath?: string;
  listSessions?: (options: ListKnowLensSessionsOptions) => ReturnType<typeof listKnowLensSessions>;
  listCustomCommands?: (
    options: ListKnowLensCustomCommandsOptions,
  ) => ReturnType<typeof listKnowLensCustomCommands>;
  loadCustomCommand?: (
    options: InspectKnowLensCustomCommandOptions,
  ) => ReturnType<typeof loadKnowLensCustomCommand>;
  // headless slash 路由要和 app facade 的保留名 gate 用同一个判据；默认取 bootstrap 的，
  // 注入点只为让单测不必拉起整个 bootstrap 模块。见 prompt-command.ts。
  isReservedSlashCommandName?: BootstrapModule["isReservedKnowLensSlashCommandName"];
  listSkills?: (options: ListKnowLensSkillsOptions) => ReturnType<typeof listKnowLensSkills>;
  logger?: Logger;
  readClipboardImage?: TuiReadClipboardImage;
  writeClipboardText?: TuiWriteClipboardText;
  resolveLatestSession?: (
    options: ResolveLatestSessionOptions,
  ) => ReturnType<typeof resolveLatestSession>;
  resolveWorkspaceGitBranch?: typeof resolveWorkspaceGitBranch;
  logoutKnowLensCli?: (options?: LogoutKnowLensCliOptions) => ReturnType<typeof logoutKnowLensCli>;
  runKnowLensProtocolAgent?: (options?: RunKnowLensProtocolAgentOptions) => Promise<void>;
  runTui?: typeof import("@knowlens/tui").runTui;
  skipUserConfig?: boolean;
  userConfigPath?: string;
  exitProcess?: (code: number) => void;
  shutdownCleanupTimeoutMs?: number;
  shutdownProcess?: CliShutdownProcess;
  startProcessProviderRegistryRuntime?: typeof startProcessProviderRegistryRuntime;
  shutdownKnowLensTelemetry?: typeof shutdownKnowLensTelemetry;
}

export type CliPermissionMode = "build" | "plan" | "edit" | "yolo" | "guarded";
export type CliRuntimeMode = CliPermissionMode | "auto";

export interface CliModeState {
  current?: CliRuntimeMode;
  override?: CliPermissionMode;
}

export interface CliTargetRequest {
  objective: string;
  replaceExisting: boolean;
}

export type ModeCapableApp = Awaited<ReturnType<typeof createKnowLensApp>> & {
  getMode?: () => CliRuntimeMode;
  setLocale?: (locale: UiLocale) => Promise<{ locale: "en-US" | "zh-CN" }>;
  setMode?: (mode: CliRuntimeMode) => Promise<{ mode: CliRuntimeMode }>;
};

export interface CliResumeRequest {
  continueSession: boolean;
  resumeSessionId?: string;
}
