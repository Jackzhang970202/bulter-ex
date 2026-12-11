import { ipcMain } from "electron";
import {
  PlatformChannels,
  type KnowLensDataSource,
  type KnowLensDataSourceInput,
  type KnowLensDataSourceIntrospectionResult,
  type KnowLensDataSourceTestResult,
} from "@knowlens/shared";
import { getKnowLensServiceUrl, startKnowLensService } from "./knowlensService.js";

type DataSourceRequest =
  | { method: "list" }
  | { method: "create"; input: KnowLensDataSourceInput }
  | { method: "update"; id: string; input: KnowLensDataSourceInput }
  | { method: "remove"; id: string }
  | { method: "test"; id: string }
  | { method: "introspect"; id: string };

let registered = false;

async function sidecarFetch(path: string, init?: RequestInit): Promise<Response> {
  await startKnowLensService();
  const headers = new Headers(init?.headers);
  headers.set("x-knowlens-desktop", "1");
  return fetch(getKnowLensServiceUrl() + path, {
    ...init,
    headers,
    signal: AbortSignal.timeout(120_000),
  });
}

async function jsonRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await sidecarFetch(path, init);
  const text = await response.text();
  if (!response.ok) {
    try {
      const payload = JSON.parse(text) as { detail?: unknown };
      throw new Error(String(payload.detail ?? text));
    } catch (error) {
      if (error instanceof Error && error.message !== text) throw error;
      throw new Error(text || `${response.status} ${response.statusText}`);
    }
  }
  return (text ? JSON.parse(text) : {}) as T;
}

function jsonBody(input: unknown): RequestInit {
  return {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input ?? {}),
  };
}

async function introspect(id: string): Promise<KnowLensDataSourceIntrospectionResult> {
  const response = await sidecarFetch(
    `/api/platform/db/sources/${encodeURIComponent(id)}/introspect`,
    jsonBody({}),
  );
  if (!response.ok) throw new Error(await response.text());
  const text = await response.text();
  let result: KnowLensDataSourceIntrospectionResult | null = null;
  for (const line of text.split(/\r?\n/)) {
    if (!line.startsWith("data: ")) continue;
    try {
      const event = JSON.parse(line.slice(6)) as {
        type?: string;
        message?: string;
        tables?: number;
        truncated?: boolean;
        captured_at?: string;
      };
      if (event.type === "error") throw new Error(event.message || "抓取元数据失败");
      if (event.type === "result") {
        result = {
          ok: true,
          tables: Number(event.tables ?? 0),
          truncated: Boolean(event.truncated),
          captured_at: event.captured_at,
        };
      }
    } catch (error) {
      if (error instanceof SyntaxError) continue;
      throw error;
    }
  }
  if (!result) throw new Error("抓取元数据未返回结果");
  return result;
}

export function registerKnowLensDataSourcesIpc(): void {
  if (registered) return;
  registered = true;
  ipcMain.handle(
    PlatformChannels.KnowLensDataSources,
    async (_event, raw: unknown) => {
      const request = (raw ?? {}) as DataSourceRequest;
      switch (request.method) {
        case "list": {
          const data = await jsonRequest<{ items: KnowLensDataSource[] }>(
            "/api/platform/db/sources",
          );
          return data.items ?? [];
        }
        case "create": {
          const data = await jsonRequest<{ source: KnowLensDataSource }>(
            "/api/platform/db/sources",
            jsonBody(request.input),
          );
          return data.source;
        }
        case "update": {
          const data = await jsonRequest<{ source: KnowLensDataSource }>(
            `/api/platform/db/sources/${encodeURIComponent(request.id)}`,
            { ...jsonBody(request.input), method: "PUT" },
          );
          return data.source;
        }
        case "remove": {
          await jsonRequest<{ ok: boolean }>(
            `/api/platform/db/sources/${encodeURIComponent(request.id)}`,
            { method: "DELETE" },
          );
          return;
        }
        case "test": {
          return jsonRequest<KnowLensDataSourceTestResult>(
            `/api/platform/db/sources/${encodeURIComponent(request.id)}/test`,
            { method: "POST" },
          );
        }
        case "introspect":
          return introspect(request.id);
        default: {
          const method = (request as { method?: string }).method;
          throw new Error(`unknown data source method: ${String(method)}`);
        }
      }
    },
  );
}