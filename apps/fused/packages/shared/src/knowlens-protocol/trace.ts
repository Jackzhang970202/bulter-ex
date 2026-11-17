import { z } from "zod";

export const knowlensProtocolTraceSchema = z
  .object({
    traceId: z.string().min(1).optional(),
    parentId: z.string().min(1).optional(),
    spanId: z.string().min(1).optional(),
    traceparent: z.string().min(1).optional(),
  })
  .strict();
export type KnowLensProtocolTrace = z.infer<typeof knowlensProtocolTraceSchema>;
