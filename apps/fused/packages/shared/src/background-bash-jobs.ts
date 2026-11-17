import {
  collectVisibleKnowLensBackgroundTaskControlItems,
  getKnowLensBackgroundTaskControlItemElapsedMs,
  isActiveKnowLensBackgroundTaskControlItem,
  parseKnowLensBackgroundTaskControlItems,
  type KnowLensBackgroundTaskControlItem,
  type KnowLensBackgroundTaskControlStatus,
} from "./background-task-controls.js";

export type KnowLensBackgroundBashJobStatus = KnowLensBackgroundTaskControlStatus;
export type KnowLensBackgroundBashJob = KnowLensBackgroundTaskControlItem & {
  taskKind: "bash";
};

export function parseKnowLensBackgroundBashJobs(value: unknown): KnowLensBackgroundBashJob[] {
  return parseKnowLensBackgroundTaskControlItems(value).filter(isBackgroundBashJob);
}

export function isActiveKnowLensBackgroundBashJob(job: KnowLensBackgroundBashJob): boolean {
  return isActiveKnowLensBackgroundTaskControlItem(job);
}

export function getKnowLensBackgroundBashJobElapsedMs(
  job: KnowLensBackgroundBashJob,
  now = Date.now(),
): number {
  return getKnowLensBackgroundTaskControlItemElapsedMs(job, now);
}

export function collectVisibleKnowLensBackgroundBashJobs(
  jobs: readonly KnowLensBackgroundBashJob[],
  now = Date.now(),
  thresholdMs = 30_000,
): Array<KnowLensBackgroundBashJob & { elapsedMs: number }> {
  return collectVisibleKnowLensBackgroundTaskControlItems(jobs, now, thresholdMs) as Array<
    KnowLensBackgroundBashJob & { elapsedMs: number }
  >;
}

function isBackgroundBashJob(job: KnowLensBackgroundTaskControlItem): job is KnowLensBackgroundBashJob {
  return job.taskKind === "bash";
}
