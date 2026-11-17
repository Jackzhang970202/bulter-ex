import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import type { KnowLensStdioTapDevState } from "@knowlens/shared";
import { getAppConfigDir } from "#src/paths.js";
import { isEffectiveDevelopmentNodeEnv } from "#src/runtime-tools/nodeEnv.js";

interface KnowLensStdioTapStateFile {
  enabled?: boolean;
}

export function isKnowLensStdioTapDevVisible(): boolean {
  return isEffectiveDevelopmentNodeEnv();
}

export function getKnowLensStdioTapDevDir(): string {
  return join(getAppConfigDir(), "dev");
}

export function getKnowLensStdioTapDevLogDir(): string {
  return join(getKnowLensStdioTapDevDir(), "stdio-traffic");
}

export function getKnowLensStdioTapDevStatePath(): string {
  return join(getKnowLensStdioTapDevDir(), "knowlens-stdio-tap.json");
}

function readStateFile(path: string): KnowLensStdioTapStateFile {
  if (!existsSync(path)) {
    return {};
  }

  try {
    const parsed = JSON.parse(readFileSync(path, "utf-8")) as unknown;
    return parsed && typeof parsed === "object" ? (parsed as KnowLensStdioTapStateFile) : {};
  } catch {
    return {};
  }
}

export function readKnowLensStdioTapDevState(): KnowLensStdioTapDevState {
  const visible = isKnowLensStdioTapDevVisible();
  const statePath = getKnowLensStdioTapDevStatePath();
  const fileState = readStateFile(statePath);
  return {
    enabled: visible && fileState.enabled === true,
    visible,
    logDir: getKnowLensStdioTapDevLogDir(),
    statePath,
  };
}

export function setKnowLensStdioTapDevEnabled(enabled: boolean): KnowLensStdioTapDevState {
  const visible = isKnowLensStdioTapDevVisible();
  const statePath = getKnowLensStdioTapDevStatePath();
  mkdirSync(getKnowLensStdioTapDevDir(), { recursive: true });
  writeFileSync(
    statePath,
    `${JSON.stringify(
      {
        // 开发态 stdio 抓包是高频原始协议帧，只能通过显式开关写旁路文件，避免误进生产日志。
        enabled: visible && enabled,
        updatedAt: new Date().toISOString(),
      },
      null,
      2,
    )}\n`,
  );
  return readKnowLensStdioTapDevState();
}
