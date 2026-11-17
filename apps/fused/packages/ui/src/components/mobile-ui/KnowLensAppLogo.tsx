import type { KnowLensAppLogoProps } from "@/components/mobile-ui/contract.js";
import { cn } from "@/components/lib/utils.js";
import { KnowLensAboutLogo } from "@/components/ui/KnowLensAboutLogo.js";

/**
 * KnowLens 应用标志：暖纸底 + 陶土色「鉴」字，深浅主题通用。
 * 装饰性图形：调用方负责在旁边给出可读的品牌文字，避免屏幕阅读器重复朗读。
 */
export function KnowLensAppLogo({ className }: KnowLensAppLogoProps) {
  return (
    <span
      data-app-logo="knowlens"
      aria-hidden="true"
      className={cn("inline-flex shrink-0 select-none", className)}
    >
      <KnowLensAboutLogo className="size-full" />
    </span>
  );
}