import type { Event, IDisposable } from "@knowlens/rpc";
import type { KnowLensProtocolMessage } from "@knowlens/shared";

export type KnowLensProtocolTransportKind = "stdio" | "websocket" | "memory";

export interface KnowLensProtocolTransportClosedEvent {
  code?: number | null;
  signal?: NodeJS.Signals | null;
  reason?: string;
}

export interface KnowLensProtocolTransport extends IDisposable {
  readonly kind: KnowLensProtocolTransportKind;
  readonly onMessage: Event<KnowLensProtocolMessage>;
  readonly onClose: Event<KnowLensProtocolTransportClosedEvent>;
  send(message: KnowLensProtocolMessage): Promise<void>;
  disposeAndWait?(options?: { deadlineAtMs?: number }): Promise<void>;
}
