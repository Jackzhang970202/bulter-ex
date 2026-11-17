import {
  KNOWLENS_AGENT_PROVIDER,
  KNOWLENS_COMMAND_AGENT_SOURCES,
  type KnowLensProvider,
  type CommandAgentSource,
} from "@knowlens/shared";

export const COMMAND_AGENT_SOURCES = [
  ...KNOWLENS_COMMAND_AGENT_SOURCES,
] as const satisfies readonly CommandAgentSource[];

export const COMMAND_AGENT_SOURCE_META: Record<
  CommandAgentSource,
  {
    labelId: string;
    provider: KnowLensProvider;
    pathHint: string;
  }
> = {
  knowlensAgent: {
    labelId: "settings.commands.source.knowlensAgent",
    pathHint: "~/.knowlens/commands",
    provider: KNOWLENS_AGENT_PROVIDER,
  },
};
