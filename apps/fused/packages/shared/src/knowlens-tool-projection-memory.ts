import type { KnowLensStreamingToolInputState } from "./streaming-tool-input-preview.js";

export interface KnowLensToolProjectionMemory {
  completeToolInputById?: Map<string, unknown>;
  streamingToolInputById?: Map<string, KnowLensStreamingToolInputState>;
  toolNameById?: Map<string, string>;
}

export interface KnowLensToolProjectionMetadata {
  hasInput: boolean;
  input?: unknown;
  toolName?: string;
}

export function createKnowLensToolProjectionMemory(): KnowLensToolProjectionMemory {
  return {
    completeToolInputById: new Map<string, unknown>(),
    streamingToolInputById: new Map<string, KnowLensStreamingToolInputState>(),
    toolNameById: new Map<string, string>(),
  };
}

export function ensureKnowLensToolProjectionMemory(
  memory: KnowLensToolProjectionMemory,
): KnowLensToolProjectionMemory {
  memory.completeToolInputById ??= new Map<string, unknown>();
  memory.streamingToolInputById ??= new Map<string, KnowLensStreamingToolInputState>();
  memory.toolNameById ??= new Map<string, string>();
  return memory;
}

export function resolveKnowLensToolProjectionMetadata(
  payload: Record<string, unknown>,
  toolId: string,
  memory: KnowLensToolProjectionMemory,
): KnowLensToolProjectionMetadata {
  const toolName = readNonEmptyString(payload.toolName) ?? memory.toolNameById?.get(toolId);
  if (toolName) {
    memory.toolNameById?.set(toolId, toolName);
  }

  if ("input" in payload) {
    return {
      hasInput: payload.input !== undefined,
      input: payload.input,
      toolName,
    };
  }

  if (memory.completeToolInputById?.has(toolId)) {
    return {
      hasInput: true,
      input: memory.completeToolInputById.get(toolId),
      toolName,
    };
  }

  return {
    hasInput: false,
    toolName,
  };
}

export function finalizeKnowLensToolProjectionInput(
  toolId: string,
  input: unknown,
  memory: KnowLensToolProjectionMemory,
): void {
  memory.completeToolInputById ??= new Map<string, unknown>();
  memory.completeToolInputById.set(toolId, input);
  const streamingState = memory.streamingToolInputById?.get(toolId);
  if (streamingState) {
    streamingState.lastPreviewRawInputLength = streamingState.rawInput.length;
    streamingState.rawInput = "";
  }
}

export function forgetKnowLensToolProjectionMetadata(
  toolId: string,
  memory: KnowLensToolProjectionMemory,
): void {
  memory.completeToolInputById?.delete(toolId);
  memory.streamingToolInputById?.delete(toolId);
  memory.toolNameById?.delete(toolId);
}

function readNonEmptyString(value: unknown): string | undefined {
  return typeof value === "string" && value.length > 0 ? value : undefined;
}
