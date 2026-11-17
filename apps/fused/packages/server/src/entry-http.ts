import {
  createServerHostServices,
  createTopicResourcePeers,
  getAppConfigDir,
} from "@knowlens/services/node";
import {
  materializeBundledKnowLensBuiltinProviderConfig,
  readBundledKnowLensBuiltinProviderConfig,
} from "./bundledKnowLensBuiltinProviderConfig.js";
import { createHttpServer, resolveHttpServerId } from "./http.js";

async function main(): Promise<void> {
  const knowlensBuiltinProviderConfigFilePath = await materializeBundledKnowLensBuiltinProviderConfig({
    environmentConfigRoot: getAppConfigDir(),
    content: readBundledKnowLensBuiltinProviderConfig(),
  });
  const port = Number(process.env["PORT"]) || 3030;
  const host = process.env["KNOWLENS_SERVER_HOST"]?.trim() || process.env["HOST"]?.trim() || undefined;
  const staticRoot = process.env["KNOWLENS_WEB_STATIC_ROOT"]?.trim() || undefined;
  const authToken = process.env["KNOWLENS_SERVER_AUTH_TOKEN"]?.trim() || undefined;
  const topicResourcePeers = createTopicResourcePeers();
  const serverId = resolveHttpServerId();
  const { services, workspaceIdentityMapper, migrationFailedPathCount } =
    await createServerHostServices({
      topicResourceRelayChannel: (request) => topicResourcePeers.getChannel(request),
      sourceServerId: serverId,
      knowlensBuiltinProviderConfigFilePath,
      providerProvisioningTargetEnabled: Boolean(authToken),
    });

  createHttpServer(services, port, {
    serverId,
    workspaceIdentityMapper,
    migrationFailedPathCount,
    virtualProjects: true,
    topicResourcePeers,
    ...(host ? { host } : {}),
    ...(staticRoot ? { staticRoot, spaFallback: true } : {}),
    ...(authToken ? { authToken, authRequired: true } : {}),
  });
}

void main().catch((error: unknown) => {
  console.error("[knowlens-server:http] startup failed", error);
  process.exitCode = 1;
});
