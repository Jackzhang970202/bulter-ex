import { getKnowLensCopy, type SupportedLocale, type UiLocale } from "@knowlens/i18n";

export function formatCliHelp(
  version: string,
  locale?: UiLocale,
  detectedLocale?: SupportedLocale,
): string {
  return getKnowLensCopy(locale, detectedLocale).cli.help(version);
}
