import type { ReactNode } from "react";
import { cn } from "@/components/lib/utils.js";
import { useKnowLensStore } from "@/store/StoreProvider.js";
import { normalizeThemePreference, resolveTheme } from "@/useTheme.js";
import type { Theme } from "@/useTheme.js";

interface ThemeHeroPalette {
  panel: string;
  meshBase: string;
  meshLight: string;
  glowPrimary: string;
  glowSecondary: string;
  heading: string;
  description: string;
}

function getThemeHeroPalette(theme: Theme): ThemeHeroPalette {
  // KnowLens parchment: the welcome / plugin-store hero uses warm paper tones
  // instead of the upstream blue mesh, in both light and dark variants.
  const dark = theme === "dark" || theme === "system" || theme === "zai-dark";
  if (dark) {
    return {
      meshBase: "#171512",
      meshLight: "#e08a63",
      panel:
        "bg-[linear-gradient(180deg,#171512_0%,#1e1b17_55%,#24211c_100%)] before:absolute before:inset-0 before:content-[''] before:bg-[radial-gradient(circle_at_18%_18%,rgba(224,138,99,0.16),transparent_24%),radial-gradient(circle_at_82%_14%,rgba(201,164,94,0.12),transparent_26%),radial-gradient(circle_at_70%_84%,rgba(224,138,99,0.08),transparent_30%)]",
      glowPrimary: "bg-[#e08a63]/18 mix-blend-screen",
      glowSecondary: "bg-[#c9a45e]/12 mix-blend-screen",
      heading: "text-[#f2ecdf]",
      description: "text-[#c3b9a7]",
    };
  }
  return {
    meshBase: "#f7f3eb",
    meshLight: "#c0663f",
    panel:
      "bg-[linear-gradient(180deg,#f7f3eb_0%,#f1ece1_55%,#eae3d6_100%)] before:absolute before:inset-0 before:content-[''] before:bg-[radial-gradient(circle_at_18%_20%,rgba(255,255,255,0.75),transparent_24%),radial-gradient(circle_at_82%_14%,rgba(192,102,63,0.14),transparent_26%),radial-gradient(circle_at_70%_84%,rgba(176,138,62,0.10),transparent_30%)]",
    glowPrimary: "bg-[#c0663f]/18 mix-blend-multiply",
    glowSecondary: "bg-[#b08a3e]/12 mix-blend-multiply",
    heading: "text-[#211f1a]",
    description: "text-[#575247]",
  };
}

export function useResolvedThemeHeroPalette(): ThemeHeroPalette {
  const theme = useKnowLensStore((state) => state.theme);
  // 主题存储可能是旧值 light/dark，但实际应用的是 Zai Light/Zai Dark；
  // 背景调色板必须跟实际主题一致，否则登录页会出现蓝色渐变与页面主题不匹配。
  const appliedTheme =
    theme === "system"
      ? resolveTheme(theme) === "dark"
        ? "zai-dark"
        : "zai-light"
      : normalizeThemePreference(theme);

  return getThemeHeroPalette(appliedTheme);
}

export function ThemeHeroVisual(props: {
  className?: string;
  contentClassName?: string;
  children?: ReactNode;
}) {
  const palette = useResolvedThemeHeroPalette();

  return (
    <div className={cn("relative overflow-hidden", palette.panel, props.className)}>
      <div
        className={cn(
          "pointer-events-none absolute left-[-12%] top-[18%] h-[42rem] w-[42rem] rounded-full blur-3xl",
          palette.glowPrimary,
        )}
      />
      <div
        className={cn(
          "pointer-events-none absolute right-[-18%] bottom-[-14%] h-[36rem] w-[36rem] rounded-full blur-3xl",
          palette.glowSecondary,
        )}
      />
      {props.children ? (
        <div className={cn("relative z-10", props.contentClassName)}>{props.children}</div>
      ) : null}
    </div>
  );
}
