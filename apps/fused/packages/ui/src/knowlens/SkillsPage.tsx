import { useCallback, useEffect, useState } from "react";
import { knowlensRequest } from "./client.js";

interface SkillItem {
  id: string;
  name: string;
  title?: string;
  description?: string;
  category?: string;
  repo?: string;
}

interface InstalledSkill {
  slug: string;
  path: string;
}

export function SkillsPage() {
  const [query, setQuery] = useState("");
  const [items, setItems] = useState<SkillItem[]>([]);
  const [total, setTotal] = useState(0);
  const [installed, setInstalled] = useState<InstalledSkill[]>([]);
  const [loading, setLoading] = useState(false);
  const [installing, setInstalling] = useState<string>("");
  const [error, setError] = useState("");

  const loadInstalled = useCallback(async () => {
    const result = await knowlensRequest<{ items: InstalledSkill[] }>(
      "/api/knowlens-skills/installed",
    );
    setInstalled(result.items || []);
  }, []);

  const search = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const result = await knowlensRequest<{ total: number; items: SkillItem[] }>(
        "/api/knowlens-skills/catalog?q=" +
          encodeURIComponent(query.trim()) +
          "&limit=120",
      );
      setTotal(result.total);
      setItems(result.items || []);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
    } finally {
      setLoading(false);
    }
  }, [query]);

  useEffect(() => {
    void loadInstalled().catch(() => undefined);
    void search();
  }, [loadInstalled, search]);

  const install = async (id: string) => {
    setInstalling(id);
    try {
      await knowlensRequest("/api/knowlens-skills/install", {
        method: "POST",
        body: { id },
      });
      await loadInstalled();
    } finally {
      setInstalling("");
    }
  };

  return (
    <div className="flex h-dvh flex-col bg-background text-foreground">
      <header className="border-b border-border bg-panel px-6 py-5">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-ui-lg font-semibold">技能市场</h1>
          <span className="rounded-full bg-[var(--color-brand-soft,#f6e6dc)] px-2 py-0.5 text-ui-xs">
            {total} 个技能
          </span>
          <div className="flex-1" />
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") void search();
            }}
            className="h-10 w-72 rounded-lg border border-border bg-card px-3 text-ui"
            placeholder="搜索技能名称、描述、分类…"
          />
          <button
            type="button"
            onClick={() => void search()}
            className="h-10 rounded-lg bg-[var(--color-brand,#c0663f)] px-4 text-ui text-white"
          >
            搜索
          </button>
        </div>
        <p className="mt-2 text-ui-sm text-foreground-subtle">
          安装后写入 ~/.knowlens/skills，后续会话可直接使用。
          {installed.length ? ` 已安装 ${installed.length} 个。` : ""}
        </p>
      </header>
      <main className="min-h-0 flex-1 overflow-auto px-6 py-5">
        {error ? (
          <div className="mb-4 rounded-lg border border-[var(--color-destructive)] px-3 py-2 text-ui text-[var(--color-destructive)]">
            {error}
          </div>
        ) : null}
        {loading ? <p className="text-ui text-foreground-subtle">加载中…</p> : null}
        <div className="grid grid-cols-[repeat(auto-fill,minmax(320px,1fr))] gap-3">
          {items.map((item) => {
            const isInstalled = installed.some((entry) => entry.slug === item.name);
            return (
              <article
                key={item.id}
                className="flex flex-col gap-2 rounded-xl border border-border bg-panel p-4"
              >
                <div className="flex items-center justify-between gap-2">
                  <b className="text-ui">{item.title || item.name}</b>
                  <span className="rounded-full bg-[var(--color-brand-soft,#f6e6dc)] px-2 py-0.5 text-ui-xs">
                    {item.category || "skill"}
                  </span>
                </div>
                <p className="line-clamp-3 text-ui-sm text-foreground-subtle">
                  {item.description || ""}
                </p>
                <div className="mt-auto flex items-center justify-between gap-2">
                  <span className="truncate text-ui-xs text-foreground-subtle">
                    {item.repo || ""}
                  </span>
                  <button
                    type="button"
                    disabled={isInstalled || installing === item.id}
                    onClick={() => void install(item.id)}
                    className="rounded-lg bg-[var(--color-brand,#c0663f)] px-3 py-1.5 text-ui text-white disabled:opacity-60"
                  >
                    {isInstalled ? "已安装" : installing === item.id ? "安装中…" : "安装"}
                  </button>
                </div>
              </article>
            );
          })}
        </div>
      </main>
    </div>
  );
}