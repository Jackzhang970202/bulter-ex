import { chmod, mkdir, mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createConfig } from "@knowlens/adapters/config";
import { createNodeSkillAdapter } from "@knowlens/adapters/skills";
import { createSqliteSessionStore } from "@knowlens/adapters/storage";
import type { Logger } from "@knowlens/contracts";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createWorkflowChildSkillPort } from "../src/app/script-workflow-child-runtime.js";
import { resolveStartupPlugins } from "../src/app/startup-marks.js";
import type { KnowLensApp, KnowLensAppOptions } from "../src/app/types.js";
import { setKnowLensPluginEnabled } from "../src/plugins.js";
import { inspectKnowLensSkill, listKnowLensSkills } from "../src/skills.js";
import { StartupTimer } from "../src/startup-logging.js";
import { getSkillReferenceCatalog } from "../src/knowlens-protocol/skill-reference-catalog.js";
import type { KnowLensProtocolAgentServerContext } from "../src/knowlens-protocol/server-types.js";
import { createWorkspaceKnowLensApp } from "../src/knowlens-protocol/workspace-model-runtime.js";
import { createRegistryBackedTestApp } from "./helpers/registry-backed-test-app.js";

const VISUALIZE_PLUGIN_ID = "visualize@knowlens-plugins-official";
const VISUALIZE_SKILL = "visualize:visualize";
const logger = {
  debug() {},
  info() {},
  warn() {},
  error() {},
} as unknown as Logger;

describe("visualize protocol-only skill discovery", () => {
  let root: string;
  let env: NodeJS.ProcessEnv;

  beforeEach(async () => {
    root = await mkdtemp(join(tmpdir(), "knowlens-visualize-gate-"));
    vi.stubEnv("HOME", root);
    vi.stubEnv("USERPROFILE", root);
    env = { KNOWLENS_STORAGE_DIR: join(root, "storage") };
  });

  afterEach(async () => {
    vi.unstubAllEnvs();
    await rm(root, { recursive: true, force: true });
  });

  it.skipIf(process.platform === "win32" || process.getuid?.() === 0)(
    "loads skills with a read-only project config directory",
    async () => {
      const directory = join(root, ".knowlens");
      const configPath = join(directory, "config.json");
      const original = JSON.stringify({
        plugins: { enabledPlugins: { [VISUALIZE_PLUGIN_ID]: true } },
      });
      await mkdir(directory);
      await writeFile(configPath, original);
      await chmod(directory, 0o555);
      try {
        const result = await listKnowLensSkills({
          env,
          skipUserConfig: true,
          includeVisualize: true,
          workingDirectory: root,
        });
        expect(result.skills.some((skill) => skill.pluginId === VISUALIZE_PLUGIN_ID)).toBe(false);
        expect(result.skills.some((skill) => skill.name === "pdf")).toBe(true);
        expect(await readFile(configPath, "utf8")).toBe(original);
      } finally {
        await chmod(directory, 0o700);
      }
    },
  );

  it.each([undefined, false, true])(
    "list and inspect agree with includeVisualize=%s",
    async (includeVisualize) => {
      const userConfigPath = join(root, "config.json");
      await writeFile(
        userConfigPath,
        JSON.stringify({
          plugins: {
            visualizeDefaultOffMigrated: true,
            enabledPlugins: { [VISUALIZE_PLUGIN_ID]: true },
          },
        }),
      );
      const options = { env, includeVisualize, userConfigPath, workingDirectory: root };
      const outcome = await listKnowLensSkills(options);
      expect(outcome.skills.some((skill) => skill.pluginId === VISUALIZE_PLUGIN_ID)).toBe(
        includeVisualize === true,
      );
      expect(outcome.skills.some((skill) => skill.name === "pdf")).toBe(true);
      for (const name of ["visualize", VISUALIZE_SKILL]) {
        if (includeVisualize) {
          const result = await inspectKnowLensSkill({ ...options, name });
          expect(result.skill.metadata.pluginId).toBe(VISUALIZE_PLUGIN_ID);
          expect(result.skill.content).toContain("Inline HTML output contract");
        } else {
          await expect(inspectKnowLensSkill({ ...options, name })).rejects.toThrow("Skill not found:");
        }
      }
    },
  );

  it.each([undefined, false, true])(
    "startup and workflow child agree with includeVisualize=%s",
    async (includeVisualize) => {
      const configResult = createConfig({
        env,
        skipUserConfig: true,
        workingDirectory: root,
        cliOverrides: { plugins: { enabledPlugins: { [VISUALIZE_PLUGIN_ID]: true } } },
      });
      const appOptions = { includeVisualize } as KnowLensAppOptions;
      const plugins = await resolveStartupPlugins({
        cliStorageRoot: join(root, "storage", "cli"),
        configResult,
        env,
        options: appOptions,
        startupTimer: new StartupTimer(logger, {}),
        workingDirectory: root,
      });
      const parentPort = createNodeSkillAdapter({ extraResolvedRoots: plugins.skillRoots });
      const childPort = createWorkflowChildSkillPort({
        appOptions,
        configResult,
        pluginSkillRoots: plugins.skillRoots,
      });
      for (const port of [parentPort, childPort!]) {
        const outcome = await port.discoverSkills({ workingDirectory: root });
        expect(outcome.skills.some((skill) => skill.pluginId === VISUALIZE_PLUGIN_ID)).toBe(
          includeVisualize === true,
        );
        expect(outcome.skills.some((skill) => skill.name === "pdf")).toBe(true);
      }
    },
  );

  it("keeps project skills with the same name available in CLI", async () => {
    const skillDir = join(root, ".agents", "skills", "visualize");
    await mkdir(skillDir, { recursive: true });
    await writeFile(
      join(skillDir, "SKILL.md"),
      "---\nname: visualize\ndescription: Project visualization.\n---\nProject skill.",
    );
    const result = await inspectKnowLensSkill({
      env,
      skipUserConfig: true,
      workingDirectory: root,
      name: "visualize",
    });
    expect(result.skill.metadata.source).toBe("agents");
    expect(result.skill.content).toBe("Project skill.");
  });

  it("does not override explicit plugin disablement in protocol mode", async () => {
    const configPath = join(root, "config.json");
    await writeFile(
      configPath,
      JSON.stringify({ plugins: { enabledPlugins: { [VISUALIZE_PLUGIN_ID]: false } } }),
    );
    const options = {
      env,
      includeVisualize: true,
      userConfigPath: configPath,
      workingDirectory: root,
    };
    const outcome = await listKnowLensSkills(options);
    expect(outcome.skills.some((skill) => skill.pluginId === VISUALIZE_PLUGIN_ID)).toBe(false);
    await expect(inspectKnowLensSkill({ ...options, name: VISUALIZE_SKILL })).rejects.toThrow(
      "Skill not found:",
    );
  });

  it.each([
    { name: "default disabled", plugins: {}, expected: false },
    {
      name: "legacy enabled",
      plugins: { enabledPlugins: { [VISUALIZE_PLUGIN_ID]: true } },
      expected: false,
    },
    {
      name: "explicitly enabled",
      plugins: {
        visualizeDefaultOffMigrated: true,
        enabledPlugins: { [VISUALIZE_PLUGIN_ID]: true },
      },
      expected: true,
    },
    {
      name: "disabled",
      plugins: { enabledPlugins: { [VISUALIZE_PLUGIN_ID]: false } },
      expected: false,
    },
    {
      name: "uninstalled",
      plugins: { suppressedBuiltins: [VISUALIZE_PLUGIN_ID] },
      expected: false,
    },
    { name: "all plugins disabled", plugins: { enabled: false }, expected: false },
  ])("gates model context on the resolved plugin state: $name", async ({ plugins, expected }) => {
    const configPath = join(root, "config.json");
    await writeFile(configPath, JSON.stringify({ plugins }));
    const sessionStore = await createSqliteSessionStore({ dbPath: ":memory:" });
    const requests: string[] = [];
    let app: KnowLensApp | undefined;
    try {
      app = await createRegistryBackedTestApp({
        env: { ...env, KNOWLENS_GEN_UI_OUTPUT_ROOT: join(root, "visualizations") },
        includeVisualize: true,
        userConfigPath: configPath,
        sessionStore,
        runtimeConfig: {
          workingDirectory: root,
          presentationSurface: "knowlens_desktop",
          mcp: { enabled: false },
        },
        modelExecutor: {
          async generateText(request) {
            requests.push(JSON.stringify(request.messages));
            return { text: "ok", finishReason: "stop", usage: {} };
          },
        },
      });
      await app.submitPrompt("hello");
      expect(requests).toHaveLength(1);
      const text = requests[0]!;
      expect(text.includes("### Interactive views")).toBe(expected);
      expect(text.includes("Visualization directory for this session:")).toBe(expected);
      expect(text.includes("This Desktop host supports Gen UI")).toBe(expected);
      expect(text.includes("Widget modelContent may accompany")).toBe(expected);
      expect(text).not.toContain("inline Gen UI is unavailable");
      expect(text).toContain("### Files & URLs");
      expect(text).toContain("### Inline Code Comments");
    } finally {
      await app?.close?.();
      sessionStore.close();
    }
  });

  it("keeps the built-in installed, resets old settings and retains re-enable across discovery", async () => {
    const userConfigPath = join(root, "config.json");
    await writeFile(
      userConfigPath,
      JSON.stringify({ plugins: { enabledPlugins: { [VISUALIZE_PLUGIN_ID]: true } } }),
    );
    const options = { env, includeVisualize: true, userConfigPath, workingDirectory: root };
    expect(
      (await listKnowLensSkills(options)).skills.some(
        (skill) => skill.pluginId === VISUALIZE_PLUGIN_ID,
      ),
    ).toBe(false);
    await setKnowLensPluginEnabled({
      ...options,
      plugin: VISUALIZE_PLUGIN_ID,
      enabled: true,
      scope: "user",
    });
    for (let restart = 0; restart < 2; restart++) {
      expect(
        (await listKnowLensSkills(options)).skills.some(
          (skill) => skill.pluginId === VISUALIZE_PLUGIN_ID,
        ),
      ).toBe(true);
    }
    expect(JSON.parse(await readFile(userConfigPath, "utf8")).plugins).toMatchObject({
      visualizeDefaultOffMigrated: true,
      enabledPlugins: { [VISUALIZE_PLUGIN_ID]: true },
    });
  });

  it.each([false, true])(
    "keeps protocol draft discovery consistent with enabled=%s",
    async (enabled) => {
      if (enabled) {
        await mkdir(join(root, ".knowlens"));
        await writeFile(
          join(root, ".knowlens", "config.json"),
          JSON.stringify({
            plugins: {
              visualizeDefaultOffMigrated: true,
              enabledPlugins: { [VISUALIZE_PLUGIN_ID]: true },
            },
          }),
        );
      }
      const createKnowLensApp = vi.fn(() => ({}) as KnowLensApp);
      const context = {
        deps: { createKnowLensApp, env },
        sessions: new Map(),
      } as unknown as KnowLensProtocolAgentServerContext;
      const workspace = { workspacePath: root, workspaceKey: root };
      await createWorkspaceKnowLensApp(context, workspace, {
        providerRuntimeHeadersPort: {} as KnowLensAppOptions["providerRuntimeHeadersPort"],
      });
      expect(createKnowLensApp).toHaveBeenCalledWith(
        expect.objectContaining({ includeVisualize: true }),
      );
      const catalog = await getSkillReferenceCatalog(context, { workspace });
      expect(catalog.skills.some((skill) => skill.pluginName === "visualize")).toBe(enabled);
    },
  );
});
