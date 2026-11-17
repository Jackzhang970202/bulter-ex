import { useKnowLensStoreWithDefault } from "@/store/StoreProvider.js";

export function useIsOfficeMode(): boolean {
  return useKnowLensStoreWithDefault((state) => state.interfaceMode === "office", false);
}
