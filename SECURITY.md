# Security

## Data boundaries

- KnowLens listens on `127.0.0.1` by default and performs no telemetry or external reporting.
- Documents, indexes, conversations, and evolution rules stay in the local data directory (default `data/`).
- Uploaded content, questions, and images are sent to the **model endpoint you configure** for parsing, understanding, and answering. Follow your organization's data-compliance rules when choosing an endpoint.
- Keys are read only from environment variables or a local `.env` file; they are never written into code or committed.

### Desktop and portable builds

- Desktop data stays under the current Windows profile:
  - `%LOCALAPPDATA%\KnowLens` — app data, knowledge service data, indexes, logs, backups.
  - `%APPDATA%\KnowLens` — Electron user data and session storage.
  - `%USERPROFILE%\.knowlens` — CLI/MCP config and installed skills.
  The portable ZIP does not use a cloud account and does not upload these directories; it still writes to the local profile rather than next to `KnowLens.exe`.
- The build compiles the telemetry report endpoint and ARMS RUM endpoint as empty strings, so usage/performance reporting is disabled. Auto-update is disabled unless a build explicitly enables a signed feed.
- Remote marketing, plan/billing, client-config and force-update calls are blocked at the request boundary when they target the default placeholder domains (`*.local` / `*.invalid`). The desktop default has no KnowLens backend, so these inherited cloud features fail locally instead of contacting a third party.
- Only the model provider endpoint you configure is contacted with conversation content. Optional features can still create their own egress when you use them: `WebSearch`/`WebFetch`, shell commands run by the agent, browser automation, Telegram/Feishu bots, plugin/skill downloads, URL ingestion, and feedback submission. Do not enable or invoke those features on data that must not leave the machine.

## Reporting a vulnerability

Use GitHub **Security Advisories** for private reports. Do not open a public issue. Include reproduction steps, impact, and the affected version.

## Deployment guidance

- For LAN or server access, add authentication and TLS at the reverse proxy and restrict source networks.
- Never commit `.env`. If a key has ever entered version history, rotate it immediately.
- Back up `data/` regularly (SQLite and index directories); treat backups as sensitive data.