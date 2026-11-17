import type { KnowLensSessionStateSnapshot } from "@knowlens/shared";
import type {
  KnowLensSessionWorkspaceTarget,
  KnowLensTaskTarget,
} from "#src/knowlens-session/knowlensSession.js";

function getWorkspaceKey(target: KnowLensSessionWorkspaceTarget): string {
  return target.workspaceIdentity?.trim() || target.workspacePath;
}

function getSessionScopedKey(target: KnowLensTaskTarget): string {
  return `${getWorkspaceKey(target)}\0${target.sessionId}`;
}

export function createKnowLensDeferredDraftRegistry() {
  const sessionKeys = new Set<string>();

  return {
    remember(params: KnowLensSessionWorkspaceTarget, snapshot: KnowLensSessionStateSnapshot): void {
      sessionKeys.add(
        getSessionScopedKey({
          workspacePath: snapshot.session.workspace.workspacePath,
          workspaceIdentity:
            snapshot.session.workspace.workspaceIdentity ?? params.workspaceIdentity,
          sessionId: snapshot.session.sessionId,
        }),
      );
    },

    has(target: KnowLensTaskTarget): boolean {
      return sessionKeys.has(getSessionScopedKey(target));
    },

    forget(target: KnowLensTaskTarget): void {
      sessionKeys.delete(getSessionScopedKey(target));
    },
  };
}
