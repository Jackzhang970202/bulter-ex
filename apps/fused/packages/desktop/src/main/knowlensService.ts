import { BrowserWindow, app } from "electron";
import { type ChildProcess, spawn } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join } from "node:path";

/**
 * Local Python knowledge/experience service.
 *
 * Dev: run `services/knowledge/run.py` with the system Python.
 * Packaged: run `resources/knowledge/knowlens-service.exe` next to the app.
 *
 * The service is optional: if it cannot start, the desktop app keeps working
 * with the agent only.
 */
let child: ChildProcess | null = null;
let baseUrl = "http://127.0.0.1:8633";
let starting: Promise<string | null> | null = null;

function findServiceRootUpwards(start: string): string | null {
  let current = start;
  for (let depth = 0; depth < 7; depth += 1) {
    const candidate = join(current, "services", "knowledge");
    if (existsSync(join(candidate, "run.py"))) return candidate;
    const parent = dirname(current);
    if (parent === current) break;
    current = parent;
  }
  return null;
}

function resolveServiceRoot(): string | null {
  const explicit = process.env.KNOWLENS_SERVICE_DIR;
  if (explicit && existsSync(join(explicit, "run.py"))) return explicit;
  if (app.isPackaged) {
    const bundled = join(process.resourcesPath, "knowledge");
    if (existsSync(join(bundled, "knowlens-service.exe"))) return bundled;
    if (existsSync(join(bundled, "run.py"))) return bundled;
    return null;
  }
  return findServiceRootUpwards(process.cwd()) ?? findServiceRootUpwards(app.getAppPath());
}

function resolveCommand(root: string): { command: string; args: string[]; cwd: string } {
  const packaged = join(root, "knowlens-service.exe");
  if (app.isPackaged && existsSync(packaged)) {
    return { command: packaged, args: [], cwd: root };
  }
  return {
    command: process.env.KNOWLENS_PYTHON || (process.platform === "win32" ? "python" : "python3"),
    args: ["run.py"],
    cwd: root,
  };
}

async function healthy(url: string): Promise<boolean> {
  try {
    const response = await fetch(url + "/healthz", { signal: AbortSignal.timeout(1200) });
    return response.ok;
  } catch {
    return false;
  }
}

async function waitReady(url: string, timeoutMs = 20000): Promise<boolean> {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (await healthy(url)) return true;
    await new Promise((resolve) => setTimeout(resolve, 400));
  }
  return false;
}

/**
 * Register the local Python MCP server in the CLI user config.
 *
 * Important: the CLI reads ``~/.knowlens/cli/config.json`` (home dir), not the
 * Electron LOCALAPPDATA data root. Writing to the wrong path was the reason the
 * previous hook never reached the agent.
 */
export function ensureKnowLensMcpConfig(): void {
  try {
    const root = resolveServiceRoot();
    if (!root) return;
    const { command, args, cwd } = resolveCommand(root);
    const mcpArgs = app.isPackaged ? ["mcp-stdio"] : [...args, "mcp-stdio"];
    const dataRoot = join(
      process.env.LOCALAPPDATA?.trim() || join(process.env.USERPROFILE || "", "AppData", "Local"),
      "KnowLens",
      "knowledge",
    );
    const configDir = join(homedir(), ".knowlens", "cli");
    const configPath = join(configDir, "config.json");

    let config: Record<string, unknown> = {};
    if (existsSync(configPath)) {
      try {
        config = JSON.parse(readFileSync(configPath, "utf8")) as Record<string, unknown>;
      } catch {
        config = {};
      }
    }
    const mcp = (config.mcp as Record<string, unknown> | undefined) ?? {};
    const servers = (mcp.servers as Record<string, unknown> | undefined) ?? {};
    servers.knowlens = {
      type: "stdio",
      command,
      args: mcpArgs,
      cwd,
      env: { KNOWLENS_HOME: dataRoot, KNOWLENS_DESKTOP: "1" },
      timeoutMs: 30000,
      enabled: true,
      alwaysLoad: true,
      isolation: "workspace",
    };
    mcp.servers = servers;
    config.mcp = mcp;

    const permission = (config.permission as Record<string, unknown> | undefined) ?? {};
    const allowed = Array.isArray(permission.allowedTools)
      ? (permission.allowedTools as string[])
      : [];
    for (const tool of [
      "mcp__knowlens__experience_search",
      "mcp__knowlens__experience_rules",
      "mcp__knowlens__knowledge_search",
      "mcp__knowlens__knowledge_read",
      "mcp__knowlens__skill_search",
      "mcp__knowlens__db_list_sources",
      "mcp__knowlens__db_describe",
      "mcp__knowlens__db_ask",
      "mcp__knowlens__db_query",
    ]) {
      if (!allowed.includes(tool)) allowed.push(tool);
    }
    permission.allowedTools = allowed;
    config.permission = permission;

    mkdirSync(configDir, { recursive: true });
    writeFileSync(configPath, JSON.stringify(config, null, 2), "utf8");
  } catch (error) {
    console.warn("[knowlens-service] failed to write MCP config", error);
  }
}

export async function startKnowLensService(): Promise<string | null> {
  if (starting) return starting;
  starting = (async () => {
    const root = resolveServiceRoot();
    if (!root) {
      console.warn("[knowlens-service] service root not found; skipping");
      return null;
    }
    for (const port of [8633, 8634, 8635]) {
      const url = `http://127.0.0.1:${port}`;
      if (await healthy(url)) {
        baseUrl = url;
        return url;
      }
      const { command, args, cwd } = resolveCommand(root);
      const dataRoot = join(
        process.env.LOCALAPPDATA?.trim() || join(process.env.USERPROFILE || "", "AppData", "Local"),
        "KnowLens",
        "knowledge",
      );
      const proc = spawn(command, args, {
        cwd,
        env: {
          ...process.env,
          KNOWLENS_PORT: String(port),
          KNOWLENS_DESKTOP: "1",
          KNOWLENS_HOME: dataRoot,
        },
        stdio: "ignore",
        windowsHide: true,
      });
      child = proc;
      if (await waitReady(url)) {
        baseUrl = url;
        return url;
      }
      try {
        proc.kill();
      } catch {
        // ignore
      }
      child = null;
    }
    console.warn("[knowlens-service] failed to start on 8633-8635");
    return null;
  })();
  return starting;
}

export function getKnowLensServiceUrl(): string {
  return baseUrl;
}

export function openKnowLensPage(path: string, title: string): BrowserWindow | null {
  const url = baseUrl + (path.startsWith("/") ? path : "/" + path);
  const win = new BrowserWindow({
    width: 1280,
    height: 860,
    minWidth: 960,
    minHeight: 640,
    title,
    autoHideMenuBar: true,
    backgroundColor: "#f7f3eb",
    webPreferences: { contextIsolation: true, nodeIntegration: false },
  });
  void win.loadURL(url);
  return win;
}

export function stopKnowLensService(): void {
  if (!child) return;
  try {
    child.kill();
  } catch {
    // ignore
  }
  child = null;
}