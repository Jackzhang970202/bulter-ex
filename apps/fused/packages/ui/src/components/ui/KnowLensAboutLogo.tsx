import { cn } from "@/components/lib/utils.js";

/**
 * KnowLens brand mark. The export names are kept for upstream compatibility;
 * the artwork itself is KnowLens-only and must not carry upstream trademarks.
 */
export function KnowLensAboutLogo({ className }: { className?: string }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 64 64"
      role="img"
      aria-label="KnowLens"
      className={cn("h-auto w-10 shrink-0", className)}
    >
      <rect width="64" height="64" rx="14" fill="#c0663f" />
      <text
        x="32"
        y="46"
        textAnchor="middle"
        fontSize="38"
        fontFamily="Songti SC, STSong, SimSun, Georgia, serif"
        fill="#fffdf8"
      >
        鉴
      </text>
    </svg>
  );
}

export function KnowLensWordmarkLogo({ className }: { className?: string }) {
  return (
    <span
      className={cn("shrink-0 font-semibold tracking-tight", className)}
      aria-label="KnowLens"
    >
      KnowLens
    </span>
  );
}