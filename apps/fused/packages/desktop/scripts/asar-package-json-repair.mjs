import { readFileSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";

/**
 * electron-builder / @electron/asar 在改写顶层 package.json 时曾出现 offset 未随
 * 文件长度回写的问题：archive 头部指向 package.json 中间，Electron 读到的
 * package.json 不是合法 JSON，主进程在 JS 执行前就以 exit code 1 退出。
 *
 * 这里只修复顶层 package.json 的 offset 与 integrity。数据和其它文件不动，且要求
 * header JSON 长度不变（offset 位数不变），否则直接失败，避免写出更难排查的 archive。
 */
export function repairAsarPackageJson(appAsarPath) {
  const raw = readFileSync(appAsarPath);
  if (raw.length < 16) throw new Error(`app.asar 太小: ${appAsarPath}`);

  const headerJsonLength = raw.readUInt32LE(12);
  const headerStart = 16;
  const dataStart = headerStart + headerJsonLength;
  const header = JSON.parse(
    raw.subarray(headerStart, headerStart + headerJsonLength).toString("utf8"),
  );
  const entry = header.files?.["package.json"];
  if (!entry || typeof entry.size !== "number" || typeof entry.offset !== "string") {
    throw new Error("app.asar 头部缺少顶层 package.json");
  }

  const wrongOffset = Number(entry.offset);
  const readEntry = (offset) =>
    raw.subarray(dataStart + offset, dataStart + offset + entry.size);
  const isValidPackageJson = (buffer) => {
    try {
      const parsed = JSON.parse(buffer.toString("utf8"));
      return typeof parsed === "object" && parsed !== null && typeof parsed.main === "string";
    } catch {
      return false;
    }
  };

  const current = readEntry(wrongOffset);
  if (isValidPackageJson(current)) {
    return { repaired: false, offset: wrongOffset };
  }

  // 只向前回退有限范围；正常只有几十字节的偏移。搜索顶层 package.json 的开头。
  const searchSpan = 4096;
  const probeStartAbsolute = Math.max(dataStart, dataStart + wrongOffset - searchSpan);
  const probe = raw.subarray(probeStartAbsolute, dataStart + wrongOffset);
  const needle = Buffer.from('{\n  "name": "', "utf8");
  const index = probe.lastIndexOf(needle);
  if (index < 0) {
    throw new Error("app.asar 顶层 package.json 内容损坏，且找不到起始位置");
  }

  const correctAbsolute = probeStartAbsolute + index;
  const correctOffset = correctAbsolute - dataStart;
  const corrected = readEntry(correctOffset);
  if (!isValidPackageJson(corrected)) {
    throw new Error("app.asar 顶层 package.json 修正后仍不是合法 JSON");
  }

  const hash = createHash("sha256").update(corrected).digest("hex");
  entry.offset = String(correctOffset);
  entry.integrity = {
    algorithm: "SHA256",
    hash,
    blockSize: 4 * 1024 * 1024,
    blocks: [hash],
  };

  const nextHeader = JSON.stringify(header);
  if (Buffer.byteLength(nextHeader, "utf8") !== headerJsonLength) {
    throw new Error("app.asar 头部长度变化，拒绝原地修补");
  }

  const output = Buffer.from(raw);
  output.write(nextHeader, headerStart, headerJsonLength, "utf8");
  const end = dataStart + correctOffset + entry.size;
  writeFileSync(appAsarPath, output.subarray(0, end));
  return { repaired: true, offset: correctOffset, previousOffset: wrongOffset, end };
}