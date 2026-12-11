import { readFileSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";

const HASH_SEARCH_SPAN = 64;

/**
 * @electron/asar 在 afterPack 重打包时曾出现「文件数据整体位移，但头部 offset
 * 没有跟着回写」的问题：顶层 package.json 读出来不是合法 JSON，Electron 在
 * 主进程 JS 执行前就以 exit code 1 退出；其他 entry 的 offset 也可能一起偏。
 *
 * 这里用 entry.integrity.hash 在声明 offset 附近寻找真实数据位置：
 * - 绝大多数 entry 同向偏移时，统一修正；
 * - 已经正确的 entry（例如上次修补过的 package.json）保持不动；
 * - 头部 JSON 用空格补齐到原长度，避免 offset 位数变化导致 archive 不可读。
 *
 * 不重新计算 integrity，因为 hash 对应的是原文件内容；只修正 offset。
 */
function collectFileEntries(node, output = []) {
  for (const [name, value] of Object.entries(node?.files ?? {})) {
    if (!value || typeof value !== "object") continue;
    if (value.files) {
      collectFileEntries(value, output);
      continue;
    }
    if (value.unpacked) continue;
    if (typeof value.offset !== "string" || typeof value.size !== "number") continue;
    output.push({ name, entry: value });
  }
  return output;
}

function hash(buffer) {
  return createHash("sha256").update(buffer).digest("hex");
}

function entryHashAt(raw, dataStart, entry, offset) {
  if (offset < 0) return null;
  const start = dataStart + offset;
  const end = start + entry.size;
  if (start < dataStart || end > raw.length) return null;
  return hash(raw.subarray(start, end));
}

function findMatchingOffset(raw, dataStart, entry, declared, span = HASH_SEARCH_SPAN) {
  const expected = entry.integrity?.hash;
  if (!expected) return null;
  if (entryHashAt(raw, dataStart, entry, declared) === expected) return declared;
  for (let delta = 1; delta <= span; delta += 1) {
    for (const offset of [declared - delta, declared + delta]) {
      if (entryHashAt(raw, dataStart, entry, offset) === expected) return offset;
    }
  }
  return null;
}

function isValidPackageJson(buffer) {
  try {
    const parsed = JSON.parse(buffer.toString("utf8"));
    return typeof parsed === "object" && parsed !== null && typeof parsed.main === "string";
  } catch {
    return false;
  }
}

export function repairAsarPackageJson(appAsarPath) {
  const raw = readFileSync(appAsarPath);
  if (raw.length < 16) throw new Error(`app.asar 太小: ${appAsarPath}`);

  const headerJsonLength = raw.readUInt32LE(12);
  const headerStart = 16;
  const dataStart = headerStart + headerJsonLength;
  const header = JSON.parse(
    raw.subarray(headerStart, headerStart + headerJsonLength).toString("utf8"),
  );
  const packageEntry = header.files?.["package.json"];
  if (!packageEntry || typeof packageEntry.size !== "number" ||
      typeof packageEntry.offset !== "string") {
    throw new Error("app.asar 头部缺少顶层 package.json");
  }

  const files = collectFileEntries(header);
  if (files.length === 0) throw new Error("app.asar 头部没有可校验的文件");

  // Find the shift using a large, stable entry first.
  const probe = files
    .filter(({ entry }) => entry.integrity?.hash && entry.size > 1024)
    .sort((a, b) => b.entry.size - a.entry.size)[0] ?? files[0];
  const probeDeclared = Number(probe.entry.offset);
  const probeActual = findMatchingOffset(raw, dataStart, probe.entry, probeDeclared);
  let shift = probeActual === null ? 0 : probeActual - probeDeclared;

  // Some entries may already have been repaired. Prefer the direction that
  // fixes the package.json if it is still broken.
  const packageDeclared = Number(packageEntry.offset);
  const readPackageAt = (offset) => raw.subarray(
    dataStart + offset, dataStart + offset + packageEntry.size,
  );
  if (!isValidPackageJson(readPackageAt(packageDeclared))) {
    const packageActual = findMatchingOffset(
      raw, dataStart, packageEntry, packageDeclared, 8192,
    );
    if (packageActual !== null) shift = packageActual - packageDeclared;
  }

  let repaired = 0;
  for (const { entry } of files) {
    const declared = Number(entry.offset);
    if (!Number.isFinite(declared)) continue;
    if (findMatchingOffset(raw, dataStart, entry, declared) === declared) {
      continue;
    }
    const actual = shift !== 0
      ? findMatchingOffset(raw, dataStart, entry, declared + shift)
      : findMatchingOffset(raw, dataStart, entry, declared);
    if (actual !== null && actual !== declared) {
      entry.offset = String(actual);
      repaired += 1;
    }
  }

  // Ensure the top-level package.json is readable even if it was moved.
  const packageOffset = Number(packageEntry.offset);
  if (!isValidPackageJson(readPackageAt(packageOffset))) {
    const needle = Buffer.from('{\n  "name": "', "utf8");
    let offset = -1;
    let cursor = Math.max(dataStart, dataStart + packageOffset - 8192);
    const end = Math.min(raw.length, dataStart + packageOffset + 8192);
    while (cursor < end) {
      const index = raw.indexOf(needle, cursor);
      if (index < 0 || index >= end) break;
      const candidate = index - dataStart;
      if (isValidPackageJson(readPackageAt(candidate))) {
        offset = candidate;
        break;
      }
      cursor = index + 1;
    }
    if (offset < 0) {
      throw new Error("app.asar 顶层 package.json 内容损坏，且找不到起始位置");
    }
    packageEntry.offset = String(offset);
    repaired += 1;
  }

  let nextHeader = JSON.stringify(header);
  if (Buffer.byteLength(nextHeader, "utf8") > headerJsonLength) {
    throw new Error("app.asar 头部长度变化，拒绝原地修补");
  }
  // JSON.parse ignores trailing spaces; padding keeps the data region aligned.
  nextHeader = nextHeader.padEnd(headerJsonLength, " ");

  const output = Buffer.from(raw);
  output.write(nextHeader, headerStart, headerJsonLength, "utf8");
  const maxEnd = files.reduce(
    (max, { entry }) => Math.max(max, dataStart + Number(entry.offset) + entry.size),
    0,
  );
  if (maxEnd > raw.length) {
    throw new Error("app.asar 修正后数据结尾超出 archive 长度");
  }
  writeFileSync(appAsarPath, output.subarray(0, maxEnd));
  return {
    repaired: repaired > 0,
    repairedEntries: repaired,
    shift,
    packageOffset: Number(packageEntry.offset),
    end: maxEnd,
  };
}