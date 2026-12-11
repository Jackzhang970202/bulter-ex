import { useEffect, useState } from "react";
import { Database, LoaderCircle } from "lucide-react";
import type { KnowLensDataSource } from "@knowlens/shared";
import { Button } from "@/components/ui/button.js";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog.js";
import { usePlatform } from "@/hooks/usePlatform.js";

export function DataSourcePickerDialog({
  open,
  onOpenChange,
  onSelect,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSelect: (source: KnowLensDataSource) => void;
}) {
  const platform = usePlatform();
  const service = platform.knowLensDataSources;
  const [items, setItems] = useState<KnowLensDataSource[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!open || !service) return;
    let cancelled = false;
    setLoading(true);
    setError("");
    void service
      .list()
      .then((result) => {
        if (!cancelled) setItems(result);
      })
      .catch((caught: unknown) => {
        if (!cancelled) setError(caught instanceof Error ? caught.message : String(caught));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [open, service]);

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>选择数据源</DialogTitle>
          <DialogDescription>
            选中的数据库会绑定到当前对话；之后直接提问即可问数。
          </DialogDescription>
        </DialogHeader>
        {!service ? (
          <p className="text-ui text-foreground-subtle">当前客户端不支持数据源。</p>
        ) : (
          <div className="space-y-2">
            {error ? <p className="text-ui-sm text-destructive">{error}</p> : null}
            {loading ? (
              <div className="flex items-center gap-2 py-4 text-ui-sm text-foreground-subtle">
                <LoaderCircle className="size-4 animate-spin" />
                读取数据源…
              </div>
            ) : null}
            {!loading && items.length === 0 && !error ? (
              <div className="rounded-lg border border-border px-3 py-4 text-ui-sm text-foreground-subtle">
                还没有数据源。请先到「设置 → 数据源」新建并抓取元数据。
              </div>
            ) : null}
            {items.map((item) => (
              <button
                key={item.id}
                type="button"
                className="flex w-full items-center gap-3 rounded-lg border border-border px-3 py-2 text-left hover:bg-accent"
                onClick={() => {
                  onSelect(item);
                  onOpenChange(false);
                }}
              >
                <Database className="size-4 shrink-0 text-foreground-subtle" />
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-ui font-medium">{item.name}</span>
                  <span className="block truncate text-ui-sm text-foreground-subtle">
                    {item.dialect === "mysql" ? "MySQL" : "PostgreSQL"} · {item.host}:
                    {item.port} / {item.database}
                    {item.table_count ? ` · ${item.table_count} 张表` : ""}
                  </span>
                </span>
                <span className="text-ui-sm text-foreground-subtle">
                  {item.status === "ok" ? "已连接" : item.status === "error" ? "连接失败" : "未测试"}
                </span>
              </button>
            ))}
            <div className="flex justify-end pt-2">
              <Button type="button" variant="ghost" size="sm" onClick={() => onOpenChange(false)}>
                取消
              </Button>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}