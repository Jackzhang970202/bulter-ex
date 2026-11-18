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

declare global {
  interface Window {
    knowlensPage?: {
      request: (request: KnowLensPageRequest) => Promise<KnowLensPageResponse>;
    };
  }
}

export async function knowlensRequest<T>(
  path: string,
  options: { method?: "GET" | "POST" | "DELETE"; body?: unknown } = {},
): Promise<T> {
  if (!window.knowlensPage) {
    throw new Error("KnowLens 页面桥不可用");
  }
  const response = await window.knowlensPage.request({
    path,
    method: options.method ?? "GET",
    body: options.body,
  });
  if (!response.ok) {
    const detail =
      typeof response.data === "object" && response.data && "detail" in response.data
        ? String((response.data as { detail?: unknown }).detail)
        : response.error || `HTTP ${response.status}`;
    throw new Error(detail);
  }
  return response.data as T;
}

export function experienceQuery(workspace: string, scope: string): string {
  return (
    "?workspace=" + encodeURIComponent(workspace) + "&scope=" + encodeURIComponent(scope)
  );
}