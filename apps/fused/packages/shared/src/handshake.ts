export interface HelloMessage {
  type: "knowlens-hello";
  version: string;
  platform: string;
  arch: string;
  pid: number;
}

export interface HelloAckMessage {
  type: "knowlens-hello-ack";
  version: string;
  clientId: string;
}
