import { useCallback, useEffect, useState } from "react";
import { experienceQuery, knowlensRequest } from "./client.js";

interface Candidate {
  id: string;
  kind: string;
  statement: string;
  times_seen: number;
}

interface Rule {
  id: number;
  statement: string;
  ex_bad?: string;
  ex_good?: string;
}

interface DigestInfo {
  current?: { ver: number; bytes: number; content: string } | null;
}

type Tab = "candidates" | "rules" | "digest" | "settings";

const TABS: Array<{ id: Tab; label: string }> = [
  { id: "candidates", label: "候选" },
  { id: "rules", label: "规则" },
  { id: "digest", label: "发行版" },
  { id: "settings", label: "设置" },
];

export function ExperienceCenterPage() {
  const [workspace, setWorkspace] = useState(
    () => localStorage.getItem("knowlens-experience-workspace") || "default",
  );
  const [scope, setScope] = useState<"workspace" | "global">(
    () => (localStorage.getItem("knowlens-experience-scope") as "workspace" | "global") || "workspace",
  );
  const [tab, setTab] = useState<Tab>("candidates");
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [rules, setRules] = useState<Rule[]>([]);
  const [digest, setDigest] = useState<DigestInfo>({});
  const [autoExtract, setAutoExtract] = useState(false);
  const [statement, setStatement] = useState("");
  const [error, setError] = useState("");

  const query = experienceQuery(workspace, scope);

  const refresh = useCallback(async () => {
    setError("");
    try {
      const [cand, rule, dig, settings] = await Promise.all([
        knowlensRequest<{ items: Candidate[] }>("/api/experience/candidates" + query),
        knowlensRequest<{ items: Rule[] }>("/api/experience/rules" + query),
        knowlensRequest<DigestInfo>("/api/experience/digest" + query),
        knowlensRequest<{ settings: { auto_extract: boolean } }>(
          "/api/experience/settings" + query,
        ),
      ]);
      setCandidates(cand.items);
      setRules(rule.items);
      setDigest(dig);
      setAutoExtract(Boolean(settings.settings.auto_extract));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
    }
  }, [query]);

  useEffect(() => {
    localStorage.setItem("knowlens-experience-workspace", workspace);
    localStorage.setItem("knowlens-experience-scope", scope);
    void refresh();
  }, [workspace, scope, refresh]);

  const addCandidate = async () => {
    if (!statement.trim()) return;
    await knowlensRequest("/api/experience/candidates", {
      method: "POST",
      body: { workspace, scope, statement, kind: "rule" },
    });
    setStatement("");
    await refresh();
  };

  const approve = async (id: string) => {
    await knowlensRequest(`/api/experience/candidates/${id}/approve`, {
      method: "POST",
      body: {},
    });
    await refresh();
  };

  const reject = async (id: string) => {
    await knowlensRequest(`/api/experience/candidates/${id}/reject`, { method: "POST" });
    await refresh();
  };

  return (
    <div className="flex h-dvh flex-col bg-background text-foreground">
      <header className="flex flex-wrap items-center gap-3 border-b border-border bg-panel px-6 py-4">
        <h1 className="text-ui-lg font-semibold">经验中心</h1>
        <span className="rounded-full bg-[var(--color-brand-soft,#f6e6dc)] px-2 py-0.5 text-ui-xs">
          {scope === "global" ? "全局" : "工作区"}
        </span>
        <div className="flex-1" />
        <input
          value={workspace}
          onChange={(event) => setWorkspace(event.target.value.trim() || "default")}
          className="h-9 w-56 rounded-lg border border-border bg-card px-3 text-ui sm:w-64"
          placeholder="工作区标识"
        />
        <select
          value={scope}
          onChange={(event) => setScope(event.target.value as "workspace" | "global")}
          className="h-9 rounded-lg border border-border bg-card px-3 text-ui"
        >
          <option value="workspace">工作区</option>
          <option value="global">全局</option>
        </select>
        <button
          type="button"
          onClick={() => void refresh()}
          className="h-9 rounded-lg border border-border px-3 text-ui text-foreground-subtle"
        >
          刷新
        </button>
      </header>

      <div className="flex gap-1 px-6 pt-4">
        {TABS.map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => setTab(item.id)}
            className={
              "rounded-lg px-3 py-1.5 text-ui " +
              (tab === item.id
                ? "bg-[var(--color-brand-soft,#f6e6dc)] text-foreground"
                : "text-foreground-subtle hover:text-foreground")
            }
          >
            {item.label}
          </button>
        ))}
      </div>

      <main className="min-h-0 flex-1 overflow-auto px-6 py-4">
        {error ? (
          <div className="mb-3 rounded-lg border border-[var(--color-destructive)] px-3 py-2 text-ui text-[var(--color-destructive)]">
            {error}
          </div>
        ) : null}

        {tab === "candidates" ? (
          <div className="space-y-3">
            <div className="flex flex-wrap gap-2 rounded-xl border border-border bg-panel p-4">
              <input
                value={statement}
                onChange={(event) => setStatement(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter") void addCandidate();
                }}
                className="h-10 min-w-64 flex-1 rounded-lg border border-border bg-card px-3 text-ui"
                placeholder="记录一条经验/规则候选…"
              />
              <button
                type="button"
                onClick={() => void addCandidate()}
                className="h-10 rounded-lg bg-[var(--color-brand,#c0663f)] px-4 text-ui text-white"
              >
                添加候选
              </button>
            </div>
            {candidates.length === 0 ? (
              <p className="text-ui text-foreground-subtle">暂无待审核候选</p>
            ) : (
              candidates.map((item) => (
                <div
                  key={item.id}
                  className="rounded-xl border border-border bg-panel p-4"
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-ui font-medium">{item.statement}</span>
                    <span className="rounded-full bg-[var(--color-brand-soft,#f6e6dc)] px-2 py-0.5 text-ui-xs">
                      {item.kind}
                    </span>
                    <span className="text-ui-xs text-foreground-subtle">
                      出现 {item.times_seen} 次
                    </span>
                  </div>
                  <div className="mt-3 flex gap-2">
                    <button
                      type="button"
                      onClick={() => void approve(item.id)}
                      className="rounded-lg bg-[var(--color-brand,#c0663f)] px-3 py-1.5 text-ui text-white"
                    >
                      通过
                    </button>
                    <button
                      type="button"
                      onClick={() => void reject(item.id)}
                      className="rounded-lg border border-[var(--color-destructive)] px-3 py-1.5 text-ui text-[var(--color-destructive)]"
                    >
                      拒绝
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        ) : null}

        {tab === "rules" ? (
          <div className="space-y-2">
            {rules.length === 0 ? (
              <p className="text-ui text-foreground-subtle">暂无生效规则</p>
            ) : (
              rules.map((rule) => (
                <div
                  key={rule.id}
                  className="rounded-xl border border-border bg-panel px-4 py-3 text-ui"
                >
                  <span className="mr-2 text-ui-xs text-foreground-subtle">R{rule.id}</span>
                  {rule.statement}
                </div>
              ))
            )}
          </div>
        ) : null}

        {tab === "digest" ? (
          <div className="rounded-xl border border-border bg-panel p-4">
            <div className="mb-2 flex items-center justify-between text-ui">
              <span className="font-medium">当前发行版</span>
              <span className="text-foreground-subtle">
                {digest.current ? `v${digest.current.ver} · ${digest.current.bytes} B` : ""}
              </span>
            </div>
            <pre className="max-h-[60vh] overflow-auto whitespace-pre-wrap rounded-lg bg-background p-3 text-ui-sm">
              {digest.current?.content || "暂无发行版"}
            </pre>
          </div>
        ) : null}

        {tab === "settings" ? (
          <div className="max-w-xl rounded-xl border border-border bg-panel p-4 text-ui">
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={autoExtract}
                onChange={(event) => setAutoExtract(event.target.checked)}
              />
              启用自动抽取（默认关闭）
            </label>
            <p className="mt-2 text-ui-sm text-foreground-subtle">
              自动抽取会在后台调用模型生成候选；关闭时只通过手动添加和反馈生成候选。
            </p>
            <button
              type="button"
              onClick={async () => {
                await knowlensRequest("/api/experience/settings", {
                  method: "POST",
                  body: { workspace, scope, auto_extract: autoExtract },
                });
                await refresh();
              }}
              className="mt-4 rounded-lg bg-[var(--color-brand,#c0663f)] px-4 py-2 text-ui text-white"
            >
              保存设置
            </button>
          </div>
        ) : null}
      </main>
    </div>
  );
}