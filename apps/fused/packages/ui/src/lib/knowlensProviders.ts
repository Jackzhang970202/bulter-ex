import {
  KNOWLENS_AGENT_PROVIDER,
  KNOWLENS_AGENT_PROVIDER_LABEL,
  type KnowLensProvider,
} from "@knowlens/shared";

export const KNOWLENS_AGENT_PROVIDERS: KnowLensProvider[] = [KNOWLENS_AGENT_PROVIDER];

export const KNOWLENS_AGENT_PROVIDER_LABELS: Record<KnowLensProvider, string> = {
  glm: KNOWLENS_AGENT_PROVIDER_LABEL,
};

export function supportsKnowLensSessionFork(provider: KnowLensProvider): boolean {
  void provider;
  // 功能开关：fork 入口恢复对所有 KnowLens provider 开放；实际可操作性仍由 task 状态、
  // assistant 目标和运行中保护 guard 控制，避免把 active/failed 分支暴露为可 fork。
  return true;
}

export function shouldHideKnowLensSessionForkAction(provider: KnowLensProvider): boolean {
  return !supportsKnowLensSessionFork(provider);
}
