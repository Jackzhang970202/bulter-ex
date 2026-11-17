import { materializeKnowLensBuiltinProviderConfig } from "@knowlens/services/node";

declare const __KNOWLENS_BUILTIN_PROVIDER_CONFIG_JSON__: string | undefined;

export interface MaterializeBundledKnowLensBuiltinProviderConfigOptions {
  readonly environmentConfigRoot: string;
  readonly content: string;
}

/** 返回构建时嵌入远端 Server 的 KnowLens Built-in Provider Config。 */
export function readBundledKnowLensBuiltinProviderConfig(): string {
  if (typeof __KNOWLENS_BUILTIN_PROVIDER_CONFIG_JSON__ !== "string") {
    throw new Error("当前构建未嵌入 KnowLens Built-in Provider Config");
  }
  return __KNOWLENS_BUILTIN_PROVIDER_CONFIG_JSON__;
}

/**
 * 将 KnowLens Built-in Config 原子物化到所属环境的固定资源副本。
 * 升级前退出旧进程；不保留按内容 hash 增长的历史文件。
 */
export async function materializeBundledKnowLensBuiltinProviderConfig(
  options: MaterializeBundledKnowLensBuiltinProviderConfigOptions,
): Promise<string> {
  return materializeKnowLensBuiltinProviderConfig(options);
}
