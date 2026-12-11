import { useCallback, useEffect, useState } from "react";
import { Database, LoaderCircle, Plus, RefreshCw, Trash2 } from "lucide-react";
import type {
  KnowLensDataSource,
  KnowLensDataSourceInput,
} from "@knowlens/shared";
import { Button } from "@/components/ui/button.js";
import { usePlatform } from "@/hooks/usePlatform.js";

const EMPTY_FORM: KnowLensDataSourceInput = {
  name: "",
  dialect: "postgres",
  host: "",
  port: 5432,
  database: "",
  schema_name: "",
  username: "",
  password: "",
  options: {},
};

const STATUS_LABEL: Record<string, string> = {
  ok: "已连接",
  error: "连接失败",
  untested: "未测试",
};

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

export function DataSourcesSettingsSection() {
  const platform = usePlatform();
  const service = platform.knowLensDataSources;
  const [items, setItems] = useState<KnowLensDataSource[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [formOpen, setFormOpen] = useState(false);
  const [editingId, setEditingId] = useState("");
  const [form, setForm] = useState<KnowLensDataSourceInput>(EMPTY_FORM);
  const [busy, setBusy] = useState("");
  const [notice, setNotice] = useState("");

  const load = useCallback(async () => {
    if (!service) return;
    setLoading(true);
    setError("");
    try {
      setItems(await service.list());
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setLoading(false);
    }
  }, [service]);

  useEffect(() => {
    void load();
  }, [load]);

  if (!service) {
    return (
      <div className="text-ui text-foreground-subtle">
        当前客户端不支持本地数据源管理。
      </div>
    );
  }

  const openCreate = () => {
    setEditingId("");
    setForm(EMPTY_FORM);
    setFormOpen(true);
    setNotice("");
    setError("");
  };

  const openEdit = (item: KnowLensDataSource) => {
    setEditingId(item.id);
    setForm({
      name: item.name,
      dialect: item.dialect,
      host: item.host,
      port: item.port,
      database: item.database,
      schema_name: item.schema_name || "",
      username: item.username || "",
      password: "",
      options: {},
    });
    setFormOpen(true);
    setNotice("");
    setError("");
  };

  const save = async () => {
    setBusy("save");
    setError("");
    setNotice("");
    try {
      const payload: KnowLensDataSourceInput = {
        ...form,
        port: Number(form.port),
        options: form.options ?? {},
      };
      if (!payload.password) delete payload.password;
      if (editingId) await service.update(editingId, payload);
      else await service.create(payload);
      setFormOpen(false);
      setNotice(editingId ? "数据源已更新" : "数据源已保存，请抓取元数据");
      await load();
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusy("");
    }
  };

  const test = async (item: KnowLensDataSource) => {
    setBusy(`test:${item.id}`);
    setError("");
    try {
      const result = await service.test(item.id);
      setNotice(`连接成功：${String(result.version || "").slice(0, 80)}`);
      await load();
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusy("");
    }
  };

  const introspect = async (item: KnowLensDataSource) => {
    setBusy(`introspect:${item.id}`);
    setError("");
    try {
      const result = await service.introspect(item.id);
      setNotice(`元数据已抓取：${result.tables} 张表`);
      await load();
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusy("");
    }
  };

  const remove = async (item: KnowLensDataSource) => {
    if (!window.confirm(`删除数据源「${item.name}」？`)) return;
    setBusy(`remove:${item.id}`);
    setError("");
    try {
      await service.remove(item.id);
      setNotice("数据源已删除");
      await load();
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusy("");
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 className="text-ui-lg font-semibold">数据源</h2>
          <p className="mt-1 text-ui-sm text-foreground-subtle">
            配置数据库连接后，可在对话输入框的「＋ → 数据源」中选择并直接问数。
          </p>
        </div>
        <Button type="button" size="sm" onClick={openCreate}>
          <Plus className="mr-1 size-3.5" />
          新建数据源
        </Button>
      </div>

      {error ? (
        <div className="rounded-lg border border-destructive/40 bg-destructive/5 px-3 py-2 text-ui-sm text-destructive">
          {error}
        </div>
      ) : null}
      {notice ? (
        <div className="rounded-lg border border-border bg-card px-3 py-2 text-ui-sm text-foreground-subtle">
          {notice}
        </div>
      ) : null}

      <div className="overflow-hidden rounded-xl border border-border bg-card">
        <div className="flex items-center gap-2 border-b border-border px-4 py-3 text-ui-sm text-foreground-subtle">
          <Database className="size-4" />
          已配置的数据源
          <span className="ml-auto">
            {loading ? <LoaderCircle className="size-3.5 animate-spin" /> : `${items.length} 个`}
          </span>
        </div>
        {items.length === 0 && !loading ? (
          <div className="px-4 py-8 text-center text-ui text-foreground-subtle">
            还没有数据源。点击右上角「新建数据源」开始。
          </div>
        ) : null}
        {items.map((item) => (
          <div
            key={item.id}
            className="flex flex-wrap items-center gap-3 border-b border-border px-4 py-3 last:border-b-0"
          >
            <Database className="size-4 shrink-0 text-foreground-subtle" />
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="truncate text-ui font-medium">{item.name}</span>
                <span className="rounded bg-surface px-1.5 py-0.5 text-ui-sm text-foreground-subtle">
                  {item.dialect === "mysql" ? "MySQL" : "PostgreSQL"}
                </span>
                <span className="text-ui-sm text-foreground-subtle">
                  {STATUS_LABEL[item.status] || item.status}
                </span>
              </div>
              <div className="mt-0.5 truncate text-ui-sm text-foreground-subtle">
                {item.host}:{item.port} / {item.database}
                {item.schema_name ? ` · ${item.schema_name}` : ""}
                {item.table_count ? ` · ${item.table_count} 张表` : ""}
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={busy !== ""}
                onClick={() => void test(item)}
              >
                {busy === `test:${item.id}` ? "测试中…" : "测试"}
              </Button>
              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={busy !== ""}
                onClick={() => void introspect(item)}
              >
                {busy === `introspect:${item.id}` ? "抓取中…" : "抓取元数据"}
              </Button>
              <Button
                type="button"
                size="sm"
                variant="ghost"
                disabled={busy !== ""}
                onClick={() => openEdit(item)}
              >
                编辑
              </Button>
              <Button
                type="button"
                size="sm"
                variant="ghost"
                disabled={busy !== ""}
                onClick={() => void remove(item)}
              >
                <Trash2 className="size-3.5" />
              </Button>
            </div>
          </div>
        ))}
      </div>

      {formOpen ? (
        <div className="rounded-xl border border-border bg-card p-4">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-ui font-semibold">{editingId ? "编辑数据源" : "新建数据源"}</h3>
            <Button type="button" size="sm" variant="ghost" onClick={() => setFormOpen(false)}>
              取消
            </Button>
          </div>
          <div className="grid gap-3 md:grid-cols-2">
            <label className="space-y-1 text-ui-sm">
              <span>名称</span>
              <input
                className="h-9 w-full rounded-md border border-border bg-background px-3"
                value={form.name}
                onChange={(event) => setForm({ ...form, name: event.target.value })}
              />
            </label>
            <label className="space-y-1 text-ui-sm">
              <span>类型</span>
              <select
                className="h-9 w-full rounded-md border border-border bg-background px-3"
                value={form.dialect}
                onChange={(event) =>
                  setForm({
                    ...form,
                    dialect: event.target.value,
                    port: event.target.value === "mysql" ? 3306 : 5432,
                  })
                }
              >
                <option value="postgres">PostgreSQL</option>
                <option value="mysql">MySQL</option>
              </select>
            </label>
            <label className="space-y-1 text-ui-sm">
              <span>Host</span>
              <input
                className="h-9 w-full rounded-md border border-border bg-background px-3"
                value={form.host}
                onChange={(event) => setForm({ ...form, host: event.target.value })}
              />
            </label>
            <label className="space-y-1 text-ui-sm">
              <span>端口</span>
              <input
                type="number"
                className="h-9 w-full rounded-md border border-border bg-background px-3"
                value={form.port}
                onChange={(event) => setForm({ ...form, port: Number(event.target.value) })}
              />
            </label>
            <label className="space-y-1 text-ui-sm">
              <span>数据库</span>
              <input
                className="h-9 w-full rounded-md border border-border bg-background px-3"
                value={form.database}
                onChange={(event) => setForm({ ...form, database: event.target.value })}
              />
            </label>
            <label className="space-y-1 text-ui-sm">
              <span>Schema</span>
              <input
                className="h-9 w-full rounded-md border border-border bg-background px-3"
                value={form.schema_name || ""}
                onChange={(event) => setForm({ ...form, schema_name: event.target.value })}
              />
            </label>
            <label className="space-y-1 text-ui-sm">
              <span>用户名</span>
              <input
                className="h-9 w-full rounded-md border border-border bg-background px-3"
                value={form.username}
                onChange={(event) => setForm({ ...form, username: event.target.value })}
              />
            </label>
            <label className="space-y-1 text-ui-sm">
              <span>密码</span>
              <input
                type="password"
                className="h-9 w-full rounded-md border border-border bg-background px-3"
                placeholder={editingId ? "留空表示不修改" : ""}
                value={form.password || ""}
                onChange={(event) => setForm({ ...form, password: event.target.value })}
              />
            </label>
          </div>
          <div className="mt-3 flex items-center justify-end gap-2">
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={busy !== ""}
              onClick={() => void load()}
            >
              <RefreshCw className="mr-1 size-3.5" />
              刷新列表
            </Button>
            <Button type="button" size="sm" disabled={busy !== ""} onClick={() => void save()}>
              {busy === "save" ? "保存中…" : "保存"}
            </Button>
          </div>
          <p className="mt-2 text-ui-sm text-foreground-subtle">
            保存后点击列表里的「测试」和「抓取元数据」即可在对话中使用。
          </p>
        </div>
      ) : null}
    </div>
  );
}