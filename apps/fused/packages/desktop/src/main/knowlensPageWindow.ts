import { BrowserWindow, app, ipcMain } from "electron";
import { join } from "node:path";
import { PlatformChannels } from "@knowlens/shared";
import { getKnowLensServiceUrl, startKnowLensService } from "./knowlensService.js";

export type KnowLensPageView = "experience" | "knowledge" | "skills";

const WINDOW_TITLES: Record<KnowLensPageView, string> = {
  experience: "KnowLens 经验中心",
  knowledge: "KnowLens 知识库",
  skills: "KnowLens 技能市场",
};

const ALLOWED_PREFIXES = [
  "/api/experience",
  "/api/knowlens-skills",
  "/api/mcp/",
];

const windows = new Map<KnowLensPageView, BrowserWindow>();
let ipcRegistered = false;

function isAllowedPath(path: string): boolean {
  return ALLOWED_PREFIXES.some((prefix) => path.startsWith(prefix));
}

export function registerKnowLensPageIpc(): void {
  if (ipcRegistered) return;
  ipcRegistered = true;
  ipcMain.handle(PlatformChannels.KnowLensPageRequest, async (_event, raw: unknown) => {
    const request = (raw ?? {}) as { path?: unknown; method?: unknown; body?: unknown };
    const path = String(request.path ?? "");
    if (!isAllowedPath(path)) {
      return { ok: false, status: 400, error: "path not allowed" };
    }
    const method = String(request.method ?? "GET").toUpperCase();
    if (!["GET", "POST", "DELETE"].includes(method)) {
      return { ok: false, status: 400, error: "method not allowed" };
    }
    const bodyText = request.body === undefined ? undefined : JSON.stringify(request.body);
    if (bodyText && bodyText.length > 2_000_000) {
      return { ok: false, status: 413, error: "body too large" };
    }
    await startKnowLensService();
    const url = getKnowLensServiceUrl() + path;
    try {
      const response = await fetch(url, {
        method,
        headers: bodyText ? { "Content-Type": "application/json" } : undefined,
        body: bodyText,
        signal: AbortSignal.timeout(30000),
      });
      const text = await response.text();
      let data: unknown = text;
      try {
        data = JSON.parse(text);
      } catch {
        // keep raw text
      }
      return { ok: response.ok, status: response.status, data };
    } catch (error) {
      return {
        ok: false,
        status: 0,
        error: error instanceof Error ? error.message : String(error),
      };
    }
  });
}

export function openKnowLensPageWindow(view: KnowLensPageView): void {
  const existing = windows.get(view);
  if (existing && !existing.isDestroyed()) {
    existing.focus();
    return;
  }
  const window = new BrowserWindow({
    width: 1280,
    height: 860,
    minWidth: 980,
    minHeight: 640,
    title: WINDOW_TITLES[view],
    autoHideMenuBar: true,
    backgroundColor: "#f7f3eb",
    webPreferences: {
      preload: join(import.meta.dirname, "../preload/knowlensPage.cjs"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });
  windows.set(view, window);
  const devBase = process.env["ELECTRON_RENDERER_URL"];
  if (!app.isPackaged && devBase) {
    void window.loadURL(`${devBase}/knowlens.html?view=${view}`);
  } else {
    void window.loadFile(join(import.meta.dirname, "../renderer/knowlens.html"), {
      query: { view },
    });
  }
  window.on("closed", () => {
    windows.delete(view);
  });
}
