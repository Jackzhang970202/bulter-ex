import type { KnowLensDataSource } from "@knowlens/shared";

const OPEN = "<knowlens-datasource>";
const CLOSE = "</knowlens-datasource>";
const BLOCK_RE = /\n*<knowlens-datasource>[\s\S]*?<\/knowlens-datasource>\n*/g;

/**
 * 把当前对话选择的数据源作为隐藏上下文附在 prompt 末尾。
 *
 * 主聊天 Agent 已通过 MCP 加载 knowlens 服务；这里只告诉它本轮绑定了哪个
 * 数据源，以及问数必须调用 db_ask，不把连接信息或 SQL 塞进可见正文。
 */
export function appendDataSourceContext(
  text: string,
  source: Pick<KnowLensDataSource, "id" | "name" | "dialect"> | null | undefined,
): string {
  if (!source?.id) return text;
  const payload = JSON.stringify({
    id: source.id,
    name: source.name,
    dialect: source.dialect,
    instruction:
      "本轮已绑定该数据源。数据库问数请调用 mcp__knowlens__db_ask，source_id 使用上面的 id；" +
      "需要先了解表结构时调用 mcp__knowlens__db_describe。不要猜测其他数据源。",
  });
  return `${text}\n\n${OPEN}${payload}${CLOSE}`;
}

export function stripDataSourceContext(text: string): string {
  return String(text || "").replace(BLOCK_RE, "").trimEnd();
}

export function extractDataSourceContext(
  text: string,
): { id: string; name?: string; dialect?: string } | null {
  const match = String(text || "").match(/<knowlens-datasource>([\s\S]*?)<\/knowlens-datasource>/);
  if (!match) return null;
  try {
    const parsed = JSON.parse(match[1] ?? "") as { id?: unknown; name?: unknown; dialect?: unknown };
    if (typeof parsed.id !== "string" || !parsed.id) return null;
    return {
      id: parsed.id,
      name: typeof parsed.name === "string" ? parsed.name : undefined,
      dialect: typeof parsed.dialect === "string" ? parsed.dialect : undefined,
    };
  } catch {
    return null;
  }
}