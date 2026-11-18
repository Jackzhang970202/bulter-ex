import { useState } from "react";
import { knowlensRequest } from "./client.js";

interface KnowledgeHit {
  id?: string;
  document_id?: string;
  doc_name?: string;
  name?: string;
  heading?: string;
  page?: number;
  content?: string;
  text?: string;
  score?: number;
}

export function KnowledgeBasePage() {
  const [query, setQuery] = useState("");
  const [items, setItems] = useState<KnowledgeHit[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");

  const search = async () => {
    if (!query.trim()) return;
    setLoading(true);
    setError("");
    setNote("");
    try {
      const result = await knowlensRequest<{ items: KnowledgeHit[]; note?: string }>(
        "/api/mcp/knowledge/search",
        { method: "POST", body: { query, limit: 10 } },
      );
      setItems(result.items || []);
      setNote(result.note || "");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
      setItems([]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex h-dvh flex-col bg-background text-foreground">
      <header className="border-b border-border bg-panel px-6 py-5">
        <h1 className="text-ui-lg font-semibold">知识库</h1>
        <p className="mt-1 text-ui-sm text-foreground-subtle">
          检索带出处的知识片段；结果来自本地 Python 知识服务。
        </p>
        <div className="mt-4 flex max-w-3xl gap-2">
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") void search();
            }}
            className="h-11 flex-1 rounded-lg border border-border bg-card px-4 text-ui"
            placeholder="输入问题或关键词…"
          />
          <button
            type="button"
            onClick={() => void search()}
            disabled={loading}
            className="h-11 rounded-lg bg-[var(--color-brand,#c0663f)] px-5 text-ui text-white disabled:opacity-60"
          >
            {loading ? "检索中…" : "检索"}
          </button>
        </div>
      </header>

      <main className="min-h-0 flex-1 overflow-auto px-6 py-5">
        {error ? (
          <div className="mb-4 rounded-lg border border-[var(--color-destructive)] px-3 py-2 text-ui text-[var(--color-destructive)]">
            {error}
          </div>
        ) : null}
        {note ? <p className="text-ui text-foreground-subtle">{note}</p> : null}
        {!loading && !error && items.length === 0 && !note ? (
          <p className="text-ui text-foreground-subtle">输入关键词开始检索。</p>
        ) : null}
        <div className="space-y-3">
          {items.map((item, index) => (
            <article
              key={(item.id || item.document_id || "") + index}
              className="rounded-xl border border-border bg-panel p-4"
            >
              <div className="flex flex-wrap items-center gap-2 text-ui-sm text-foreground-subtle">
                <span className="font-medium text-foreground">
                  {item.doc_name || item.name || item.document_id || "知识片段"}
                </span>
                {item.heading ? <span>· {item.heading}</span> : null}
                {item.page ? <span>· 第 {item.page} 页</span> : null}
                {typeof item.score === "number" ? (
                  <span>· 匹配度 {item.score.toFixed(3)}</span>
                ) : null}
              </div>
              <p className="mt-2 whitespace-pre-wrap text-ui leading-relaxed">
                {item.content || item.text || ""}
              </p>
            </article>
          ))}
        </div>
      </main>
    </div>
  );
}