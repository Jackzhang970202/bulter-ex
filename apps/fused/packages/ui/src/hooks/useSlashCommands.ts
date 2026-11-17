/**
 * KnowLens Agent Slash Commands 便捷 hook
 *
 * 返回当前 workspace 下 Agent 广播的可用 slash commands 列表。
 */
import { useKnowLensSessionStore, selectWorkspaceKnowLensState } from "../store/knowlensSessionStore.js";

export function useSlashCommands(workspacePath: string, workspaceIdentity?: string) {
  return useKnowLensSessionStore(
    (state) => selectWorkspaceKnowLensState(state, workspacePath, workspaceIdentity).slashCommands,
  );
}
