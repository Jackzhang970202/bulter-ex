import {
  buildRuntimeKnowLensEndpointUrls,
  KNOWLENS_ENV,
  type RuntimeKnowLensEndpointEnv,
} from "@knowlens/shared";

interface RendererImportMetaEnv {
  VITE_KNOWLENS_BASE_URL?: string;
  VITE_KNOWLENS_ENDPOINT_ORIGIN?: string;
}

function readRendererImportMetaEnv(): RendererImportMetaEnv {
  return ((import.meta as ImportMeta & { env?: RendererImportMetaEnv }).env ??
    {}) as RendererImportMetaEnv;
}

export function createRendererKnowLensEndpointEnv(
  env: RendererImportMetaEnv = readRendererImportMetaEnv(),
): RuntimeKnowLensEndpointEnv {
  return {
    KNOWLENS_ENV,
    // UI 侧的 knowlens-plan 占位 provider 以前只看 KNOWLENS_ENV，
    // 没有消费 Vite 注入的 base url，导致自定义测试域名时 renderer 和 host/service 可能不一致。
    KNOWLENS_BASE_URL: env.VITE_KNOWLENS_BASE_URL,
    KNOWLENS_ENDPOINT_ORIGIN: env.VITE_KNOWLENS_ENDPOINT_ORIGIN,
  };
}

export const RENDERER_KNOWLENS_ENDPOINT_URLS = buildRuntimeKnowLensEndpointUrls(
  createRendererKnowLensEndpointEnv(),
);
