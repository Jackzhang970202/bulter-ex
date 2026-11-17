# KnowLens

KnowLens is a local-first AI workbench: an Electron desktop client with an embedded
agent runtime, plus a Python knowledge service.

This repository is a monorepo:

| Path | What it is |
|---|---|
| `apps/fused/` | Desktop product (Electron + React + agent runtime) |
| `services/knowledge/` | Python knowledge service (knowledge base, parsing, retrieval, experience-center reference) |
| `assets/brand/` | Brand icons |
| `docs/` | Plans and design notes |
| `_archive/` | Frozen legacy releases, shells and docs (not shipped) |

See [PROJECT_LAYOUT.md](PROJECT_LAYOUT.md) for the full layout.

## Build the desktop client

Requirements: Node.js 24.14.0, pnpm 10.33.2.

```bash
cd apps/fused
pnpm install
pnpm build:bootstrap
pnpm bundle:desktop -- --os win --arch x64
```

The installer is written to `apps/fused/packages/desktop/dist/`.
For the portable (no-install) zip and the release folder layout, run:

```bash
python tools/package_release.py
```

Outputs:

```text
release/<version>/
  KnowLens-Setup-<version>-win-x64.exe
  KnowLens-Portable-<version>-win-x64.zip
  sha256.txt
  sbom.json
```

## Python knowledge service

```bash
cd services/knowledge
python -m venv .venv
.venv/Scripts/activate
pip install -r requirements.txt
python run.py
```

## Licensing

- `apps/fused/` contains code derived from ZCode 3.18.2 under Apache-2.0.
  Its `LICENSE`, `NOTICE.md` and `THIRD-PARTY-NOTICES.md` are kept with the source
  and are shipped with the installer (About → Open Source Licenses).
- The Python service keeps its original MIT license (root `LICENSE`).

KnowLens branding (name, icons, theme) is not covered by the upstream license.