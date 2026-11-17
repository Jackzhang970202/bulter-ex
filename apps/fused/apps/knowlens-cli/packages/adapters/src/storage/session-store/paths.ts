import { homedir } from "node:os";
import { join } from "node:path";

export function getDefaultSessionDbPath(): string {
  // Respect the app data root injected by the desktop host; fall back to the
  // historical home directory only when the CLI runs standalone.
  const baseDir = process.env.KNOWLENS_DATA_BASE_DIR?.trim() || homedir();
  return join(baseDir, "cli", "db", "db.sqlite");
}
