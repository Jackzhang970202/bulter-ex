import { net } from "electron";
import {
  buildHelpAppConfigUrl,
  buildKnowLensSourceHeadersFromContext,
  createHelpAppConfigReader,
  isOfflineKnowLensEndpoint,
  resolveOptionalKnowLensAuthorization,
  type KnowLensJwtTokenResolver,
  KNOWLENS_ENV,
} from "@knowlens/shared";

export function createDesktopHelpConfigReader(options: {
  resolveEndpointOrigin: () => Promise<string>;
  appVersion: string;
  deviceMid: string;
  /** 当前界面语言；以前不传，X-Client-Language 固定为 unknown。 */
  getClientLanguage: () => string;
  resolveKnowLensJwtToken?: KnowLensJwtTokenResolver;
}) {
  const read = createHelpAppConfigReader({
    fetchImpl: (input, init) => net.fetch(input instanceof URL ? input.href : input, init),
  });
  return async () => {
    const endpointOrigin = await options.resolveEndpointOrigin();
    // 本地版帮助菜单使用内置文档/反馈地址；不对占位域名发请求，也不携带 device_mid。
    if (isOfflineKnowLensEndpoint(endpointOrigin)) {
      return {};
    }
    const authorization = await resolveOptionalKnowLensAuthorization(options.resolveKnowLensJwtToken);
    return read(
      buildHelpAppConfigUrl(
        endpointOrigin,
        options.appVersion,
        `${process.platform}-${process.arch}`,
      ),
      {
        ...(authorization ? { Authorization: authorization } : {}),
        ...buildKnowLensSourceHeadersFromContext({
          endpointOrigin,
          appVersion: options.appVersion,
          clientLanguage: options.getClientLanguage(),
          deviceMid: options.deviceMid,
          platform: process.platform,
          arch: process.arch,
          releaseChannel: KNOWLENS_ENV,
          sourceTitle: "electron",
        }),
      },
    );
  };
}
