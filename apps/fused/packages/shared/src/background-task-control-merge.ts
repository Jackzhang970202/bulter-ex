import type { KnowLensBackgroundTaskControlItem } from "./background-task-controls.js";

export function mergeKnowLensBackgroundTaskControlItems(
  current: readonly KnowLensBackgroundTaskControlItem[],
  updates: readonly KnowLensBackgroundTaskControlItem[],
): KnowLensBackgroundTaskControlItem[] {
  const jobsById = new Map(current.map((job) => [job.jobId, job] as const));
  for (const job of updates) {
    jobsById.set(job.jobId, job);
  }
  return Array.from(jobsById.values());
}
