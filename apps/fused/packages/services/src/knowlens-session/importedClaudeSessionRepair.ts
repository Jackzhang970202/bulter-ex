import type { KnowLensSessionStateSnapshot } from "@knowlens/shared";
import { createServiceLogger } from "#src/logger/serviceLogger.js";
import { repairImportedClaudeSessionSnapshot } from "#src/session/claude-native/importedClaudeHistoryRepair.js";
import type { IKnowLensAgentService } from "#src/knowlens-agent/knowlensAgent.js";
import type {
  KnowLensSessionReadParams,
  KnowLensSessionResumeParams,
} from "#src/knowlens-session/knowlensSession.js";

const logger = createServiceLogger("knowlens-session-service");

export async function repairEmptyImportedClaudeSessionSnapshot(params: {
  agentService: IKnowLensAgentService;
  snapshot: KnowLensSessionStateSnapshot;
  target: KnowLensSessionResumeParams | KnowLensSessionReadParams;
}): Promise<KnowLensSessionStateSnapshot> {
  const repaired = await repairImportedClaudeSessionSnapshot({
    snapshot: params.snapshot,
    target: {
      workspacePath: params.target.workspacePath,
      workspaceIdentity: params.target.workspaceIdentity,
      taskId: params.target.sessionId,
      ...("mcpServers" in params.target && params.target.mcpServers
        ? { mcpServers: params.target.mcpServers }
        : {}),
    },
    createSession: (input) => params.agentService.createSession(input),
    onRepair: (history) => {
      logger.warn(
        undefined,
        `[knowlens-session-service] Claude 导入 session 历史异常，按 ${history.source} 回填 taskId=${params.target.sessionId}`,
      );
    },
  });
  return repaired ?? params.snapshot;
}
