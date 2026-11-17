import {
  type KnowLensProvider,
} from "@knowlens/shared";

const BOT_NATIVE_MODEL_PROVIDER_PREFIX = "native:";

export function resolveTaskModel(model: string | undefined): string | undefined {
  return model && model !== "default" ? model : undefined;
}

export function getNativeModelProviderId(knowlensProvider: KnowLensProvider): string {
  return `${BOT_NATIVE_MODEL_PROVIDER_PREFIX}${knowlensProvider}`;
}
