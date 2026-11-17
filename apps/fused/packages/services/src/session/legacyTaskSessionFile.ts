import type { KnowLensSessionFile, KnowLensTaskMeta } from "@knowlens/shared";
import { knowlensSessionFileSchema, knowlensTaskMetaSchema, knowlensTaskModeSchema } from "@knowlens/shared";

export type LegacyTaskSessionFile = Omit<KnowLensSessionFile, "meta"> & {
  meta: Omit<KnowLensTaskMeta, "mode"> & { mode?: KnowLensTaskMeta["mode"] };
};

const legacyTaskSessionFileSchema = knowlensSessionFileSchema.extend({
  // Claude 原生迁移会按清洗路径删除 meta.mode。
  // legacy snapshot 读取/写入仍要校验其它必需字段，但不能再强制把被过滤字段补回文件。
  meta: knowlensTaskMetaSchema.extend({
    mode: knowlensTaskModeSchema.optional(),
  }),
});

export function parseLegacyTaskSessionFile(input: unknown): LegacyTaskSessionFile {
  return legacyTaskSessionFileSchema.parse(input);
}

export function safeParseLegacyTaskSessionFile(input: unknown) {
  return legacyTaskSessionFileSchema.safeParse(input);
}
