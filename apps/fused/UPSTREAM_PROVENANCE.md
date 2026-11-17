# Upstream provenance

- Upstream: ZCode
- Version: 3.18.2
- Source snapshot: `D:\ccode\ZCode-main\ZCode-main` (source export, no `.git`)
- Copied into KnowLens on: 2026-11-17
- Upstream snapshot size: 241 MB, 18,680 files (before `pnpm install`)
- License: Apache-2.0 (`LICENSE`); notices in `NOTICE.md` and `THIRD-PARTY-NOTICES.md`

## Modification policy

- All KnowLens changes are tracked in this repository and marked with
  `Modified by KnowLens` in the file header where practical.
- Upstream files are not reformatted wholesale; keep diffs reviewable.
- This directory is pinned to the copied snapshot. Upgrades are explicit,
  reviewed merges against a newer upstream tag.

## Modifications

| Date | Area | Change |
|---|---|---|
| 2026-11-17 | — | Initial import, no source modifications |
| 2026-11-17 | Product identity | `desktop-product-identity.mjs`, `electron-builder.config.js`, `packages/desktop/package.json`: appId/productName/executable/scheme renamed to KnowLens |
| 2026-11-17 | Visible strings | `desktopMenu.ts`, `about.ts`, `desktopRuntimeEnv.ts`, 5 locale files, renderer HTML titles, installer log prefix |
| 2026-11-17 | Brand assets | `packages/desktop/build/icon*` and `build/icons/*` replaced with KnowLens artwork |
| 2026-11-17 | Deep links | `desktopOAuthDeepLink.ts`, `desktopLinuxDeepLinkRegistration.ts`, `desktopFinderOpenFolderWorkflow.ts`: `zcode://` → `knowlens://` |
| 2026-11-17 | Logo component | `packages/ui/src/components/ui/ZCodeAboutLogo.tsx` artwork replaced; export names retained for compatibility |
| 2026-11-17 | Login surface | `WelcomeScreen.tsx`: OAuth entry, hosted terms/privacy links and Z.AI copy removed; API-key form is the only entry |
| 2026-11-17 | Data root | `services/src/paths.ts`, `adapters/.../paths.ts`, `zcode-agent-runtime.ts`, `desktopDataBaseDirBootstrap.ts`: Windows data root moved to `%LOCALAPPDATA%\KnowLens`; user instructions use `~/.knowlens` |
| 2026-11-17 | Welcome flow | `WelcomeScreen.tsx`: replaced OAuth/API-key provider form with a single local-first "enter workspace" step; provider setup happens in Settings |
| 2026-11-17 | Theme | `styles.css` appended KnowLens parchment token overrides; `openWorkspacePageThemeHero.tsx` hero palette; default theme switched to light in renderer and store |
| 2026-11-17 | Internal workspace | `zcodeAgentService.ts`: plugin management workspace no longer creates a `.zcode` segment |
| 2026-11-17 | Visual identity | `RootStartupLoading.tsx`, `WindowsTopLeftLogo.tsx`, `DesktopTopOverlay.tsx`, `OccupationOnboardingVisual.tsx`, `mobile-ui/ZCodeAppLogo.tsx`, `ConversationDraftEmptyState.tsx`, share page and about window: all upstream Z artwork replaced with the KnowLens mark |
| 2026-11-17 | Local-only UX | Removed hosted upgrade action, mobile remote-control trigger, off-peak suggestions; account label is now "Local mode" in all locales |