import {
  ProviderConfigService,
  type ProviderConfigLayerSnapshot,
  type ProviderConfigLayerUpdate,
} from "@knowlens/provider";
import { NodeKnowLensBuiltinProviderConfigSource } from "./knowlens-builtin-provider-config-source.js";
import {
  EndpointScopedKnowLensBuiltinSource,
  type EndpointScopedKnowLensBuiltinSourceOptions,
} from "./endpoint-scoped-knowlens-builtin-source.js";
import {
  KnowLensBuiltinRemoteSynchronizer,
  type KnowLensBuiltinRemoteSynchronizerOptions,
  type KnowLensBuiltinRefreshResult,
} from "./knowlens-builtin-remote-synchronizer.js";
import {
  NodePersonalProviderConfigRepository,
  type PersonalProviderConfigRecoveryEvent,
} from "./personal-provider-config-repository.js";

export interface NodeProviderConfigRuntimeOptions {
  readonly knowlensBuiltinFilePath: string;
  readonly knowlensBuiltinActiveFilePath?: string;
  readonly knowlensBuiltinRemote?: Omit<KnowLensBuiltinRemoteSynchronizerOptions, "source">;
  readonly knowlensBuiltinEnvironment?: Omit<
    EndpointScopedKnowLensBuiltinSourceOptions,
    "bundledFilePath"
  >;
  readonly onKnowLensBuiltinRefreshError?: (error: unknown) => void;
  readonly onPersonalConfigRecovery?: (event: PersonalProviderConfigRecoveryEvent) => void;
  readonly onPersonalConfigPollingError?: (error: unknown) => void;
  readonly personalFilePath: string;
  readonly personalPollingIntervalMs?: number | false;
  readonly importLegacy?: (
    knowlensBuiltin: ProviderConfigLayerSnapshot,
  ) => Promise<ProviderConfigLayerUpdate | null>;
  readonly watch?: boolean;
}

/** 组装一个 Node.js 进程内共享的 KnowLens Built-in/Personal Config 运行边界。 */
export class NodeProviderConfigRuntime {
  readonly configService: ProviderConfigService;
  readonly #knowlensBuiltinSource:
    | NodeKnowLensBuiltinProviderConfigSource
    | EndpointScopedKnowLensBuiltinSource;
  readonly #personalRepository: NodePersonalProviderConfigRepository;
  readonly #remoteSynchronizer?: KnowLensBuiltinRemoteSynchronizer;
  readonly #onRemoteRefreshError?: (error: unknown) => void;
  #startPromise: Promise<void> | null = null;
  #disposed = false;
  readonly #checkListeners = new Set<() => Promise<void>>();
  #checkTimer: ReturnType<typeof setInterval> | null = null;
  #checkInFlight: Promise<void> | null = null;

  constructor(options: NodeProviderConfigRuntimeOptions) {
    this.#knowlensBuiltinSource = options.knowlensBuiltinEnvironment
      ? new EndpointScopedKnowLensBuiltinSource({
          bundledFilePath: options.knowlensBuiltinFilePath,
          ...options.knowlensBuiltinEnvironment,
        })
      : new NodeKnowLensBuiltinProviderConfigSource({
          bundledFilePath: options.knowlensBuiltinFilePath,
          activeFilePath: options.knowlensBuiltinActiveFilePath,
          watch: options.watch,
        });
    this.#remoteSynchronizer =
      options.knowlensBuiltinRemote &&
      this.#knowlensBuiltinSource instanceof NodeKnowLensBuiltinProviderConfigSource
        ? new KnowLensBuiltinRemoteSynchronizer({
            source: this.#knowlensBuiltinSource,
            ...options.knowlensBuiltinRemote,
          })
        : undefined;
    this.#onRemoteRefreshError = options.onKnowLensBuiltinRefreshError;
    this.#personalRepository = new NodePersonalProviderConfigRepository({
      filePath: options.personalFilePath,
      onRecovery: options.onPersonalConfigRecovery,
      onPollingError: options.onPersonalConfigPollingError,
      pollingIntervalMs: options.personalPollingIntervalMs,
      ...(options.importLegacy
        ? {
            importLegacy: async () => options.importLegacy!(await this.#knowlensBuiltinSource.read()),
          }
        : {}),
    });
    this.configService = new ProviderConfigService({
      knowlensBuiltinSource: this.#knowlensBuiltinSource,
      personalRepository: this.#personalRepository,
    });
  }

  resolveKnowLensBuiltinActiveFilePath(): Promise<string> {
    return this.#knowlensBuiltinSource instanceof NodeKnowLensBuiltinProviderConfigSource
      ? Promise.resolve(this.#knowlensBuiltinSource.activeFilePath)
      : this.#knowlensBuiltinSource.resolveActiveFilePath();
  }

  get personalRepository(): import("@knowlens/provider").PersonalProviderConfigRepository {
    return this.#personalRepository;
  }

  /** Environment 同一周期检查中恢复未对齐依赖，不被下载 TTL 或失败挡住。 */
  onDidCheckKnowLensBuiltin(listener: () => Promise<void>): () => void {
    this.#checkListeners.add(listener);
    return () => this.#checkListeners.delete(listener);
  }

  start(): Promise<void> {
    if (this.#disposed) throw new Error("NodeProviderConfigRuntime 已 dispose");
    if (this.#startPromise) return this.#startPromise;
    const startPromise = this.configService.read().then(() => {
      if (this.#disposed) return;
      void this.#checkBackground();
      // Managed Worker 无下载配置也无恢复 owner，不建立周期任务。
      if (
        this.#remoteSynchronizer ||
        this.#knowlensBuiltinSource instanceof EndpointScopedKnowLensBuiltinSource ||
        this.#checkListeners.size > 0
      ) {
        this.#checkTimer = setInterval(() => {
          void this.#checkBackground();
        }, 60_000);
        this.#checkTimer.unref?.();
      }
    });
    this.#startPromise = startPromise;
    void startPromise.catch(() => {
      if (this.#startPromise === startPromise) this.#startPromise = null;
    });
    return startPromise;
  }

  refreshKnowLensBuiltin(options?: { readonly force?: boolean }): Promise<KnowLensBuiltinRefreshResult> {
    if (this.#disposed) return Promise.resolve("disposed");
    if (this.#knowlensBuiltinSource instanceof EndpointScopedKnowLensBuiltinSource) {
      return this.#knowlensBuiltinSource.refresh(options);
    }
    return this.#remoteSynchronizer?.refresh(options) ?? Promise.resolve("skipped");
  }

  #checkBackground(): Promise<void> {
    if (this.#disposed) return Promise.resolve();
    if (this.#checkInFlight) return this.#checkInFlight;
    const check = Promise.allSettled([
      this.refreshKnowLensBuiltin(),
      ...[...this.#checkListeners].map((listener) => Promise.resolve().then(listener)),
    ])
      .then((results) => {
        if (this.#disposed) return;
        for (const result of results)
          if (result.status === "rejected") this.#onRemoteRefreshError?.(result.reason);
      })
      .finally(() => {
        if (this.#checkInFlight === check) this.#checkInFlight = null;
      });
    this.#checkInFlight = check;
    return check;
  }

  dispose(): void {
    if (this.#disposed) return;
    this.#disposed = true;
    if (this.#checkTimer) clearInterval(this.#checkTimer);
    this.#checkTimer = null;
    this.#checkListeners.clear();
    this.#remoteSynchronizer?.dispose();
    this.configService.dispose();
    this.#personalRepository.dispose();
    this.#knowlensBuiltinSource.dispose();
  }
}

export function createNodeProviderConfigRuntime(
  options: NodeProviderConfigRuntimeOptions,
): NodeProviderConfigRuntime {
  return new NodeProviderConfigRuntime(options);
}
