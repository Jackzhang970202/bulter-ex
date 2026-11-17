import { describe, expect, it } from "vitest";
import { resolveDefaultEmbeddedSearchBackend } from "../src/app/embedded-search-backend.js";

describe("resolveDefaultEmbeddedSearchBackend", () => {
  it("uses bundled bfs, ugrep, and ripgrep paths by default", () => {
    expect(
      resolveDefaultEmbeddedSearchBackend({
        env: {
          KNOWLENS_BFS_BINARY: "/opt/knowlens/tools/bfs/bfs",
          KNOWLENS_RG_BINARY: "/opt/knowlens/tools/ripgrep/rg",
          KNOWLENS_UGREP_BINARY: "/opt/knowlens/tools/ugrep/ugrep",
        },
      }),
    ).toEqual({
      kind: "native-binaries",
      findCommand: "/opt/knowlens/tools/bfs/bfs",
      grepCommand: "/opt/knowlens/tools/ugrep/ugrep",
      rgCommand: "/opt/knowlens/tools/ripgrep/rg",
    });
  });

  it("falls back to bfs, ugrep, and rg command names when bundled paths are unavailable", () => {
    expect(resolveDefaultEmbeddedSearchBackend({ env: {} })).toEqual({
      kind: "native-binaries",
      findCommand: "bfs",
      grepCommand: "ugrep",
      rgCommand: "rg",
    });
  });

  it("preserves the explicit internal CLI compatibility override", () => {
    expect(
      resolveDefaultEmbeddedSearchBackend({
        env: { KNOWLENS_EMBEDDED_SEARCH_COMMAND: "/tmp/knowlens-test" },
      }),
    ).toEqual({
      kind: "internal-cli",
      command: "/tmp/knowlens-test",
      args: ["__internal-search"],
    });
  });
});
