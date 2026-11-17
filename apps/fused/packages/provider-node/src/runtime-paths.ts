export const KNOWLENS_BUILTIN_PROVIDER_CONFIG_FILE_ENV = "KNOWLENS_BUILTIN_PROVIDER_CONFIG_FILE";
export const KNOWLENS_BUILTIN_PROVIDER_BUNDLED_CONFIG_FILE_ENV =
  "KNOWLENS_BUILTIN_PROVIDER_BUNDLED_CONFIG_FILE";
export const KNOWLENS_PERSONAL_PROVIDER_CONFIG_FILE_ENV = "KNOWLENS_PERSONAL_PROVIDER_CONFIG_FILE";
export const PERSONAL_PROVIDER_CONFIG_FILE_NAME = "provider_config.json";

export interface NodeProviderRuntimePaths {
  readonly knowlensBuiltinFilePath: string;
  readonly personalFilePath: string;
}

export function createNodeProviderRuntimePathEnv(
  paths: NodeProviderRuntimePaths,
): Record<string, string> {
  return {
    [KNOWLENS_BUILTIN_PROVIDER_CONFIG_FILE_ENV]: paths.knowlensBuiltinFilePath,
    [KNOWLENS_PERSONAL_PROVIDER_CONFIG_FILE_ENV]: paths.personalFilePath,
  };
}

export function resolveNodeProviderRuntimePaths(
  env: Readonly<Record<string, string | undefined>>,
): NodeProviderRuntimePaths | null {
  const knowlensBuiltinFilePath = env[KNOWLENS_BUILTIN_PROVIDER_CONFIG_FILE_ENV]?.trim();
  const personalFilePath = env[KNOWLENS_PERSONAL_PROVIDER_CONFIG_FILE_ENV]?.trim();
  if (!knowlensBuiltinFilePath && !personalFilePath) return null;
  if (!knowlensBuiltinFilePath || !personalFilePath) {
    throw new Error("KnowLens Built-in 与 Personal Provider Config 路径必须同时提供");
  }
  return Object.freeze({ knowlensBuiltinFilePath, personalFilePath });
}
