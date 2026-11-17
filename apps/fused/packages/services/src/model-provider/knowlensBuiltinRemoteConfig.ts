import { downloadKnowLensBuiltinRelease, type KnowLensBuiltinRelease } from "@knowlens/provider-node";
import type { ApiClient, KnowLensJwtTokenResolver } from "@knowlens/shared";

export interface FetchKnowLensBuiltinRemoteReleaseOptions {
  readonly apiClient: ApiClient;
  readonly endpointOrigin: string;
  readonly appVersion: string;
  readonly platform: string;
  readonly signal?: AbortSignal;
  readonly resolveKnowLensJwtToken?: KnowLensJwtTokenResolver;
}

/** Services 仅注入既有网络装配；URL、预算与 Release 校验由 provider-node 唯一实现。 */
export async function fetchKnowLensBuiltinRemoteRelease(
  options: FetchKnowLensBuiltinRemoteReleaseOptions,
): Promise<KnowLensBuiltinRelease | null> {
  return downloadKnowLensBuiltinRelease({
    endpointOrigin: options.endpointOrigin,
    appVersion: options.appVersion,
    platform: options.platform,
    signal: options.signal,
    resolveKnowLensJwtToken: options.resolveKnowLensJwtToken,
    request: (url, init) => options.apiClient.request(url, init),
  });
}
