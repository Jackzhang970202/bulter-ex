#!/usr/bin/env node
/**
 * UserPromptSubmit hook: inject reviewed experience rules into every turn.
 *
 * The hook is intentionally fail-open: if the local service is unavailable,
 * it prints nothing and the agent continues without extra context.
 */
let raw = "";
process.stdin.setEncoding("utf8");
process.stdin.on("data", (chunk) => {
  raw += chunk;
});
process.stdin.on("end", async () => {
  try {
    const payload = raw.trim() ? JSON.parse(raw) : {};
    const workspace = payload.cwd || payload.workspace || process.cwd();
    const base = process.env.KNOWLENS_SERVICE_URL || "http://127.0.0.1:8633";
    const url =
      base +
      "/api/experience/context?workspace=" +
      encodeURIComponent(workspace) +
      "&scope=workspace";
    const response = await fetch(url, { signal: AbortSignal.timeout(2500) });
    if (!response.ok) return;
    const data = await response.json();
    const text = String(data.text || "").trim();
    if (!text) return;
    process.stdout.write(
      JSON.stringify({
        hookSpecificOutput: {
          hookEventName: "UserPromptSubmit",
          additionalContext: text,
        },
      }),
    );
  } catch {
    // fail open
  }
});