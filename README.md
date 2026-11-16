# KnowLens 知鉴

**Answers with evidence. Knowledge that evolves.**

KnowLens is a department-level knowledge Q&A and experience-evolution agent. It turns documents, images, and meeting recordings into searchable, citable, verifiable knowledge, and improves itself through a human-reviewed loop: **candidate → review → rule / profile → release**. It ships with **193 catalogued capabilities**, a knowledge cockpit, an agent platform (agents, 1,137 installable open-source skills, experts, teams, workflows, automation) and a self-built agent harness with an event-sourced runtime.

English | [简体中文](README.zh-CN.md)

![License](https://img.shields.io/badge/license-MIT-blue.svg)
![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)
![Version](https://img.shields.io/badge/version-0.3.0-green.svg)

## Screenshots

| Cockpit | Knowledge spaces |
|---|---|
| ![Cockpit](docs/images/dashboard.png) | ![Knowledge spaces](docs/images/knowledge.png) |

| Q&A | Experience center |
|---|---|
| ![Q&A](docs/images/chat.png) | ![Experience center](docs/images/experience.png) |

| Digital employee workbench |
|---|
| ![Task center](docs/images/tasks.png) |

## Features

| Capability | Description |
|---|---|
| Space / library isolation | A space is the isolation boundary. Multiple libraries inside one space can be queried jointly; cross-space queries are impossible. |
| Five-stage Q&A | Scope routing → page-level evidence gathering → sufficiency check → structured answer → citation verification. |
| Verifiable citations | Citations point to document pages and can expand to the original text; invalid citations are removed. |
| Two chat surfaces | Knowledge-base chat and temporary-material chat, plus a mini Q&A dock on each library page. |
| In-space traceable assistant | Ask about the current library or document, or select any text/number to ask where it came from. Provenance cards show the source document/page/table/figure, formulas and inputs, and jump back to highlighted source text. |
| URL ingestion | Paste a public page URL, preview the extracted Markdown, tag it, and index it into a library. |
| Multimodal ingestion | PDF (text / scanned / mixed), Word, PPT, Excel, Markdown, images, and audio recordings. |
| Image understanding | Each image is transcribed and semantically described, then inserted into the document in reading order and made searchable. |
| Audio pipeline | ffmpeg normalization → ASR → timestamped transcript → structured meeting minutes (agenda / decisions / actions / terms). |
| Experience evolution | Candidate extraction, three-level deduplication, human review, rules / profiles, space-level release digest, versioning, rollback, and evidence replay. |
| Cockpit | Knowledge health, answer verdicts, ingestion trends, library health, risks, and model usage. |
| Agent harness | Event-sourced runtime: turn → step → tool loop, per-step streaming, approvals, cancellation, replay and JSONL export. Every intermediate step is visible and auditable. |
| Digital employee workbench | `/tasks`: three-column task workbench — task list and capability navigation on the left, task conversation and execution steps in the middle, artifacts / files / changes / preview on the right. Each task owns a Harness session and workspace. |
| Modes, skills and automation | Ask (read-only) / Craft (execute) / Plan (plan then confirm) modes; installed skills with automatic matching; cron or one-off triggers, inbound webhooks and application-internal / WeCom / Slack connectors. |
| Office deliverables | `office_write` produces Word, Excel and PowerPoint files; binary artifacts are previewed as extracted text and downloadable. |
| Projects and collaboration | Projects group tasks with owner/editor/viewer roles, member management, a project activity feed and member-scoped task access. |
| Remote assistant | WeCom / QQ / generic IM webhook channels can list, inspect, continue, accept, retry and create tasks remotely, with optional HMAC signatures. |
| Document-source connectors | Tencent Docs / ima / Lexiang connectors take a gateway URL and either an access token or OAuth2 client credentials, then sync account documents into a shared workspace. |
| Workspaces and diffs | Choose or create a server workspace, or import a local folder into it; file revisions produce line-level red/green diffs. |
| Desktop and mobile | `python run_desktop.py` opens a native pywebview window with an embedded server; `dist/KnowLens/KnowLens.exe` is the PyInstaller build; a Tauri 2 shell and PWA manifest/service worker are also included. |


## Agent platform (0.3.0)

The knowledge core is also an agent platform: agents, skills, experts, teams,
workflows and automation live in the same process, database and interface.

| Capability | Description |
|---|---|
| Agents | Author persona, model, temperature, step budget, knowledge scope, skills and tool permissions; publish with version snapshots and roll back. |
| Unified workspace | One composer for knowledge, agents, experts, teams, workflows and Excel Q&A; attachments, structured run forms and traces in one view. |
| AI creation | Describe a goal; the platform drafts a validated workflow, agent or team with clarifying questions; nothing is published automatically. |
| Share & artifacts | Read-only conversation links, standalone artifact pages, and agent version diffs. |
| External runtime | Optional zdata-agent-starter sidecar: discovers its agents/teams/workflows and runs them through the same chat (`ZDATA_BASE_URL`). |
| Excel 问数 | Upload xlsx/xls/csv, profile sheets/columns, ask in natural language; generated pandas runs in an AST-checked subprocess; answers include result tables and optional charts. |
| Skill marketplace | **1,137 open-source skills** harvested from four MIT/upstream repositories (metadata-only catalog); install on demand, search by category/licence, import from URL, author prompt/HTTP/script/MCP skills, and bundle them into first-class skill packs. |
| Experts | Publish an agent as a discoverable expert with expertise tags, rating and usage count; chat from the expert profile. |
| Teams | Round-table, supervisor-routed and handoff strategies over multiple agents, with a synthesizer and bounded turns. |
| Workflows | Typed DAGs (LLM / agent / skill / tool / knowledge / condition / parallel / approval / delay), JSON editor, live DAG preview, run trace and approval resume. |
| MCP registry | Browse the official MCP server registry, discover tools, and install a remote server as an executable skill. |
| Tools | Allow-listed registry: knowledge search, calculator, JSON query, time, HTTP (SSRF-guarded), file read, web search. Every call is recorded, including depth-limited agent-to-agent delegation. |
| Memory and evolution | Session history, user/agent/space/global memory, candidate extraction from corrections and failed runs, human approval, and injection into prompts. |
| Evaluation | Per-agent evaluation sets with keyword checks and version-tied scores. |
| Automation | Five-field cron schedules for agents and workflows, run-now, next-run calculation and run history. |
| Operations | Header-based users with admin/editor/viewer roles, publication review, append-only audit log, artifacts and usage overview. |
| Command palette | `Ctrl/Cmd+K` searches documents, agents, skills, experts, teams, workflows, sessions and memories. |
| Bilingual UI | All interface strings live in `web/i18n.js`; toggle Chinese/English in Settings without rebuilding. |

The platform layer is additive: existing routes and tables are untouched, and
`KNOWLENS_PLATFORM=0` restores the pure 0.2.0 behaviour.

## Architecture

```
Browser (vanilla JS + ECharts, no build step)
   │ REST / SSE
FastAPI service (one process, one port)
   ├─ Knowledge: Q&A routing → PageIndex tool loop → citation verification
   ├─ Ingestion: PDF / Office / images / audio → hierarchical tree → index
   ├─ Experience: candidates → review → rules / profiles → digest → injection
   ├─ Platform: agents / skills / experts / teams / workflows / tools / memory
   └─ Storage: SQLite (WAL) + files (index, originals, OCR cache, artifacts)
```

```
knowlens/            Backend package (FastAPI, Q&A, ingestion, evolution, vision, audio)
knowlens/platform/   Agent platform (agents, skills, runtime, tools, workflows, ops)
catalog/             Harvested open-source skill catalog (1,137 entries, metadata only)
web/                 Frontend (index.html / app.js / platform.js / styles / vendor)
vendor/pageindex/    Embedded PageIndex retrieval engine (MIT)
scripts/             Startup, skill harvester, digest injection, release build
design/              Five-round design record and feature catalog
tests/               Model-free unit and API tests
docs/                Architecture, release guide, user guide, operations runbook, screenshots
data/                Runtime data (gitignored)
```

## Quick start

Requirements: Python 3.10+; ffmpeg optional (for audio transcription).

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # fill in model endpoint and key
python run.py                      # open http://127.0.0.1:8633
```

On Windows you can also run `scripts\start.bat`.

### Docker

```bash
cp .env.example .env               # fill in model settings
docker compose up -d --build
# http://127.0.0.1:8633, data persisted in ./data
```

The service binds to `127.0.0.1` by default. For LAN access, set `KNOWLENS_HOST=0.0.0.0` and add authentication and TLS at the reverse proxy.

## Configuration

All configuration is supplied through environment variables or a local `.env` file. No keys are hardcoded.

| Variable | Default | Description |
|---|---|---|
| `LLM_MODEL` | `mimo-v2.6-pro` | Primary chat model (OpenAI-compatible) |
| `LLM_API_KEY` | empty | Primary model key |
| `LLM_BASE_URL` | empty | Primary model endpoint (OpenAI-compatible `/v1`) |
| `FALLBACK_MODEL` / `FALLBACK_API_KEY` / `FALLBACK_BASE_URL` | empty | Optional Anthropic-compatible fallback channel |
| `KNOWLENS_HOST` | `127.0.0.1` | Bind address |
| `KNOWLENS_PORT` | `8633` | Port |
| `KNOWLENS_HOME` | `./data` | Data directory |
| `KNOWLENS_PDF_BACKEND` | auto | Set to `pdfplumber` to force the permissive PDF backend |

## Usage

1. **Create a space** — the isolation boundary for all knowledge.
2. **Create libraries** — retrieval units inside a space; multiple can be queried jointly.
3. **Upload** — multiple files, a whole folder (recursive), or drag and drop. Choose tags and whether to enable image understanding.
4. **Inspect content** — the document drawer offers page-by-page browsing, a structure tree, tag editing, and an image-understanding list (preview, transcription, description, per-image re-OCR).
5. **Ask** — select libraries and tags in the composer. Answers have four sections: conclusion (yes / no / conditional / not covered), evidence with citations, method or improvement (model inference is labelled), and missing material. Expand **Intermediate process** to inspect routing, tool calls, and human-readable raw data.
6. **Experience center** — review candidates with evidence replay, maintain rules, inspect and roll back releases, and view distillation history.
7. **Cockpit** — monitor knowledge health, answer quality, ingestion trends, risks, and model usage.
8. **Ask inside the knowledge space** — open the right-side assistant from a library or document, or select text/number in the document to ask "where does this number come from". Answers include a provenance card; click "open source" to jump to the page and highlight the excerpt. Panel conversations persist by scope.

## Multimodal behavior

| Input | Processing | Citation page |
|---|---|---|
| Standalone image | Vision model transcribes text and describes semantics; stored as a document | Page 1 |
| Scanned / image-only PDF | Detected automatically; each page is rendered and OCR'd | Original PDF page |
| Text PDF with embedded images | Text and image blocks are assembled in reading order (including a two-column heuristic); images are understood individually | Original PDF page |
| Word | Paragraphs, tables, and images extracted in body XML order | Pseudo page |
| PPT | Shapes ordered by slide position; images understood individually | Slide number |
| Audio | ffmpeg + ASR + structured minutes; stored as a document | Pseudo page |

Image-understanding results are written into the body as `[Image understanding · page N · figure M (type)] transcription / description`, so they are searchable and citable. OCR results are cached by image SHA-256; re-indexing does not call the model again. A failed image is marked and shown as "partial image failure" without blocking the rest of the document.

PDF parsing uses **pdfplumber + pypdfium2** by default (permissive licenses). If PyMuPDF is installed, it is used as a faster backend; its AGPL license is the user's responsibility.

## Evolution

- **Sources**: document ingestion (including meeting minutes) and Q&A corrections.
- **Deduplication**: approved/rejected synonymous candidates are silent; a candidate synonymous with an active rule increments the rule's correction count; pending synonyms merge evidence.
- **Human review**: candidates only enter the Q&A prompt after approval; the model never rewrites rules on its own.
- **Release digest**: injected into every Q&A call, versioned, rollback-able, and rejected above 20 KB (the previous version is kept).

## Agent harness

`knowlens/harness/` is a pure-Python, event-sourced agent runtime (no Node, no external CLI):

- Append-only session event log (`harness_sessions / harness_events / harness_approvals / harness_artifacts`), exportable as JSONL.
- Turn → step → streaming model → tool pipeline, with approvals, cancellation, retries and deterministic compaction.
- Tool risk levels (`read / write / external / danger`), high-risk approval, and large outputs spilled to artifacts.
- `/api/harness/*` provides session CRUD, SSE run streaming, event replay, approvals, cancellation and export. The run console lives at `/harness`.

## Local files, Office and desktop

- The `/tasks` **Local files** page grants access to a local folder, with browsing, filename/content search, text editing, versions and a recycle bin.
- Office documents are opened, edited and saved through Windows Office COM, preserving styles and formatting; docx / xlsx / pptx and PDF export are supported.
- Agent tools: `local_grants / local_list / local_read / local_write / office_open / office_edit / office_commit`.
- Desktop:

```bash
pip install -r requirements.txt -r requirements-desktop.txt
python run_desktop.py            # native pywebview window with an embedded server
python run_desktop.py --browser  # Chrome/Edge app window
python scripts/build_desktop.py  # PyInstaller, output dist/KnowLens/KnowLens.exe
makensis installer/knowlens.nsi  # per-user installer, dist/KnowLens-Setup-0.3.0.exe
```

- The window shows a splash immediately, swaps in the workbench when the embedded server answers, hides to the tray on close, focuses the existing window on a second launch, and handles `knowlens://` deep links. Signing and signed update manifests are documented in `docs/release.md`.

- Ship either the NSIS installer or the portable zip (`dist/KnowLens-Portable-0.3.0.zip`); both contain the same app. The installer registers an uninstaller and Start-menu/desktop shortcuts under `%LOCALAPPDATA%\Programs\KnowLens`.
- Signing: set `KNOWLENS_CERT_THUMBPRINT` and run `powershell -File scripts/sign_windows.ps1` (signtool + timestamp). Builds produced here are unsigned because no certificate is installed.
- Measured on Windows 11: cold start 3.4–4.1 s, idle ~110 MB, install dir 255 MB, installer 96.6 MB.
- Update check: set `KNOWLENS_UPDATE_URL` to a manifest `{version,url,sha256,signature}` and `KNOWLENS_UPDATE_PUBKEY` to the base64 Ed25519 public key; `GET /api/desktop/update/check` verifies the signature before offering a download.
- Support bundle: `GET /api/observability/diagnostics/export` returns a zip with version, counters and the desktop log only (no keys or document text).

- First run on desktop asks to initialise a local administrator. The web login page is `/login`; the settings page manages the password and API keys.
- Local file APIs live under `/api/localfiles/*` and Office APIs under `/api/office/*`; every path is confined to a granted folder. Changesets can be committed in full or by index (`{"ops": [0, 2]}` → status `partial`), tracked Word revisions can be accepted/rejected, and files with macros, external links or zip-bomb ratios are rejected.
- Templates: import `.docx` via `/api/office/templates`, then render with `{{placeholder}}` values; PDF merge/split/rotate/delete/OCR live under `/api/pdf/*`.
- Backups: `POST /api/ops/backup` stores a consistent SQLite snapshot with a SHA-256 manifest; restore offline with `python -m knowlens.ops.backup restore <zip>` (keeps `kb.db.pre-restore`).
- PostgreSQL identity store (optional): set `KNOWLENS_PG_HOST/KNOWLENS_PG_PORT/KNOWLENS_PG_DB/KNOWLENS_PG_USER/KNOWLENS_PG_PASSWORD/KNOWLENS_PG_SCHEMA`; users, tenants, memberships and sessions are mirrored to PG, session validation can fall back to PG on another node, and `/readyz` reports `postgres`. Local grants carry `tenant_id`, so folder access is isolated per tenant.
- Delivery SOP (LoopForge-inspired): the **交付** page starts a flow with agent/script/approval/deliver stages, shows the stage timeline, artifacts and a decision bar (通过 / 补充重跑 / 退回上游); runs are stored in `pf_runs`/`pf_run_steps` and packaged as `delivery.zip`. Two templates are seeded: code fix and document delivery.
- HA: PG advisory-lock leader election, snapshot push on the leader, read replicas that restore snapshots and forward writes to `KNOWLENS_HA_LEADER_URL`; `/api/ops/ha/*` exposes status/promote/demote/restore. This is active-passive, not multi-writer.
- Model gateway: `/api/gateway/providers|models|usage` with OpenAI/Anthropic-compatible providers, tenant credentials and cost tracking; the model menu uses it.
- Terminal page: allow-listed test/build commands and Git inside a granted folder; no shell metacharacters or dependency installs, and agent calls require approval. Metrics: `/api/observability/metrics`; per-task traces: `/api/observability/traces/{session_id}` (events, tools, approvals, model usage).

## Data and security

- No telemetry by default; data stays in the local data directory.
- TOTP MFA is available from Settings; login accepts a 6-digit code once enabled.
- Outbound DLP is opt-in: `KNOWLENS_DLP=on` (with `KNOWLENS_DLP_MODE=redact|block`) masks ID cards, phone numbers and bank cards before external model calls. Daily token budgets are set per tenant in Settings or via `/api/gateway/budget`.
- `python scripts/build_sbom.py` writes a CycloneDX SBOM to `dist/`.
- Skills are the extension point: install from the catalog, create in-app, import a GitHub `SKILL.md`, or upload a zip package from the Skills page. Prompt skills are auto-matched into the task prompt; http/mcp/script skills run through the approval-gated `skill_run` tool, and `mcp_stdio` skills launch a local MCP server over JSON-RPC (allow-listed interpreter, no shell). See [docs/skills.zh-CN.md](docs/skills.zh-CN.md) for the package format and the four kinds.
- Uploaded content and questions are sent to the model endpoint you configure. Follow your organization's data-compliance rules.
- Keys are read only from environment variables / `.env` and never committed.
- Backup: stop the service and copy the entire data directory.
- Vulnerability reports: use GitHub Security Advisories; see [SECURITY.md](SECURITY.md).

## API overview

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/status` | Service and model status |
| GET | `/api/dashboard?space_id=` | Cockpit aggregates |
| GET/POST | `/api/spaces` | Spaces |
| GET/POST | `/api/spaces/{id}/libraries` | Libraries |
| POST | `/api/documents/upload` | Upload (files / folder, `vision=1/0`) |
| GET | `/api/documents/{id}/pages/{n}` | Page text |
| GET | `/api/documents/{id}/images` | Image-understanding records |
| POST | `/api/qa/stream` | Q&A (SSE) |
| POST | `/api/feedback` | Accept / correct an answer |
| GET/POST | `/api/candidates/...` | Candidate review and evidence |
| GET/POST | `/api/spaces/{id}/digest` | Release digest |
| POST | `/api/harness/sessions` | Create a harness session |
| POST | `/api/harness/sessions/{id}/run` | Run a turn (SSE event stream) |
| GET | `/api/harness/sessions/{id}/events` | Replay the event log |
| POST | `/api/harness/sessions/{id}/resume` | Resume from the last complete step |
| POST | `/api/harness/sessions/{id}/fork` | Branch the session history |
| POST | `/api/harness/approvals/{id}` | Approve or reject a tool call |
| POST | `/api/harness/questions/{id}` | Answer an `ask_user` question |
| GET/POST | `/api/orchestrator/tickets` | Task board and create task |
| POST | `/api/orchestrator/tickets/{id}/{action}` | accept / retry / stop / reply |
| GET/POST | `/api/orchestrator/triggers` | Recurring automation |
| POST | `/api/orchestrator/hooks/{token}` | Inbound webhook trigger |
| GET/POST | `/api/orchestrator/connectors` | Outbound connectors and document sources |
| POST | `/api/orchestrator/connectors/{id}/sync` | Sync Tencent Docs / ima / Lexiang documents |
| GET/POST | `/api/orchestrator/projects` | Projects, members, roles and activity |
| GET/POST | `/api/orchestrator/remote/channels` | Remote assistant channels |
| POST | `/api/orchestrator/remote/hooks/{token}` | Inbound IM webhook |
| GET | `/api/harness/sessions/{id}/changes` | Line-level file diffs |
| GET/POST | `/api/harness/workspaces` | Workspace selection and import |
| GET/POST | `/api/platform/agents` | Agent CRUD, publish, versions, run (SSE) |
| GET | `/api/platform/skills/catalog` | Search the 1,137-skill open catalog |
| POST | `/api/platform/skills/install` | Install a catalog skill |
| GET/POST | `/api/platform/experts`, `/teams` | Experts and teams, run (SSE) |
| GET/POST | `/api/platform/workflows` | Typed DAGs, validate, run (SSE) |
| GET | `/api/platform/runs/{id}` | Run trace, steps and artifacts |
| GET/POST | `/api/platform/schedules` | Cron automation |
| GET | `/api/platform/search?q=` | Cross-kind search for the command palette |
| GET | `/api/platform/overview` | Platform metrics and 14-day trend |

## Development and tests

```bash
python -m compileall -q knowlens scripts tests
python -m unittest discover -s tests -v     # 58 tests: core, platform API, units
node --check web/app.js
node --check web/platform.js
node --check web/i18n.js
```

CI runs these checks on GitHub Actions without calling a real model.

## Release rules

- The repository contains only source code, frontend, vendored dependencies, scripts, tests, and documentation.
- **Never commit**: `data/`, `.env`, `_probe/`, logs, caches, `.exe`, or any other build artifacts.
- The release archive is produced by `python scripts/build_release.py` (`dist/knowlens-<version>.zip`). The build rejects `.exe` files and scans for leaked keys.
- `.github/workflows/release.yml` builds and attaches the archive when a `v*` tag is pushed. Binaries and deployment packages live in GitHub Releases, never in git history.

## Roadmap

- Hybrid lexical / vector recall for very large libraries
- Space export and import
- Vector recall for the skill marketplace
- Human correction of image-understanding results written back to the index
- More cockpit metrics and alerts
- Deferred: SSO/JWT, PostgreSQL, Milvus, drag-and-drop workflow canvas

Release notes: [`docs/release-notes-0.3.0.md`](docs/release-notes-0.3.0.md).

User guide (Chinese): [`docs/user-guide.zh-CN.md`](docs/user-guide.zh-CN.md) — task-oriented walkthrough of every workspace.

Operations runbook: [`docs/platform-operations.md`](docs/platform-operations.md) — start/stop, model channels, backup, RBAC, skills, MCP, scheduling, troubleshooting.

## License and third parties

This project is licensed under the [MIT License](LICENSE).

- PageIndex: MIT (vendored under `vendor/pageindex/`, license included)
- ECharts: Apache-2.0 (`web/vendor/echarts.min.js`)
- marked: MIT (`web/vendor/marked.min.js`)
- pdfplumber: MIT; pypdfium2: Apache-2.0 / BSD-3-Clause; PDFium third-party notices ship with the dependency
- PyMuPDF: AGPL-3.0 or commercial; **not installed by default** — evaluate its license before enabling it
- python-docx / python-pptx / openpyxl / FastAPI / LiteLLM follow their own licenses