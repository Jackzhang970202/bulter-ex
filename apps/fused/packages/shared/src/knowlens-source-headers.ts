import { DEFAULT_KNOWLENS_ENDPOINT_ORIGIN } from "./knowlensEndpoint.js";

export const KNOWLENS_SOURCE_HEADERS = {
  "User-Agent": "KnowLens/unknown",
  "HTTP-Referer": DEFAULT_KNOWLENS_ENDPOINT_ORIGIN,
  "X-Title": "Z Code@electron",
} as const;

export interface BuildKnowLensSourceHeadersFromContextOptions {
  appVersion?: string;
  arch?: string;
  clientLanguage?: string;
  clientTimezone?: string;
  deviceMid?: string;
  endpointOrigin?: string;
  osVersion?: string;
  platform?: string;
  releaseChannel?: string;
  sourceTitle?: string;
}

export function normalizeKnowLensSourceHeaderValue(value: string | undefined): string | undefined {
  const trimmed = value?.trim();
  if (!trimmed || !/^[\x20-\x7e]+$/.test(trimmed)) {
    return undefined;
  }
  return trimmed;
}

export function buildKnowLensSourceHeadersFromContext(
  options: BuildKnowLensSourceHeadersFromContextOptions = {},
): Record<string, string> {
  const appVersion = normalizeKnowLensSourceHeaderValue(options.appVersion);
  const arch = normalizeKnowLensSourceHeaderValue(options.arch);
  const clientLanguage = normalizeKnowLensSourceHeaderValue(options.clientLanguage) ?? "unknown";
  const clientTimezone = normalizeKnowLensSourceHeaderValue(options.clientTimezone) ?? "unknown";
  const deviceMid = normalizeKnowLensSourceHeaderValue(options.deviceMid);
  const endpointOrigin =
    normalizeKnowLensSourceHeaderValue(options.endpointOrigin) ?? DEFAULT_KNOWLENS_ENDPOINT_ORIGIN;
  const osVersion = normalizeKnowLensSourceHeaderValue(options.osVersion);
  const platform = normalizeKnowLensSourceHeaderValue(options.platform);
  const releaseChannel = normalizeKnowLensSourceHeaderValue(options.releaseChannel);
  const sourceTitle = normalizeKnowLensSourceHeaderValue(options.sourceTitle) ?? "electron";

  return {
    ...KNOWLENS_SOURCE_HEADERS,
    "HTTP-Referer": endpointOrigin,
    "User-Agent": `KnowLens/${appVersion ?? "unknown"}`,
    ...(appVersion ? { "X-KnowLens-App-Version": appVersion } : {}),
    "X-Title": `Z Code@${sourceTitle}`,
    ...(platform && arch ? { "X-Platform": `${platform}-${arch}` } : {}),
    ...(releaseChannel ? { "X-Release-Channel": releaseChannel } : {}),
    "X-Client-Language": clientLanguage,
    "X-Client-Timezone": clientTimezone,
    ...(platform ? { "X-Os-Category": normalizeOsCategory(platform) } : {}),
    ...(osVersion ? { "X-Os-Version": osVersion } : {}),
    ...(deviceMid ? { "X-Device-Mid": deviceMid } : {}),
  };
}

function normalizeOsCategory(platform: string): string {
  switch (platform) {
    case "darwin":
      return "macos";
    case "win32":
      return "windows";
    default:
      return "linux";
  }
}
