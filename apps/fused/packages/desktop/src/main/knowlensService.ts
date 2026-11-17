import { BrowserWindow, app } from "electron";
import { type ChildProcess, spawn } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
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

export function ensureExperienceHook(): void {
  try {
    const root =
      process.env.LOCALAPPDATA?.trim() || join(process.env.USERPROFILE || "", "AppData", "Local");
    if (!root) return;
    const configDir = join(root, "KnowLens", "cli");
    const configPath = join(configDir, "config.json");
    const script = app.isPackaged
      ? join(process.resourcesPath, "knowlens-experience-hook.mjs")
      : join(app.getAppPath(), "resources", "knowlens-experience-hook.mjs");
    if (!existsSync(script)) return;

    let config: Record<string, unknown> = {};
    if (existsSync(configPath)) {
      try {
        config = JSON.parse(readFileSync(configPath, "utf8")) as Record<string, unknown>;
      } catch {
        config = {};
      }
    }
    const hooks = (config.hooks as Record<string, unknown> | undefined) ?? {};
    const events = (hooks.events as Record<string, unknown> | undefined) ?? {};
    const list = Array.isArray(events.UserPromptSubmit)
      ? (events.UserPromptSubmit as Array<Record<string, unknown>>)
      : [];
    const command = app.isPackaged
      ? `"${join(process.resourcesPath, "knowlens-experience-hook.cmd")}"`
      : `node "${script}"`;
    const exists = list.some((entry) =>
      Array.isArray(entry.hooks)
        ? (entry.hooks as Array<Record<string, unknown>>).some((hook) =>
            String(hook.command || "").includes("knowlens-experience-hook"),
          )
        : false,
    );
    if (!exists) {
      list.push({
        hooks: [{ type: "command", command, timeoutMs: 4000, onError: "allow" }],
      });
    }
    events.UserPromptSubmit = list;
    hooks.enabled = true;
    hooks.events = events;
    config.hooks = hooks;
    mkdirSync(configDir, { recursive: true });
    writeFileSync(configPath, JSON.stringify(config, null, 2), "utf8");
  } catch (error) {
    console.warn("[knowlens-service] failed to install experience hook", error);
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