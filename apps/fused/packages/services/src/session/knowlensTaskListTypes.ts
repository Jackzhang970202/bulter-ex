import type { WorkspacePurpose, KnowLensTaskMeta } from "@knowlens/shared";

export type KnowLensTaskListKind = "pinned" | "archived" | "timeline" | "active";
export type KnowLensTaskListSortBy = "created" | "updated";

export interface KnowLensTaskListWorkspaceScope {
  workspacePath: string;
  workspaceIdentity?: string;
  workspacePurpose?: WorkspacePurpose;
}

export interface KnowLensTaskListQuery {
  kind: KnowLensTaskListKind | "all";
  /** host 由存储 owner 确定全部范围，不接受 UI 已打开工作区作为历史目录。 */
  workspaceScopes: KnowLensTaskListWorkspaceScope[] | "host";
  sortBy: KnowLensTaskListSortBy;
  search?: string;
  limit?: number;
  /** 只返回这些会话（例如分享管理按来源会话 ID 解析跳转目标）；空数组返回空结果。 */
  taskIds?: readonly string[];
}

export type KnowLensTaskListItem = KnowLensTaskMeta & {
  searchSnippet?: string;
  searchSnippets?: string[];
};

export interface KnowLensTaskListResult {
  items: KnowLensTaskListItem[];
  total: number;
  hasMore: boolean;
}

export interface KnowLensWorkspaceEventSubscriptionParams {
  workspacePath: string;
  workspaceIdentity?: string;
}
