import {
  knowlensProtocolMethods,
  knowlensPluginsReferenceCatalogResultSchema,
  type KnowLensPluginsReferenceCatalogParams,
} from "@knowlens/shared";
import type { KnowLensProtocolClient } from "#src/knowlens-agent/knowlensProtocolClient.js";

/** 旧协议严格校验响应；新展示字段走独立入口，只有 -32601 能证明旧 Agent 不支持。 */
export async function requestPluginReferenceCatalog(
  client: Pick<KnowLensProtocolClient, "request">,
  params: KnowLensPluginsReferenceCatalogParams,
) {
  try {
    return await client.request(
      knowlensProtocolMethods.pluginsReferenceCatalogWithCategory,
      params,
      knowlensPluginsReferenceCatalogResultSchema,
    );
  } catch (error) {
    if (!(typeof error === "object" && error !== null && "code" in error && error.code === -32601))
      throw error;
    return client.request(
      knowlensProtocolMethods.pluginsReferenceCatalog,
      params,
      knowlensPluginsReferenceCatalogResultSchema,
    );
  }
}
