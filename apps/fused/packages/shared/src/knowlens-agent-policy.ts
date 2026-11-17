import { z } from "zod";
import type { CommandAgentSource } from "./command-types.js";
import type { KnowLensProvider } from "./knowlens-task-types-core.js";

export const KNOWLENS_AGENT_PROVIDER = "glm" satisfies KnowLensProvider;
export const KNOWLENS_AGENT_PROVIDER_LABEL = "KnowLens Agent";
export const KNOWLENS_COMMAND_AGENT_SOURCE = "knowlensAgent" satisfies CommandAgentSource;

/**
 * 解析持久化/relay 数据时的 provider 归一 schema：
 * 已移除的第三方 provider 历史值仅作为归一化输入保留，统一收敛为 glm；
 * 其它非法值保持拒绝，与收窄前的校验边界一致。
 */
export const legacyKnowLensProviderSchema = z
  .enum(["claude", "opencode", "gemini", "codex", "glm"])
  .transform((): typeof KNOWLENS_AGENT_PROVIDER => KNOWLENS_AGENT_PROVIDER);

export const KNOWLENS_ENABLED_AGENT_PROVIDERS = [
  KNOWLENS_AGENT_PROVIDER,
] as const satisfies readonly KnowLensProvider[];

export const KNOWLENS_COMMAND_AGENT_SOURCES = [
  KNOWLENS_COMMAND_AGENT_SOURCE,
] as const satisfies readonly CommandAgentSource[];

export function normalizeAgentProviderToKnowLensAgent(
  _provider?: KnowLensProvider | null,
): KnowLensProvider {
  return KNOWLENS_AGENT_PROVIDER;
}

export function normalizeAgentProvidersToKnowLensAgent(
  _providers?: ReadonlyArray<KnowLensProvider> | null,
): KnowLensProvider[] {
  return [...KNOWLENS_ENABLED_AGENT_PROVIDERS];
}

export function normalizeCommandAgentSourceToKnowLensAgent(
  _agentSource?: CommandAgentSource | null,
): CommandAgentSource {
  return KNOWLENS_COMMAND_AGENT_SOURCE;
}

export function isKnowLensAgentProvider(
  provider: KnowLensProvider | null | undefined,
): provider is typeof KNOWLENS_AGENT_PROVIDER {
  return provider === KNOWLENS_AGENT_PROVIDER;
}
