import { existsSync, realpathSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join, resolve } from "node:path";
import {
  materializeKnowLensBuiltinProviderConfig,
  NodeKnowLensBuiltinProviderConfigSource,
  PERSONAL_PROVIDER_CONFIG_FILE_NAME,
  resolveKnowLensBuiltinCachePaths,
  resolveKnowLensBuiltinClientPlatform,
  KNOWLENS_BUILTIN_PROVIDER_BUNDLED_CONFIG_FILE_ENV,
  KNOWLENS_BUILTIN_PROVIDER_CONFIG_FILE_ENV,
  KNOWLENS_PERSONAL_PROVIDER_CONFIG_FILE_ENV,
  type KnowLensBuiltinRefreshEvent,
} from "@knowlens/provider-node";
import { resolveRuntimeKnowLensEndpointOrigin, KNOWLENS_VERSION } from "@knowlens/shared";
import type { CliEnv } from "./env.js";

export const SEA_KNOWLENS_BUILTIN_PROVIDER_CONFIG_ASSET_KEY = "knowlens-provider/knowlens-builtin.json";

export function createCliProviderRefreshReporter(
  stderr: Pick<NodeJS.WriteStream, "write"> = process.stderr,
) {
  return {
    onBuiltinRefreshError(error: unknown) {
      stderr.write(
        `KnowLens Built-in 刷新失败: ${error instanceof Error ? error.message : "unknown error"}\n`,
      );
    },
    onBuiltinRefreshResult(event: KnowLensBuiltinRefreshEvent) {
      // TTL 检查不是生产事件；成功更新才默认留痕，不能输出 CDN URL 查询参数或内容。
      if (event.result === "updated" || process.env.NODE_ENV !== "production") {
        stderr.write(
          `KnowLens Built-in ${event.result}${event.reason ? ` (${event.reason})` : ""}${event.revision === undefined ? "" : ` revision=${event.revision} source=CDN`}\n`,
        );
      }
    },
  };
}

type SeaProviderConfigAssets = Pick<typeof import("node:sea"), "getAsset" | "isSea">;

interface PrepareCliProviderRuntimeEnvOptions {
  readonly argv: readonly string[];
  readonly env: CliEnv;
  readonly dataBaseDir?: string;
  readonly entrypoint?: string;
  readonly sea?: SeaProviderConfigAssets;
  readonly appVersion?: string;
  readonly platform?: string;
}

/** 为运行 Core 或写入模型选择的 CLI Entry 定位同一 Environment 的 Provider Config。 */
export async function prepareCliProviderRuntimeEnv(
  options: PrepareCliProviderRuntimeEnvOptions,
): Promise<Record<string, string>> {
  if (!requiresProviderRuntime(options.argv)) return {};

  const explicitKnowLensBuiltin = options.env[KNOWLENS_BUILTIN_PROVIDER_CONFIG_FILE_ENV]?.trim();
  const explicitPersonal = options.env[KNOWLENS_PERSONAL_PROVIDER_CONFIG_FILE_ENV]?.trim();
  const dataBaseDir = options.dataBaseDir ?? options.env.KNOWLENS_DATA_BASE_DIR?.trim() ?? homedir();
  if (explicitKnowLensBuiltin && explicitPersonal) {
    return {
      [KNOWLENS_BUILTIN_PROVIDER_CONFIG_FILE_ENV]: explicitKnowLensBuiltin,
      [KNOWLENS_PERSONAL_PROVIDER_CONFIG_FILE_ENV]: explicitPersonal,
    };
  }

  const knowlensBuiltinFilePath =
    explicitKnowLensBuiltin ??
    (await resolveBundledKnowLensBuiltinProviderConfig({
      dataBaseDir,
      entrypoint: options.entrypoint ?? process.argv[1],
      sea: options.sea ?? getSeaProviderConfigAssets(),
    }));
  const personalFilePath =
    explicitPersonal ?? join(dataBaseDir, ".knowlens", "v2", PERSONAL_PROVIDER_CONFIG_FILE_NAME);
  const appVersion = options.appVersion ?? KNOWLENS_VERSION;
  const platform = options.platform ?? resolveKnowLensBuiltinClientPlatform();
  const knowlensEndpointOrigin = resolveRuntimeKnowLensEndpointOrigin(options.env);
  const cachePaths = resolveKnowLensBuiltinCachePaths({
    environmentConfigRoot: join(dataBaseDir, ".knowlens", "v2"),
    platform,
    appVersion,
    knowlensEndpointOrigin,
  });
  const source = new NodeKnowLensBuiltinProviderConfigSource({
    bundledFilePath: knowlensBuiltinFilePath,
    activeFilePath: cachePaths.activeFilePath,
    watch: false,
  });
  // 入口只准备资源和路径；下载由 Prompt/TUI 长生命周期 Runtime 持有并取消。
  try {
    await source.read();
  } finally {
    source.dispose();
  }

  return {
    [KNOWLENS_BUILTIN_PROVIDER_CONFIG_FILE_ENV]: cachePaths.activeFilePath,
    [KNOWLENS_BUILTIN_PROVIDER_BUNDLED_CONFIG_FILE_ENV]: knowlensBuiltinFilePath,
    [KNOWLENS_PERSONAL_PROVIDER_CONFIG_FILE_ENV]: personalFilePath,
  };
}

function requiresProviderRuntime(argv: readonly string[]): boolean {
  if (argv.some((arg) => arg === "--help" || arg === "-h" || arg === "--version" || arg === "-v")) {
    return false;
  }
  if (
    argv.some(
      (arg) =>
        arg === "--prompt" ||
        arg.startsWith("--prompt=") ||
        arg === "--target" ||
        arg.startsWith("--target="),
    )
  ) {
    return true;
  }

  const command = argv[0];
  if (command === undefined || command.startsWith("-")) return true;
  return (
    command === "tui" ||
    command === "app-server" ||
    command === "agent-server" ||
    command === "login" ||
    command === "logout"
  );
}

async function resolveBundledKnowLensBuiltinProviderConfig(input: {
  readonly dataBaseDir: string;
  readonly entrypoint: string | undefined;
  readonly sea: SeaProviderConfigAssets | undefined;
}): Promise<string> {
  if (input.sea?.isSea()) {
    const content = input.sea.getAsset(SEA_KNOWLENS_BUILTIN_PROVIDER_CONFIG_ASSET_KEY, "utf8");
    return materializeKnowLensBuiltinProviderConfig({
      environmentConfigRoot: join(input.dataBaseDir, ".knowlens", "v2"),
      content,
    });
  }

  const entrypoint = input.entrypoint?.trim();
  if (!entrypoint) throw new Error("无法定位 CLI KnowLens Built-in Provider Config：缺少入口路径");
  // 全局 bin 可以是软链接，随包配置必须相对真实入口定位。
  const entryDirectory = dirname(realpathSync(resolve(entrypoint)));
  const candidates = [
    join(entryDirectory, "provider", "knowlens-builtin.json"),
    resolve(entryDirectory, "../../../../../config/provider/knowlens-builtin.json"),
  ];
  const candidate = candidates.find((filePath) => existsSync(filePath));
  if (candidate) return candidate;
  throw new Error(`无法定位 CLI KnowLens Built-in Provider Config：${candidates.join(", ")}`);
}

function getSeaProviderConfigAssets(): SeaProviderConfigAssets | undefined {
  const getBuiltinModule = process.getBuiltinModule as
    | ((id: "node:sea") => typeof import("node:sea"))
    | undefined;
  return getBuiltinModule?.("node:sea");
}
