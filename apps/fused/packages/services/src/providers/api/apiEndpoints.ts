import { buildRuntimeKnowLensApiUrl, resolveZaiBusinessBaseUrl } from "@knowlens/shared";

export const KNOWLENS_CLIENT_SCENES_URL = buildRuntimeKnowLensApiUrl(
  process.env,
  "/api/v1/client/scenes",
);

export const ZAI_API_HOST = resolveZaiBusinessBaseUrl(process.env);
