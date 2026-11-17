const KNOWLENS_PROCESS_PREFIX = "knowlens";
const MAX_PROCESS_NAME_SEGMENT_LENGTH = 24;

function sanitizeProcessNameSegment(value: string | null | undefined): string | null {
  if (!value) {
    return null;
  }

  const normalized = value
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
  if (!normalized) {
    return null;
  }

  return normalized.slice(0, MAX_PROCESS_NAME_SEGMENT_LENGTH);
}

function joinKnowLensProcessName(...segments: Array<string | null | undefined>): string {
  const sanitizedSegments = segments
    .map((segment) => sanitizeProcessNameSegment(segment))
    .filter((segment): segment is string => Boolean(segment));
  return [KNOWLENS_PROCESS_PREFIX, ...sanitizedSegments].join("-");
}

function pickWorkspaceTag(workspacePath: string | null | undefined): string | undefined {
  const trimmedPath = workspacePath?.trim();
  if (!trimmedPath) {
    return undefined;
  }

  const parts = trimmedPath.split(/[\\/]+/).filter(Boolean);
  return parts.at(-1) ?? trimmedPath;
}

export function formatKnowLensMainProcessName(): string {
  return joinKnowLensProcessName("main");
}

export function formatKnowLensGpuProcessName(): string {
  return joinKnowLensProcessName("gpu");
}

export function formatKnowLensHostProcessName(label?: string): string {
  return joinKnowLensProcessName("host", label);
}

export function formatKnowLensRendererProcessName(windowTitle?: string): string {
  const normalizedTitle = windowTitle?.trim();
  if (!normalizedTitle || normalizedTitle === "KnowLens") {
    return joinKnowLensProcessName("renderer", "main");
  }

  if (normalizedTitle === "Resource Manager") {
    return joinKnowLensProcessName("renderer", "resource-manager");
  }

  const remoteWindowPrefix = "KnowLens - ";
  if (normalizedTitle.startsWith(remoteWindowPrefix)) {
    return joinKnowLensProcessName(
      "renderer",
      "remote",
      normalizedTitle.slice(remoteWindowPrefix.length),
    );
  }

  return joinKnowLensProcessName("renderer", normalizedTitle);
}

export function formatKnowLensAgentProcessName(provider: string, workspacePath?: string): string {
  return joinKnowLensProcessName("agent", provider, pickWorkspaceTag(workspacePath));
}

export function formatKnowLensUtilityProcessName(name?: string, type = "utility"): string {
  return joinKnowLensProcessName(type, name);
}
