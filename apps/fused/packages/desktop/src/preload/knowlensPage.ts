import { contextBridge, ipcRenderer } from "electron";
import { PlatformChannels, formatKnowLensRendererProcessName } from "@knowlens/shared";

process.title = formatKnowLensRendererProcessName("KnowLens Page");

export interface KnowLensPageRequest {
  path: string;
  method?: "GET" | "POST" | "DELETE";
  body?: unknown;
}

export interface KnowLensPageResponse {
  ok: boolean;
  status: number;
  data?: unknown;
  error?: string;
}

contextBridge.exposeInMainWorld("knowlensPage", {
  request: (request: KnowLensPageRequest): Promise<KnowLensPageResponse> =>
    ipcRenderer.invoke(PlatformChannels.KnowLensPageRequest, request),
});