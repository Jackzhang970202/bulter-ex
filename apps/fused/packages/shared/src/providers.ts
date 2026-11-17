import { z } from "zod";

/**
 * KnowLens agent 提供方的单一真源。
 *
 * 类型 KnowLensProvider、运行时 schema knowlensProviderSchema 都从这里派生,
 * 避免各处内联 z.enum([...]) 副本随新增/删除 provider 漂移。
 * 本模块只依赖 zod(叶子),可被 validation / knowlens-protocol 等无环引用。
 */
export const KNOWLENS_PROVIDERS = ["glm"] as const;

export const knowlensProviderSchema = z.enum(KNOWLENS_PROVIDERS);

export type KnowLensProvider = (typeof KNOWLENS_PROVIDERS)[number];
