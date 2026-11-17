# Restore Legacy Sessions Plugin

KnowLens official plugin for restoring old ACP-era KnowLens session snapshots into the new task index and CLI session DB.

This plugin is bundled as `restore-legacy-sessions@knowlens-plugins-official` and is disabled by default. Enable it only when you need to inspect or restore old session data.

## Enable

```sh
knowlens plugins enable restore-legacy-sessions
```

Or inside a KnowLens session:

```text
/plugins enable restore-legacy-sessions
```

Changes apply to new sessions. After enabling, use:

```text
/restore-legacy-sessions
```

## Data Boundaries

- Default source: `~/.knowlens/v2/sessions`
- Task index destination: `~/.knowlens/v2/tasks-index.sqlite`
- CLI session DB destination: `~/.knowlens/cli/db/db.sqlite`

The restore scripts create timestamped DB backups before writing. Restored ACP-era conversations are persisted as normal `glm` KnowLens Agent history and do not write `migration_source`.

## Development

This is a skill-only / command-only plugin. It has no MCP server and no build step.
