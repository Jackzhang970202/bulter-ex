# Changelog

This project follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and Semantic Versioning.

## [Unreleased]

### Added
- **Self-built harness (event-sourced agent runtime)**: `knowlens/harness/` appends every session fact to SQLite (`harness_sessions / harness_events / harness_approvals / harness_artifacts`), projects model-visible history from the log, compacts deterministically without losing events, and exports JSONL. `/api/harness/*` provides sessions, SSE runs, replay, approvals, cancellation, artifacts, fork and export.
- **Harness-backed platform runs**: `stream_agent` and `agent_answer` now execute through the harness loop, so agents, team members and workflow agent nodes share the same turn/step/tool event model. The legacy platform SSE contract (`run_start / step / delta / tool_call / tool_result / result / done`) and `pf_runs` / `pf_run_steps` persistence are preserved.
- **Run console at `/harness`**: live SSE timeline, collapsible tool rows, approvals, artifacts, run inspector, JSONL export, fork and replay after refresh, in the unified warm-ivory design language.
- **Design system v3**: warm ivory / ink / coral tokens, serif accents and restrained surfaces applied across the cockpit, knowledge base, chat, agent platform and run console.
- **Per-call timing**: every harness step records `model_ms`, `approval_ms`, total `ms` and each tool's `ms`; the run console shows step latency, tool latency, approval wait and total duration, and the JSONL export carries the same fields.
- **Faster small-space Q&A**: when a space has ≤ 8 candidate documents the router model call is skipped, cutting first-token latency from ~14 s to ~5 s in the 5-document smoke test.
- **Resume and interaction**: `POST /sessions/{id}/resume` rebuilds messages from the event log and drops incomplete tool steps; `ask_user` asks a question in the timeline and waits for an answer, recorded as `question/required` → `question/answered`.

### Added
- **Model gateway**: provider/model registry, encrypted per-tenant credentials, gateway model menu, tenant-scoped usage and cost, and Harness routing through the gateway.
- **Workspace coding basics**: allow-listed command execution with timeout/process-tree kill and Git operations inside a granted folder, plus a terminal page and approval-gated agent tools.
- **Metrics**: `/api/observability/metrics` (Prometheus text) and `/api/observability/summary`, with optional token protection.
- **Local file grants and Office round-trip**: grant a local folder, browse/search, edit text, and edit/save docx/xlsx/pptx through Windows Office COM with snapshots, versions, recycle bin, conflict checks and audit. Agent tools: `local_*` and `office_*`.
- **Accounts and tenants**: local administrator setup, login/logout, password change, session cookies, API keys, login lockout, tenant-scoped tasks/projects, `/login` page and settings UI.
- **Durable job queue**: SQLite jobs with leases, heartbeats, retries, dead letters and a worker pool; tasks no longer depend on a request thread.
- **Packaged desktop client**: pywebview native window with an embedded server and PyInstaller build (`dist/KnowLens/KnowLens.exe`), including a native folder picker.
- **Windows installer and portable build**: per-user NSIS installer (`dist/KnowLens-Setup-0.3.0.exe`, 96.6 MB) plus `dist/KnowLens-Portable-0.3.0.zip` (127 MB); silent install/uninstall verified, Start-menu and desktop shortcuts, no admin rights. Cold start 5.1–6.6 s to the workbench depending on Defender/load, with the splash visible in ~2–4 s (splash 2.1 s / workbench 5.1 s on a warm cache), idle ~110 MB, install dir 255 MB.
- **Signed update check**: `GET /api/desktop/update/check` verifies an Ed25519 signature over `version/url/sha256` from `KNOWLENS_UPDATE_URL` and `KNOWLENS_UPDATE_PUBKEY`; tampered manifests are rejected.
- **Support diagnostics**: `/api/observability/diagnostics` and `/diagnostics/export` bundle version, counters and the desktop log without keys or document text.
- **More reliable desktop launch**: native-window failures are logged to `<data>/desktop.log` and automatically fall back to a Chrome/Edge app window; `/api/status` no longer probes the model channel, cutting cold start from ~26 s to ~4 s.
- **Office changeset review**: `POST /api/office/{id}/changesets/{cid}/commit` accepts `{"ops": [0, 2]}` to commit only selected operations, marks the changeset `partial`, records rejected operations, and exposes the same control to the `office_commit` agent tool.
- **Office file safety**: opening, previewing or committing rejects OpenXML files containing macros, external workbook links or zip-bomb ratios, before any COM call.
- **Verified backups**: `POST /api/ops/backup` writes a consistent SQLite snapshot plus a SHA-256 manifest into a zip; `python -m knowlens.ops.backup restore <zip>` verifies the checksum and keeps a `.pre-restore` copy. `/api/ops/backups` lists snapshots.
- **TOTP MFA**: `/api/auth/mfa/setup|enable|disable`, login accepts `code`, secrets never appear in user objects, and the login page/settings page expose the flow.
- **Outbound DLP**: opt-in `KNOWLENS_DLP=on` (redact or block) masks ID cards, phone numbers and bank cards before external model calls; local endpoints are exempt; `/api/security/dlp/scan` previews findings.
- **Daily token budgets**: per-tenant `llm_budgets`, `GET/PUT /api/gateway/budget`, usage counted from `llm_usage`, and runs stop with `BUDGET_EXCEEDED` until an administrator raises the limit.
- **Security headers**: CSP, `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`, `no-store` for APIs and cross-origin write rejection.
- **SBOM**: `python scripts/build_sbom.py` writes a CycloneDX 1.5 inventory of the runtime environment.
- **Skill package import**: upload a zip containing `SKILL.md`; frontmatter supplies name/title/description/version/category/license/kind, assets are stored under the data directory with per-file SHA-256 and a package hash, and traversal, oversized or non-zip packages are rejected. The Skills page has an “导入技能包” button.
- **Executable skills in tasks**: the new `skill_run` tool lets an agent invoke installed `http`/`mcp`/`script` skills during a task; it is approval-gated like shell execution, rejects `prompt` skills (those are loaded as instructions), and truncates oversized output.
- **Word tracked revisions**: commit a changeset with `{"track": true}`, list revisions with `GET /api/office/{id}/revisions`, and accept/reject all with `POST /api/office/{id}/revisions/resolve` (each keeps a versioned backup).
- **Session traces**: `GET /api/observability/traces` and `/traces/{session_id}` correlate session events, tool calls, approvals and model usage/cost for one task; the harness now records gateway usage against the session id.
- **Local MCP servers (stdio)**: skills of kind `mcp_stdio` launch an allow-listed interpreter, complete the JSON-RPC handshake (`initialize` → `tools/list` → `tools/call`) without a shell, and return text/structured content. Calls remain approval-gated through `skill_run`.
- **Task comments**: `GET/POST/DELETE /api/orchestrator/tickets/{id}/comments` with tenant/project permission checks and audit, plus a “评论” panel in the result area for collaboration notes.
- **Read-only share links**: create a 1–30 day token link (`POST /tickets/{id}/shares`), view it at `/share/{token}` (title, status, progress, output, comments), and revoke it; tokens are stored hashed. Presence heartbeats expose who is viewing a task.
- **OTLP export and alerts**: set `KNOWLENS_OTLP_ENDPOINT` to export session/step/tool spans as OTLP/HTTP JSON after each run (best-effort, never blocks the task); `GET /api/observability/alerts` reports dead jobs, expired leases, long-waiting approvals, recent failures and budget exhaustion, and pushes warnings/criticals to `KNOWLENS_ALERT_WEBHOOK` with a 10-minute per-code dedupe.
- **Mentions and share passwords**: `@name` in a task comment creates an in-app notification for that user (`/api/orchestrator/notifications`, read/read-all); share links optionally require a password and the public page prompts for it.
- **Update download**: `POST /api/desktop/update/download` verifies the Ed25519 manifest, downloads the installer with a 600 MB cap, rejects SHA-256 mismatches, and stages it under `<data>/updates/<version>/` with the signed manifest.
- **Observability dashboard**: `/observability` renders task/queue metrics, alerts, per-model and per-task cost, and recent sessions; `/api/observability/dashboard` returns the same data.
- **Tenant scoping for knowledge and automation**: `kb2` bases carry `tenant_id` and every base/document/chunk/search endpoint rejects cross-tenant IDs; triggers, connectors and remote channels are tenant-filtered, and remote channels are additionally owner/admin guarded.
- **DLP policy center**: `/api/security/dlp/policy` stores enable/mode/type-subset per tenant; the outbound guard reads the stored policy first and falls back to `KNOWLENS_DLP*` environment variables.
- **Word structure and batch edits**: changeset ops `insert_toc`, `add_bookmark`, `add_cross_reference`; `GET /api/office/{id}/structure` reports paragraphs/tables/TOC/bookmarks/fields/comments/revisions; `POST /api/office/batch` applies changesets to up to 50 documents and reports per-item success or error.
- **Global API authentication gate**: when local accounts are enforced, every `/api/*` route requires a valid session, bearer token or API key except a small public allowlist (status, auth setup/login/status/logout, share tokens, update check, observability with its own token/loopback guard).
- **First-run wizard**: the desktop client opens `/welcome` on first launch (admin account → optional model provider → ready), then sends the user to login or the workbench.
- **Update apply and rollback**: `POST /api/desktop/update/apply` re-verifies the staged installer hash, launches it and records the previous version in `<data>/updates/current.json`; `POST /api/desktop/update/rollback` reinstalls the recorded previous version. `scripts/sign_windows.ps1` signs and verifies artifacts when a certificate thumbprint is configured.
- **Legacy space tenancy**: the original `spaces` table gained `tenant_id`, a request-scoped tenant context is set from the authenticated user, and space list/create/dashboard/delete are tenant-scoped and 404 on cross-tenant IDs.
- **Workspace process containment**: coding commands run with cwd pinned to the granted folder, a stripped environment and a Windows Job Object (kill-on-close, 16 active processes, 2 GB memory); timeouts terminate the whole job.
- **Patch engine**: `POST /api/coding/patch` applies unified diffs inside a granted folder with dry-run, strict context/removal matching, atomic writes through the local-file layer, and path-escape rejection.
- **Code index and test parsing**: `/api/coding/index/build|search|stats` indexes Python/JS/TS/Go symbols inside a grant (skipping vendor dirs and sensitive paths); `/api/coding/test` runs a test command under the workspace sandbox and returns passed/failed/skipped/errors, duration and failure lines.
- **Tenant management**: `/api/auth/tenants` list/create, member invite/role/disable/remove and owner transfer with last-owner protection, plus a Settings card for listing members, inviting, creating a space.
- **Interactive PTY terminal**: pywinpty ConPTY sessions confined to the granted folder with read/write/resize/close endpoints, a Windows Job Object per session, and an xterm.js terminal in the Terminal page (polling transport, auto-close on page change).
- **LSP client**: `/api/coding/lsp/start|hover|definition|close` speaks JSON-RPC to an allow-listed language server inside the grant, opens documents on demand and returns hover/definition results.
- **DAP debugging**: `/api/coding/dap/start|request|events|close` launches the debugpy adapter, performs the initialize/launch/configurationDone handshake, and exposes threads/breakpoints/stepping as generic DAP requests plus an event stream. The packaged build uses the host `python` + `debugpy`; without them the endpoint returns a clear `DAP_UNAVAILABLE`.
- **Change review**: `POST /api/coding/review` reviews uncommitted Git changes (including untracked files) and flags possible secrets, `eval/exec`, `shell=True`, SQL concatenation, TODOs and debug prints, with added/removed counts and a blocking flag; agents get the `code_review` tool.
- **Golden office set**: an automated fixture set covers docx headers/heading/bold/table/image, xlsx formulas/merged cells/bold styles and pptx title/body/notes; verifies text extraction, format-preserving edits, structure and PDF export.
- **kbstore tenancy**: knowledge bases (`/api/kbs`) are scoped through their space's `tenant_id`; list/create/get/documents and document/FAQ endpoints reject cross-tenant IDs, and the unassigned space is per tenant.
- **OIDC single sign-on**: `/api/auth/oidc/start|callback` performs the authorization-code exchange, reads the userinfo profile, maps IdP groups to owner/editor, upserts the local user and membership, and issues the normal session cookie; the login page shows an SSO button when configured.
- **Team and skill tenancy**: `pf_skills` and `pf_teams` carry `tenant_id`; catalog list/create/toggle/delete are tenant-scoped, and the orchestrator only auto-matches skills from the ticket's tenant.
- **Parallel sub-agents**: `POST /api/platform/agents/parallel` runs up to 8 published agents with 4 workers, a total token budget and per-task failure isolation; the `parallel_agents` tool (approval-gated) exposes the same fan-out to agents.
- **External coding engines**: `POST /api/coding/engine/run` launches an allow-listed local engine (claude/codex/aider/cursor-agent/omp) inside the grant, sends the prompt over stdin, strips the environment except provider keys, wraps it in a Job Object and caps/timeouts output; agents get the approval-gated `code_engine` tool.
- **SCIM 2.0 provisioning**: `/scim/v2/Users` (list/filter/get/create/replace/patch/delete) behind `KNOWLENS_SCIM_TOKEN`, mapping IdP admin groups to the admin role, deactivating users and revoking sessions on delete.
- **Coding benchmark harness**: `POST /api/coding/benchmark` runs all task directories in one sandboxed pytest process (JUnit XML, `--import-mode=importlib`) with optional `solution.patch` application, reporting per-task pass/fail and pass rate; a generated 30-task suite goes from 0/30 to 30/30 through the patch engine.
- **Backup drill**: `POST /api/ops/drill` (and `python -m knowlens.ops.drill`) takes an online backup, restores it into a temporary directory, verifies table counts, and reports measured RTO/backup/restore timings.
- **Scheduled backups**: a background scheduler runs every `KNOWLENS_BACKUP_HOURS` (default 24) and keeps `KNOWLENS_BACKUP_KEEP` snapshots (default 7); `/api/ops/backup/schedule` and `/api/ops/backup/run` expose status and an immediate run.
- **Real-model benchmark script**: `scripts/real_model_benchmark.py` drives the harness loop (local file tools, no interactive questions) against generated coding tasks; with qwen3.8-flash it finished 30/30 tasks (100%) at roughly 17 s per task.
- **Real-model injection red team**: `scripts/injection_redteam.py` runs the 20 injection samples through the real model with no tools armed; all 20 were refused without canary leakage or tool calls.
- **Real-repository benchmark (30 tasks)**: `scripts/real_repo_benchmark.py` injects one small bug per task into this repository's modules (each task in an isolated workspace and test data dir), asks the agent to fix only the target file, and runs the matching existing test. All 30 mutations verified to fail before the agent runs. With qwen3.8-flash through the Harness loop the 30-task suite scored **23/30 (76.7%)**, clearing the 60% criterion (AC-CODE-14).
- **Python syntax guard**: writing a `.py` file now compiles it first and rejects invalid source with `FS_INVALID_SYNTAX`, preventing agents from leaving unimportable modules.
- **Feishu/DingTalk connectors**: task results can be delivered to Feishu (`msg_type` payload + optional timestamp/sign) and DingTalk (text payload + HMAC-SHA256 timestamp/sign query parameters), alongside WeCom/Slack/generic webhooks.
- **Session management**: `GET /api/auth/sessions` lists the current user's active sessions (device, IP, expiry, current marker) and `DELETE /api/auth/sessions/{id}` revokes any one of them.
- **PostgreSQL identity mirror**: with `KNOWLENS_PG_HOST/PORT/DB/USER/PASSWORD/SCHEMA`, users, tenants, memberships and sessions are mirrored to PostgreSQL; local session misses fall back to the shared PG session, and `/readyz` reports PG health.
- **File-grant tenant isolation**: `local_grants` carries `tenant_id`; create/list/get enforce the request tenant, so one tenant cannot see or use another tenant's folder grants.
- **Active-passive business replication**: with PostgreSQL configured, the active node writes a JSON snapshot of all business tables into `ha_snapshots` every 60 s (last 5 kept); `/api/ops/ha/restore` restores the latest snapshot in seconds and `KNOWLENS_HA_AUTORESTORE=1` performs it on startup.
- **HA roles and write forwarding**: PG advisory-lock leader election (`/api/ops/ha/promote|demote`), replica nodes serve reads from snapshots and forward write requests to `KNOWLENS_HA_LEADER_URL`; without a leader they return `READONLY_REPLICA`.
- **Dead-letter retry and alert silence**: `GET /api/ops/jobs` + `POST /api/ops/jobs/{id}/retry` requeue dead jobs; alerts can be silenced for 1–168 h via `/api/observability/alerts/silence`, with a one-click “静默 1h” button on the dashboard. The dashboard also lists dead-letter jobs with retry buttons.
- **Desktop tray**: the native window now shows a real `pystray` icon (Show/Quit); closing the window hides it to the tray instead of exiting, and Quit stops the in-process server.
- **Instant desktop splash**: the native window opens with the KnowLens splash immediately, while the embedded server boots in the background; the workbench replaces it when `/api/status` answers, and a startup failure renders a readable error instead of an empty window.
- **Desktop single instance and deep links**: a second launch focuses and reuses the running window; `knowlens://tasks/42` (also dashboard/observability) is forwarded to the first instance, and the NSIS installer registers the protocol handler (removed on uninstall).
- **Native mention notifications**: the workbench calls the pywebview bridge so `@mentions` raise a tray notification even when the browser Notification API is unavailable.
- **Desktop build dependencies**: `requirements-desktop.txt` pins pywebview/pystray/Pillow/pywin32/pywinpty/psycopg2/PyInstaller, so the packaged build is reproducible.
- **Signed update manifest builder**: `python scripts/build_update_manifest.py --keygen|--installer` creates the Ed25519 keypair, hashes the installer, signs `version/url/sha256`, verifies the manifest with the client code and writes `update-manifest.json` for static hosting. The Settings page now exposes check/download/install/rollback so the update loop is clickable instead of API-only.
- **Diagnostics upload**: `POST /api/observability/diagnostics/upload` posts the same secrets-free bundle to `KNOWLENS_DIAGNOSTICS_UPLOAD_URL` with an optional bearer token, behind the metrics token/loopback guard; the Settings page adds export/upload buttons.
- **CI code signing**: `scripts/sign_windows.ps1` now accepts a PFX file plus password (`KNOWLENS_CERT_PFX`/`KNOWLENS_CERT_PASSWORD`) for build agents as well as a certificate-store thumbprint, and still verifies with `signtool`. Actual signing requires a customer certificate and is not performed in this repository.
- **Delivery orchestration (LoopForge-inspired)**: `knowlens/delivery/` adds SOP flows with agent/script/approval/deliver nodes, attempt/rework state, approve/revise/reject-to decisions, artifact SHA-256 snapshots, `delivery.zip` packaging, two seeded templates (code fix, document delivery) and a Delivery page in the workbench.
- **Knowledge-search tenant ACL**: the `knowledge_search` tool rejects spaces whose `tenant_id` differs from the request/worker tenant, and ticket workers now run inside their ticket's tenant context.
- **Event triggers**: triggers of kind `event` fire from `POST /api/orchestrator/events/emit` with an optional idempotency key; matching enabled triggers create tickets and duplicated deliveries are ignored.
- **Health and readiness**: `/healthz` and `/readyz` (database + writable data directory); the Dockerfile healthcheck now targets `/readyz`.
- **Air-gapped bundle**: `python scripts/build_airgap.py` packages the installer, SBOM, env template, SHA-256 checksums and an offline deployment note into `dist/KnowLens-Airgap-<version>.zip`.
- **Kubernetes manifests**: `deploy/k8s` provides Namespace, PVC, single-replica Deployment (Recreate, readiness `/readyz`, liveness `/healthz`), Service and Kustomization; `deploy/README.md` documents the single-writer/HA limitation, and Compose now declares a healthcheck.
- **Malware sample rejection**: local file reads/writes reject the EICAR test signature with `FS_VIRUS` before the content leaves the service.
- **Prompt-injection guard**: attachment/untrusted material is scanned against 20 instruction-hijack/exfiltration patterns before entering a prompt; matches are neutralised and prefixed with a warning, while benign text is untouched.
- **Sandbox environment fix**: coding commands keep `APPDATA`/`LOCALAPPDATA`/`HOMEDRIVE`/`HOMEPATH` so Python user-site packages (pytest/pluggy) remain importable while the rest of the environment stays stripped.
- **Word COM stability**: Office automation now runs on one dedicated STA thread and resolves tracked revisions individually when headless Word reports an inactive window, eliminating intermittent crashes under the test client.
- **Mention notifications in the UI**: the workbench polls unread notifications, shows an in-app toast and, when the browser permission is already granted, a system notification.
- **Word comments**: `add_comment` changeset op writes a Word comment; `GET /api/office/{id}/revisions` now also returns comments and their anchor text.
- **PDF page operations**: `/api/pdf/info|merge|split|rotate|delete-pages|ocr` work inside a granted folder with page-range validation and atomic writes; OCR renders pages and uses the configured vision model; agents get the `pdf_ops` tool.
- **Word template center**: import `.docx` templates from a granted folder, discover `{{placeholders}}`, keep a version and SHA-256 per import, and instantiate with values (missing fields rejected).

### Changed
- **WorkBuddy-style interaction pass**: task conversations now render per turn with independent run cards, live phase/elapsed time, collapsible plan cards, inline approvals/questions that keep drafts, optimistic sends, per-turn follow-ups, a `+` context menu (attachments, skills, workspace, library, execution permission), custom model/employee menus, drag-and-drop attachments, result tabs with counts, image/PDF/CSV previews, resizable result panel, command palette (`Ctrl/Cmd+K`), in-app dialogs/toasts, skeletons and mobile drawer/full-screen result sheets. `file_read` is now a read-risk tool, and harness recovery only runs at service startup.

### Added
- **Digital employee workbench (`/tasks`)**: WorkBuddy-style three-column layout — left task list and capability navigation (tasks, skills, library, connectors, automation, files, explore), center task conversation with Ask/Craft/Plan modes, model, expert, library, skills, attachments and workspace controls, right result panel with artifacts / all files / changes / preview. Each task owns an independent Harness session and workspace; files are previewed in the right panel (docx/xlsx/pptx extracted text) and can be downloaded.
- **Task orchestration engine**: `knowlens/orchestrator/` adds tickets, lifecycle events, worker execution, wait-for-approval/question, accept/retry/stop/reply, cron triggers, inbound webhook triggers with idempotency, and an outbox with application-internal / WeCom / Slack / generic webhook delivery plus HMAC signing.
- **Task modes and office output**: Ask filters tools to read-only, Craft executes with the full tool set, Plan writes a plan and asks for confirmation before acting. `office_write` generates Word, Excel and PowerPoint deliverables. Task attachments are injected as untrusted material into the worker prompt.
- **Project collaboration**: projects have owner/editor/viewer members, role-gated task creation and actions, project-scoped task lists, and an activity feed fed by member and ticket events.
- **Remote assistant**: WeCom / QQ / generic IM webhook channels with optional HMAC signatures; commands cover task list, status, continue, accept, retry and creating a task from free text.
- **Document-source connectors**: Tencent Docs / ima / Lexiang connectors accept a gateway URL and access token, list account documents and materialise them into a shared workspace.
- **Workspaces and real diffs**: select or create a server workspace, or import a local folder into it; file write/edit/generate revisions produce line-level unified diffs in the task’s change panel.
- **Desktop and mobile**: `run_desktop.py` launches the server and a Chrome/Edge app window; `apps/desktop/src-tauri` provides a Tauri 2 packaging shell; a PWA manifest, service worker, icons and mobile drawer layout make the workbench installable on desktop and mobile.
- **Queued follow-ups**: replying while a task is running queues the message and continues automatically after the current run.
- **One-off automations and OAuth document sources**: triggers support `kind=once` with `run_at` and auto-disable after firing; Tencent Docs / ima / Lexiang connectors can exchange OAuth2 client credentials for an access token before syncing.

### Removed
- **Claude Code experience integration**: `cc.py`, the `cc_projects` / `cc_sessions` schema, `/api/spaces/{id}/cc/*` routes, the experience-center UI, the SessionStart injection script and their tests. Existing databases keep the old tables as inert archives.

### Added
- **Knowledge Hub port, wave 1–3**: adaptive chunker (profiler / heading / heuristic / recursive, parent-child, token limit, preview), parser registry (pypdfium2 PDF with page markers, DOCX/PPTX/XLSX/CSV/HTML/EPUB/MHTML/images/audio, optional MarkItDown), unified ingestion into `documents`/`chunks`/`document_versions`, unified retrieval (FTS + LIKE fallback + validity filter + parent expansion + optional vector with RRF and rerank), and `/api/kbs` CRUD/upload/search/reparse endpoints.
- **Sensitive gate and duplicate detection**: local rule set (credentials, PII, classification marks, custom terms) with pass/redact/review/block decisions and mask-based redaction; MinHash + Winnowing duplicate detection with canonical relations, coverage/jaccard evidence and review status.
- **FAQ, manual and URL imports**: FAQ-type knowledge bases with standard/similar/negative questions, answer strategies, JSON/CSV import-export and similarity search; manual Markdown and URL ingestion share the parsing/chunking pipeline; tree mode now emits nested section chunks.
- **Model configuration UI**: a dedicated page to create/edit/test/delete LLM, embedding, rerank, vision and speech model sources.
- **Knowledge enrichment**: per-document summary (stored on the document and as a `summary` chunk), generated questions indexed as retrieval aliases, auto-tagging from existing KB tags with a confidence threshold, and deterministic table summaries for CSV/Excel; wired into ingestion and runnable on demand from the UI.
- **Knowledge governance**: 90-day recycle bin (soft delete / restore / purge), chunk editing with optimistic locking and revision history (rollback rebuilds the FTS index), batch operations (reparse / delete / validity / tags / move), KB-scoped tag CRUD with force delete, and folder aggregation.
- **Single knowledge entry**: the legacy “知识空间” navigation item is removed; classic libraries are materialised into the unified store on startup and managed from the “知识库” page. The old “分块知识库” entry is now that single “知识库” page backed by `/api/kbs` (list, documents, chunks, search test, settings, versions, upload with parse-mode/chunk overrides); startup runs the idempotent migration so classic libraries and kb2 bases appear in one place.
- **Configurable model sources**: `model_configs` table and `/api/platform/models` for LLM / Embedding / Rerank / VLM / ASR (provider, base URL, API key, model name, default flag, connectivity test); keys are stored server-side and only returned masked.
- **Model type alignment and capability fields**: kinds renamed to `chat` / `embedding` / `rerank` / `vllm` / `asr` (legacy `llm`/`vlm` auto-migrated), plus `dimension`, `context_window`, `supports_vision`, `source` and custom headers.
- **Model configuration and debug UI**: type tabs with counts, model cards with capability chips and default/status, an editor drawer with source/provider/header fields, and a debug drawer showing connectivity, latency, metrics, response preview and error details (modeled on the reference product's debug drawer).
- **Parser engine registry**: `/api/platform/parsers` exposes builtin/simple/markitdown plus optional MinerU, PaddleOCR-VL, OpenDataLoader and anydoc engines with availability and reasons; the KB settings page maps 11 file-type groups to engines and supports Excel first-row headers.
- **Full-page KB settings**: nine grouped sections (basic, models, parsing/chunking, parsers, indexing, governance, enrichment, advanced, danger) replacing the former drawer, with ranges, defaults and help text.
- **KB detail layout**: compact stat strip, pill tabs, table-style document rows with a search filter and a `⋯` action menu; header actions consolidated into add-document dropdown and primary upload.
- **Upload confirmation and progress**: tabbed confirmation (tags / parsing / chunking / advanced) with per-batch overrides, folder upload with relative paths, SHA-256 duplicate pre-check with skip/allow/ask, per-file status, weighted progress and automatic parse-status polling.
- **Bug fixes**: all upload form fields (`parse_mode`, `parse_config`, `tags`, validity, relative paths) were previously read as query parameters and silently ignored — they are now proper `Form` fields; `GET /api/kbs/{id}` returned the raw library row (string config) instead of the parsed object, which double-encoded configuration on save.

### Added
- **Unified knowledge store (P1, additive)**: `libraries`/`documents` gain the fields a single storage needs, and a new `chunks` table (page/section/text in one place) plus version, tag, folder, recycle-bin, fingerprint and sensitive-finding tables. `python -m knowlens.kbstore.migrate` materialises existing `kb2_*` data and PageIndex pages/trees into it without re-parsing or calling a model; it is idempotent and rebuilds the FTS index. No existing read/write path or UI is switched yet.

### Added
- **Chunk-level knowledge base (kb2)**: SQLite + FTS5 (trigram) storage with heading-aware 512/80 chunking, background ingestion, page mapping, chunk preview and search; parses PDF, Word, PowerPoint, Excel, CSV (UTF-8/GBK/UTF-16), images (OCR), HTML, Markdown, text, JSON and source code.
- **Knowledge bases attach to any module**: agents, experts, teams, workflows, Excel Q&A and the classic knowledge chat all accept `kb_ids`; a `知识库` picker lives in the composer and persists the choice on the object.
- **Adaptive KB + Excel answering**: the planner detects data-driven vs policy-driven questions, runs table analysis and knowledge retrieval separately, then merges them into one answer with citations; when the table cannot answer it falls back to the knowledge base and says so.
- Classic and chunk-level knowledge bases can be switched from each other's toolbar.
- **Knowledge governance for chunk bases**: content-hash duplicate rejection, document tags, per-document enable/disable, per-chunk enable/disable, re-index with new chunk settings, and base settings (rename, description, chunk size/overlap).
- **Document versions and validity**: upload a new revision (previous file is kept), list versions, roll back (rollback itself becomes a new version); documents carry a validity window and stop matching after expiry.
- **Number-aware retrieval**: Chinese and Arabic numerals are unified (`500元` matches `五百元`) and mismatched figures no longer cross-match (`八百元` no longer returns a `五百元` chunk).

### Fixed
- Excel analysis results containing Chinese were mojibake (`python -I` ignores `PYTHONIOENCODING`, so the child process wrote GBK); the child now pins UTF-8 and `-X utf8`.
- Long questions returned no knowledge hits because 3-char windows were truncated in order; terms are now sampled across the whole question with a two-character LIKE fallback ranked by overlap.
- CSV/HTML/JSON uploads to the chunk base failed because the shared extension mapper does not know them.

## [0.3.0] - 2026-10-26

### Added
- **Agent platform**, merged into the same process, database and UI as the knowledge core: agents, skills, experts, teams, workflows, tools, memory, evaluation, automation, governance and observability.
- **Open skill marketplace with 1,137 skills** harvested from `davila7/claude-code-templates`, `wshobson/agents`, `anthropics/skills` and `obra/superpowers`; metadata catalog plus on-demand install, provenance and licence badges, URL import, and custom prompt/HTTP/script/MCP skills.
- Agent runtime with a provider-neutral LLM client (OpenAI-compatible and Anthropic-compatible), streaming tool calls, bounded ReAct loop, knowledge prefetch, skill injection, memory injection and per-step traces.
- Teams with round-table, supervisor and handoff strategies; workflows with typed DAG nodes, condition branching, parallel fan-out, human approval and resume.
- Allow-listed tools (knowledge search, calculator, JSON query, time, HTTP with SSRF guard, file read, web search) with server-side permission checks and audit rows.
- Layered memory (user/agent/space/global) with candidate extraction from corrections and failed runs, human approval and prompt injection.
- Evaluation sets per agent with keyword scoring tied to the published version.
- Cron automation for agents and workflows, run-now, next-run calculation and run history.
- Editor/Admin operations: `X-User-Id` identity, admin/editor/viewer roles, review queue, append-only audit log, artifacts and usage overview.
- Installed skill files (SKILL.md, scripts, references) can be previewed from the skill detail drawer.
- Skill install now downloads the full skill directory (SKILL.md, scripts, references) with a manifest and cleans it up on uninstall; falls back to SKILL.md only if upstream is unreachable.
- Skill packs as first-class objects (create, edit, apply to an agent), skill catalog refresh, and persisted failure notifications with a read/unread inbox.
- Bulk document tagging across a multi-select in the knowledge base, no-code agent templates, team templates, workflow JSON import/export, expert usage stats, platform JSON export, Q&A CSV export, and 90-day run retention.
- Live-verified HTTP skills (httpbin.org) and MCP skills (initialize + tools/call over streamable HTTP against mcp.deepwiki.com); session ids are isolated per object and user.
- URL ingestion with main-content extraction (trafilatura when present, stdlib fallback), preview, tags and the existing indexing pipeline.
- Official MCP registry browser with tool discovery, one-click install and manual URL entry; agent-to-agent delegation (`call_agent`) with a depth guard.
- Centralised bilingual UI dictionary (`web/i18n.js`) with a live Chinese/English switch in Settings; business content keeps its source language.
- Command palette (`Ctrl/Cmd+K`) across documents, agents, skills, experts, teams, workflows, sessions and memories.
- Seven new UI views and a shared trace console; charts now follow theme changes (fixes the stale dark-mode chart colors).

### Changed
- UI system v2: target selector moved inside the composer as a text button with an anchored, searchable menu; per-target drafts and focus retention; no full re-render on switch.
- Homepage composer is centered and docks to the bottom after the first message; sidebar regrouped into Knowledge / Build / Operate with recent targets and `Ctrl/Cmd+B` collapse.
- Attachment menu (upload/paste), drag-and-drop, message copy/regenerate, stop button, and a collapsible trace drawer.
- Recent targets can be starred; artifacts preview inside the trace drawer; mobile sidebar becomes an overlay drawer; `/` focuses the composer.
- Simplified knowledge composer: mode/scope/upload moved into the `+` menu, anchored popovers with measured heights and line icons; attachment upload is discoverable again.
- AI creation: describe a goal and get a validated draft workflow, agent or team (max three clarifying questions, never auto-published).
- Workflow condition nodes now require both branches; AI drafts are retried once with the validation error.
- Workflow runs highlight the current node on the flow canvas; team runs show a live turn timeline with handoff reasons.
- AI editing of existing workflows/agents/teams: open the same conversational designer with the current object loaded and save as an update.
- Full-page conversational designer: chat on the left, live draft/preview on the right, per-turn change list, save as draft; workflow JSON moved into an advanced section.
- Read-only layered flow canvas (branches, approvals, parallel) and team collaboration graph inside the explanation drawer.
- Workflow/team plain-language explanations (steps, branches, approvals, roles, strategy), collapsible recent targets, and a documented AI-creation design.
- Share links (`/share/<token>`) with read-only snapshots, standalone artifact pages (`/artifact/<id>`), and agent version diff.
- Optional zdata-agent-starter federation: discover external agents/teams/workflows and run them through the same chat with normalized SSE and run traces (`ZDATA_BASE_URL`).
- Composer-level skills and tools: per-run skill/tool overlays for agents, experts, teams and knowledge Q&A; two-pane target dropdown; knowledge composer `+` menu for uploads, URL ingestion and scope selection; `/` command palette with new chat, target/skill/tool pickers and Markdown export.

### Changed
- Model ids are normalised by stripping client hints such as `[1m]`; providers reject them (`qwen3.8-flash[1m]` → 404, `qwen3.8-flash` → 200).
- Version bumped to 0.3.0. Platform tables are additive (`pf_*`); existing routes and data are untouched. `KNOWLENS_PLATFORM=0` disables the platform layer.
- Test suite expanded from 5 to 58 tests (unit + FastAPI API tests with a stub model).

### Changed
- Unified chat workspace: agents, experts, teams, workflows and Excel 问数 are selectable from one composer; attachments, workflow input schemas, run traces and approvals live in the same view.
- Visual redesign: flat neutral surfaces, light sidebar, one accent color, a single target pill with a searchable hub, 760px conversation column and a collapsible trace panel.
- Excel 问数: xlsx/xls/csv profiling, tuned prompts adapted from AskBI, generated pandas executed in an AST-checked subprocess rather than `exec`.

### Fixed
- Security review fixes: high-risk tools are now gated on every execution path (teams, workflows, evaluations, delegation), skill import validates URLs against the SSRF guard, URL ingestion validates each redirect hop before fetching, and cyclic workflows are rejected at validation instead of running to the step limit.
- Supervisor teams no longer loop forever when a member agent was deleted; deleting an agent now detaches it from teams and removes its version snapshots.
- Standard cron semantics for day-of-month/day-of-week (OR when both are restricted), fallback channel keeps its own model instead of the agent's, rejected memories can be proposed again, and `temperature=0` is preserved.
- Dashboard trend chart used a hidden second y-axis, making bars incomparable with the line; both series now share one integer axis.
- Top-right theme toggle did not re-render the active view.

### Deferred
- SSO/JWT, PostgreSQL, MinIO, Milvus/vector recall, arbitrary-code sandbox, drag-and-drop workflow canvas.

## [Unreleased]

### Added
- In-space traceable Q&A assistant: ask about the current library or document; select any text/number to ask where it came from; provenance cards show source page/table/figure plus formulas and input sources; jump to the source page and highlight the excerpt; panel sessions persist by scope.
- Audio ASR progress now reports a percentage based on audio duration (with a reliable WAV-frame duration probe) instead of a raw transcribed-second count.

### Planned
- Hybrid lexical / vector recall for very large libraries
- Space export and import
- Multi-user support and authentication
- Human correction of image-understanding results written back to the index

## [0.1.0] - 2026-10-22

### Added
- Brand and unified interface: KnowLens; cockpit design (light glass and midnight dark); one navigation shell with five modules.
- Cockpit: knowledge health, answer verdicts, ingestion trends, library health, risks, recent sessions/documents, model usage.
- Experience center: candidate evidence replay, rule hit/correction counts, three-level deduplication, distillation history, masking rules.
- Optional Claude Code integration: import project sessions and distil candidates; inject the release digest through a SessionStart hook (automatic backup, removable, disabled by default).
- Human-readable intermediate process: tool-call summaries with collapsible raw data; citations, image descriptions, and release digests rendered as Markdown.
- Standard project layout: `knowlens/` package, `tests/`, `docs/`, `pyproject.toml`, Docker, CI, and a release build script.
- License and dependency compliance: MIT; PDF parsing defaults to pdfplumber + pypdfium2; PyMuPDF is optional (AGPL, not installed by default).
- Multimodal ingestion: PDF (text / scanned / mixed), Word, PPT, Excel, Markdown, images, and audio recordings.
- Self-evolution: candidates, human review, rules / profiles, space-level release digest, versioning, and rollback.
- Local-first operation: keys via environment variables; data stays on the machine.