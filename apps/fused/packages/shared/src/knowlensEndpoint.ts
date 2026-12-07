import type { KnowLensEnv } from "./env.js";

export const DEFAULT_KNOWLENS_ENDPOINT_ORIGIN = "https://knowlens.local";
export const TEST_KNOWLENS_ENDPOINT_ORIGIN = "https://knowlens.local";
export const CODING_PLAN_LOCAL_WEBVIEW_ORIGIN = "http://localhost:3000";
export const DEFAULT_BIGMODEL_API_ORIGIN = "https://bigmodel.cn";
export const TEST_BIGMODEL_API_ORIGIN = "https://bigmodel.cn";
export const DEFAULT_ZAI_OAUTH_ORIGIN = "https://chat.z.ai";
export const TEST_ZAI_OAUTH_ORIGIN = "https://chat.z.ai";
export const DEFAULT_ZAI_BUSINESS_BASE_URL = "https://api.z.ai";
export const TEST_ZAI_BUSINESS_BASE_URL = "https://api.z.ai";
export const DEFAULT_ZAI_OAUTH_CLIENT_ID = "client_P8X5CMWmlaRO9gyO-KSqtg";
export const TEST_ZAI_OAUTH_CLIENT_ID = "client_P8X5CMWmlaRO9gyO-KSqtg";
export const DEFAULT_WEB_REMOTE_CONTROL_RELAY_WS_URL = "wss://knowlens.local/api/v1/remote/ws2";
export const WEB_REMOTE_CONTROL_V4_MIN_APP_VERSION = "3.4.0";

/**
 * KnowLens 本地版的安全边界：默认占位域名与保留域名永远不应产生真实网络请求。
 *
 * 上游代码把大量“可选云端能力”（营销投放、套餐账单、客户端灰度、强制升级、
 * 帮助配置）默认指向 `knowlens.local`。该域名不是 KnowLens 的真实后端，DNS 解析
 * 必然失败；但失败前仍会发起 DNS/UDP 请求，并可能被局域网 mDNS/LLMNR 响应劫持。
 * 本地版在请求出口统一拦截，确保这些能力即使被 UI 调用也不会把设备标识、版本号、
 * 语言或账号凭据发到任何地方。
 */
export function isOfflineKnowLensEndpoint(value: string | URL | null | undefined): boolean {
  if (value === null || value === undefined) return true;
  try {
    const url = new URL(value.toString());
    const host = url.hostname.toLowerCase();
    return (
      host === "knowlens.local" ||
      host.endsWith(".knowlens.local") ||
      host === "cdn-knowlens.local" ||
      host.endsWith(".cdn-knowlens.local") ||
      host.endsWith(".invalid")
    );
  } catch {
    return true;
  }
}

export interface BuildKnowLensEndpointUrlsOptions {
  appVersion?: string;
}

function isWebRemoteControlV4AppVersion(appVersion: string | undefined): boolean {
  if (!appVersion) {
    return false;
  }

  // knowlensEndpoint 会被 Vite 配置在 Node 加载期直接导入，不能依赖源码态 `.js` runtime import。
  // 这里只比较固定的稳定版门槛；高于 3.4.0 的预发布版本仍满足门槛，3.4.0 自身的预发布版本不满足。
  const normalizedVersion = appVersion.trim().replace(/^v/i, "");
  const match = normalizedVersion.match(
    /^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-([^+]+))?(?:\+(.+))?$/,
  );
  if (!match) {
    return false;
  }

  const prereleaseIdentifiers = match[4]?.split(".");
  const hasValidPrerelease =
    prereleaseIdentifiers === undefined ||
    prereleaseIdentifiers.every(
      (identifier) =>
        /^[0-9A-Za-z-]+$/.test(identifier) &&
        (!/^\d+$/.test(identifier) || /^(0|[1-9]\d*)$/.test(identifier)),
    );
  const buildIdentifiers = match[5]?.split(".");
  const hasValidBuild =
    buildIdentifiers === undefined ||
    buildIdentifiers.every((identifier) => /^[0-9A-Za-z-]+$/.test(identifier));
  if (!hasValidPrerelease || !hasValidBuild) {
    return false;
  }

  const versionParts = [Number(match[1]), Number(match[2]), Number(match[3])];
  const floorParts = WEB_REMOTE_CONTROL_V4_MIN_APP_VERSION.split(".").map(Number);
  for (let index = 0; index < floorParts.length; index += 1) {
    if (versionParts[index]! !== floorParts[index]!) {
      return versionParts[index]! > floorParts[index]!;
    }
  }

  return prereleaseIdentifiers === undefined;
}

export interface KnowLensEndpointUrls {
  origin: string;
  apiBaseUrl: string;
  remoteUrl: string;
  webRemoteCallbackUrl: string;
  webShareCallbackUrl: string;
  relayWsUrl: string;
  knowlensPlanOpenAiBaseUrl: string;
  knowlensPlanAnthropicBaseUrl: string;
  knowlensPlanBillingCurrentUrl: string;
  knowlensPlanBillingBalanceUrl: string;
}

export interface RuntimeKnowLensEndpointEnv {
  [key: string]: string | undefined;
  KNOWLENS_ENV?: string;
  KNOWLENS_BASE_URL?: string;
  KNOWLENS_ENDPOINT_ORIGIN?: string;
  KNOWLENS_TEST_BASE_URL?: string;
  KNOWLENS_PRODUCTION_BASE_URL?: string;
}

export interface RuntimeBigModelApiEnv {
  [key: string]: string | undefined;
  KNOWLENS_ENV?: string;
  BIGMODEL_API_BASE_URL?: string;
  BIGMODEL_TEST_API_BASE_URL?: string;
  BIGMODEL_PRODUCTION_API_BASE_URL?: string;
}

export interface RuntimeZaiEndpointEnv {
  [key: string]: string | undefined;
  KNOWLENS_ENV?: string;
  ZAI_OAUTH_ORIGIN?: string;
  ZAI_TEST_OAUTH_ORIGIN?: string;
  ZAI_PRODUCTION_OAUTH_ORIGIN?: string;
  ZAI_BUSINESS_BASE_URL?: string;
  ZAI_TEST_BUSINESS_BASE_URL?: string;
  ZAI_PRODUCTION_BUSINESS_BASE_URL?: string;
  ZAI_OAUTH_CLIENT_ID?: string;
  ZAI_TEST_OAUTH_CLIENT_ID?: string;
  ZAI_PRODUCTION_OAUTH_CLIENT_ID?: string;
  ZAI_OAUTH_APP_ID?: string;
}

export interface RuntimeProductEndpointEnv
  extends RuntimeKnowLensEndpointEnv, RuntimeBigModelApiEnv, RuntimeZaiEndpointEnv {}

export interface RuntimeProductEndpointConfig {
  knowlensEnv: KnowLensEnv;
  knowlensEndpointOrigin: string;
  knowlensEndpointUrls: KnowLensEndpointUrls;
  zaiOAuthOrigin: string;
  zaiBusinessBaseUrl: string;
  zaiOAuthClientId: string;
  bigModelApiOrigin: string;
}

function readRuntimeEnvValue(
  env: Record<string, string | undefined>,
  key: string,
): string | undefined {
  const value = env[key]?.trim();
  return value ? value : undefined;
}

function readRuntimeKnowLensEnvScopedValue(
  env: Record<string, string | undefined>,
  knowlensEnv: KnowLensEnv,
  testKey: string,
  productionKey: string,
): string | undefined {
  return readRuntimeEnvValue(env, knowlensEnv === "production" ? productionKey : testKey);
}

export function normalizeKnowLensEndpointOrigin(value: string): string {
  const trimmed = value.trim();
  if (!trimmed) {
    throw new Error("KnowLens endpoint origin is empty");
  }

  const parsed = new URL(trimmed);
  if (parsed.protocol !== "https:" && parsed.protocol !== "http:") {
    throw new Error("KnowLens endpoint origin must use http or https");
  }
  return parsed.origin;
}

function isLoopbackHostname(hostname: string): boolean {
  return hostname === "localhost" || hostname === "127.0.0.1" || hostname === "::1";
}

export function isTrustedCodingPlanWebviewOrigin(
  value: string | null | undefined,
  options?: {
    e2eStoreBridgeEnabled?: boolean;
  },
): boolean {
  if (!value) return false;
  try {
    const origin = normalizeKnowLensEndpointOrigin(value);
    if (
      origin === DEFAULT_KNOWLENS_ENDPOINT_ORIGIN ||
      origin === TEST_KNOWLENS_ENDPOINT_ORIGIN ||
      origin === CODING_PLAN_LOCAL_WEBVIEW_ORIGIN
    ) {
      return true;
    }
    const parsed = new URL(origin);
    return options?.e2eStoreBridgeEnabled === true && isLoopbackHostname(parsed.hostname);
  } catch {
    return false;
  }
}

export function resolveKnowLensEndpointOrigin(options?: {
  env?: KnowLensEnv;
  envBaseOrigin?: string | null;
  overrideOrigin?: string | null;
}): string {
  const env = options?.env ?? "test";
  const envBaseOrigin = options?.envBaseOrigin?.trim();
  if (env === "production") {
    return envBaseOrigin
      ? normalizeKnowLensEndpointOrigin(envBaseOrigin)
      : DEFAULT_KNOWLENS_ENDPOINT_ORIGIN;
  }

  const overrideOrigin = options?.overrideOrigin?.trim();
  if (overrideOrigin) {
    return normalizeKnowLensEndpointOrigin(overrideOrigin);
  }

  return envBaseOrigin ? normalizeKnowLensEndpointOrigin(envBaseOrigin) : TEST_KNOWLENS_ENDPOINT_ORIGIN;
}

export function resolveRuntimeKnowLensEnv(env: RuntimeKnowLensEndpointEnv = {}): KnowLensEnv {
  // 独立 CLI / 服务测试未注入 KNOWLENS_ENV 时默认生产域；桌面测试包会显式下发 KNOWLENS_ENV=test。
  return env.KNOWLENS_ENV?.trim().toLowerCase() === "test" ? "test" : "production";
}

export function resolveRuntimeKnowLensEndpointOrigin(
  env: RuntimeKnowLensEndpointEnv = {},
  options?: { overrideOrigin?: string | null },
): string {
  const knowlensEnv = resolveRuntimeKnowLensEnv(env);
  const scopedBaseOrigin =
    knowlensEnv === "production"
      ? readRuntimeEnvValue(env, "KNOWLENS_PRODUCTION_BASE_URL")
      : readRuntimeEnvValue(env, "KNOWLENS_TEST_BASE_URL");

  return resolveKnowLensEndpointOrigin({
    env: knowlensEnv,
    envBaseOrigin:
      readRuntimeEnvValue(env, "KNOWLENS_BASE_URL") ??
      readRuntimeEnvValue(env, "KNOWLENS_ENDPOINT_ORIGIN") ??
      scopedBaseOrigin,
    overrideOrigin: options?.overrideOrigin,
  });
}

export function buildRuntimeKnowLensEndpointUrls(
  env: RuntimeKnowLensEndpointEnv = {},
): KnowLensEndpointUrls {
  return buildKnowLensEndpointUrls(resolveRuntimeKnowLensEndpointOrigin(env));
}

export function buildRuntimeKnowLensApiUrl(env: RuntimeKnowLensEndpointEnv = {}, path: string): string {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  return `${resolveRuntimeKnowLensEndpointOrigin(env)}${normalizedPath}`;
}

export function resolveWebRemoteControlRelayWsUrl(options?: {
  endpointOrigin?: string | null | undefined;
  overrideUrl?: string | null | undefined;
}): string {
  const overrideUrl = options?.overrideUrl?.trim();
  if (overrideUrl) {
    return overrideUrl;
  }

  const origin = new URL(
    normalizeKnowLensEndpointOrigin(options?.endpointOrigin?.trim() || DEFAULT_KNOWLENS_ENDPOINT_ORIGIN),
  );
  origin.protocol = origin.protocol === "https:" ? "wss:" : "ws:";
  origin.pathname = "/api/v1/remote/ws2";
  return origin.toString();
}

export function resolveBigModelApiOrigin(env: RuntimeBigModelApiEnv = {}): string {
  const knowlensEnv = resolveRuntimeKnowLensEnv(env);
  const scopedBaseOrigin =
    knowlensEnv === "production"
      ? readRuntimeEnvValue(env, "BIGMODEL_PRODUCTION_API_BASE_URL")
      : readRuntimeEnvValue(env, "BIGMODEL_TEST_API_BASE_URL");
  const fallbackOrigin =
    knowlensEnv === "production" ? DEFAULT_BIGMODEL_API_ORIGIN : TEST_BIGMODEL_API_ORIGIN;

  return normalizeKnowLensEndpointOrigin(
    readRuntimeEnvValue(env, "BIGMODEL_API_BASE_URL") ?? scopedBaseOrigin ?? fallbackOrigin,
  );
}

export function buildBigModelApiUrl(env: RuntimeBigModelApiEnv = {}, path: string): string {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  return `${resolveBigModelApiOrigin(env)}${normalizedPath}`;
}

export function buildBigModelCodingPlanPersonalManageUrl(env: RuntimeBigModelApiEnv = {}): string {
  // 修复原因：BigModel Coding Plan 管理页要跟随 KNOWLENS_ENV；
  // 测试环境如果继续写死 bigmodel.cn，会把测试账号带到生产套餐页。
  return buildBigModelApiUrl(env, "/coding-plan/personal/overview");
}

export function buildBigModelCodingPlanTeamManageUrl(env: RuntimeBigModelApiEnv = {}): string {
  return buildBigModelApiUrl(env, "/coding-plan/team/plans");
}

export function resolveZaiOAuthOrigin(env: RuntimeZaiEndpointEnv = {}): string {
  const knowlensEnv = resolveRuntimeKnowLensEnv(env);
  const scopedOrigin = readRuntimeKnowLensEnvScopedValue(
    env,
    knowlensEnv,
    "ZAI_TEST_OAUTH_ORIGIN",
    "ZAI_PRODUCTION_OAUTH_ORIGIN",
  );
  const fallbackOrigin =
    knowlensEnv === "production" ? DEFAULT_ZAI_OAUTH_ORIGIN : TEST_ZAI_OAUTH_ORIGIN;

  return normalizeKnowLensEndpointOrigin(
    readRuntimeEnvValue(env, "ZAI_OAUTH_ORIGIN") ?? scopedOrigin ?? fallbackOrigin,
  );
}

export function resolveZaiBusinessBaseUrl(env: RuntimeZaiEndpointEnv = {}): string {
  const knowlensEnv = resolveRuntimeKnowLensEnv(env);
  const scopedOrigin = readRuntimeKnowLensEnvScopedValue(
    env,
    knowlensEnv,
    "ZAI_TEST_BUSINESS_BASE_URL",
    "ZAI_PRODUCTION_BUSINESS_BASE_URL",
  );
  const fallbackOrigin =
    knowlensEnv === "production" ? DEFAULT_ZAI_BUSINESS_BASE_URL : TEST_ZAI_BUSINESS_BASE_URL;

  return normalizeKnowLensEndpointOrigin(
    readRuntimeEnvValue(env, "ZAI_BUSINESS_BASE_URL") ?? scopedOrigin ?? fallbackOrigin,
  );
}

export function resolveZaiOAuthClientId(env: RuntimeZaiEndpointEnv = {}): string {
  const knowlensEnv = resolveRuntimeKnowLensEnv(env);
  const scopedClientId = readRuntimeKnowLensEnvScopedValue(
    env,
    knowlensEnv,
    "ZAI_TEST_OAUTH_CLIENT_ID",
    "ZAI_PRODUCTION_OAUTH_CLIENT_ID",
  );
  const fallbackClientId =
    knowlensEnv === "production" ? DEFAULT_ZAI_OAUTH_CLIENT_ID : TEST_ZAI_OAUTH_CLIENT_ID;

  return (
    readRuntimeEnvValue(env, "ZAI_OAUTH_CLIENT_ID") ??
    scopedClientId ??
    readRuntimeEnvValue(env, "ZAI_OAUTH_APP_ID") ??
    fallbackClientId
  );
}

export function buildZaiOAuthUrl(origin: string, path: string): string {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  return `${normalizeKnowLensEndpointOrigin(origin)}${normalizedPath}`;
}

export function buildRuntimeZaiOAuthUrl(env: RuntimeZaiEndpointEnv = {}, path: string): string {
  return buildZaiOAuthUrl(resolveZaiOAuthOrigin(env), path);
}

export function buildRuntimeZaiBusinessUrl(env: RuntimeZaiEndpointEnv = {}, path: string): string {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  return `${resolveZaiBusinessBaseUrl(env)}${normalizedPath}`;
}

export function resolveRuntimeProductEndpointConfig(
  env: RuntimeProductEndpointEnv = {},
): RuntimeProductEndpointConfig {
  const knowlensEnv = resolveRuntimeKnowLensEnv(env);
  const knowlensEndpointOrigin = resolveRuntimeKnowLensEndpointOrigin(env);

  return {
    knowlensEnv,
    knowlensEndpointOrigin,
    knowlensEndpointUrls: buildKnowLensEndpointUrls(knowlensEndpointOrigin),
    zaiOAuthOrigin: resolveZaiOAuthOrigin(env),
    zaiBusinessBaseUrl: resolveZaiBusinessBaseUrl(env),
    zaiOAuthClientId: resolveZaiOAuthClientId(env),
    bigModelApiOrigin: resolveBigModelApiOrigin(env),
  };
}

export function buildKnowLensEndpointUrls(
  origin: string,
  options: BuildKnowLensEndpointUrlsOptions = {},
): KnowLensEndpointUrls {
  const normalizedOrigin = normalizeKnowLensEndpointOrigin(origin);
  const parsed = new URL(normalizedOrigin);
  const wsProtocol = parsed.protocol === "https:" ? "wss:" : "ws:";
  const wsOrigin = `${wsProtocol}//${parsed.host}`;
  // 无法解析或低于分界版本时保守使用 v3，避免开发版本和旧客户端进入未兼容的 v4 页面。
  const remoteVersion = isWebRemoteControlV4AppVersion(options.appVersion) ? "v4" : "v3";

  return {
    origin: normalizedOrigin,
    apiBaseUrl: `${normalizedOrigin}/api/v1`,
    remoteUrl: `${normalizedOrigin}/remote/${remoteVersion}`,
    webRemoteCallbackUrl: `${normalizedOrigin}/remote/v4`,
    webShareCallbackUrl: `${normalizedOrigin}/cn/share/callback`,
    relayWsUrl: `${wsOrigin}/api/v1/remote/ws2`,
    knowlensPlanOpenAiBaseUrl: `${normalizedOrigin}/api/v1/knowlens-plan`,
    knowlensPlanAnthropicBaseUrl: `${normalizedOrigin}/api/v1/knowlens-plan/anthropic`,
    knowlensPlanBillingCurrentUrl: `${normalizedOrigin}/api/v1/knowlens-plan/billing/current`,
    knowlensPlanBillingBalanceUrl: `${normalizedOrigin}/api/v1/knowlens-plan/billing/balance`,
  };
}

export function rewriteKnowLensEndpointUrl(input: string | URL, endpointOrigin: string): string | URL {
  const originalUrl = typeof input === "string" ? input : input.toString();
  let parsed: URL;
  try {
    parsed = new URL(originalUrl);
  } catch {
    return input;
  }
  const sourceOrigin = DEFAULT_KNOWLENS_ENDPOINT_ORIGIN;
  if (parsed.origin !== sourceOrigin) {
    return input;
  }

  const targetOrigin = normalizeKnowLensEndpointOrigin(endpointOrigin);
  if (targetOrigin === sourceOrigin) {
    return input;
  }

  const target = new URL(targetOrigin);
  target.pathname = parsed.pathname;
  target.search = parsed.search;
  target.hash = parsed.hash;
  return target.toString();
}
