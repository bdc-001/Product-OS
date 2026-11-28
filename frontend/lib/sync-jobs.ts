/**
 * The jobs of "Sync everything" (pipeline `daily-sync`, docs/sync-pipeline.md), as GET /api/pipelines sends them.
 * Settings → Pipelines → Sync shows one row per job; the catalog hides these pipelines because the panel shows them.
 *
 * Loop sets the run order (people never reorder the list), so these helpers keep the server's order. An older API
 * sends only `sync_components`: those jobs, all included, and nothing to add.
 *
 * Pure functions with no runtime imports, so tests/sync-jobs.test.cjs can run them directly.
 */
import type { Pipeline, PipelinesResponse, SyncJob } from "@/lib/platform";

/** The pipeline that runs the list. */
export const SYNC_EVERYTHING = "daily-sync";

/** What these rules read from GET /api/pipelines. */
export type SyncSource = Partial<Pick<PipelinesResponse, "pipelines" | "sync_everything" | "sync_components" | "can_edit">>;

/** A job of the list with its pipeline from the catalog. */
export type SyncRow = SyncJob & { pipeline: Pipeline };

/** The jobs in Sync everything, included or not, in the server's order (Loop's run order). */
export function syncJobs(source: SyncSource | null | undefined): SyncJob[] {
  if (!source) return [];
  const listed: SyncJob[] = source.sync_everything
    ? source.sync_everything.jobs.map((job) => ({ id: job.id, included: job.included === true }))
    : (source.sync_components || []).map((id) => ({ id, included: true }));
  const seen = new Set<string>();
  return listed.filter((job) => {
    if (seen.has(job.id)) return false;
    seen.add(job.id);
    return true;
  });
}

/** The ids in Sync everything, included or not. The catalog shows these pipelines in the Sync panel, not as cards. */
export function syncJobIds(source: SyncSource | null | undefined): string[] {
  return syncJobs(source).map((job) => job.id);
}

/** The ids that can still join Sync everything, in run order. An older API offers none. */
export function addableJobs(source: SyncSource | null | undefined): string[] {
  const listed = new Set(syncJobIds(source));
  return (source?.sync_everything?.addable || []).filter((id, index, all) => !listed.has(id) && all.indexOf(id) === index);
}

function catalog(source: SyncSource | null | undefined): Map<string, Pipeline> {
  return new Map((source?.pipelines || []).map((pipeline) => [pipeline.id, pipeline]));
}

/** Each job with its pipeline, in order. A job that the catalog does not show is left out. */
export function syncRows(source: SyncSource | null | undefined): SyncRow[] {
  const byId = catalog(source);
  return syncJobs(source).flatMap((job) => {
    const pipeline = byId.get(job.id);
    return pipeline ? [{ ...job, pipeline }] : [];
  });
}

/** The pipelines that can still join, in run order. */
export function addablePipelines(source: SyncSource | null | undefined): Pipeline[] {
  const byId = catalog(source);
  return addableJobs(source).flatMap((id) => {
    const pipeline = byId.get(id);
    return pipeline ? [pipeline] : [];
  });
}

/** Whether this person can add, remove, include and exclude jobs: they may change pipelines and the API has the list. */
export function canChangeSyncJobs(source: SyncSource | null | undefined): boolean {
  return Boolean(source?.can_edit && source.sync_everything);
}

/** True when the list has jobs but none is included: Sync everything then does nothing. */
export function noJobIncluded(jobs: SyncJob[]): boolean {
  return jobs.length > 0 && jobs.every((job) => !job.included);
}

/** Every sync job shown in the panel's daily schedules, in Loop's run order: the jobs in Sync everything and the ones
 * that can join. An older API without `order` gives the jobs, then the addable ones. */
export function scheduleJobIds(source: SyncSource | null | undefined): string[] {
  const order = source?.sync_everything?.order;
  const ids = order && order.length ? order : [...syncJobIds(source), ...addableJobs(source)];
  return ids.filter((id, index) => ids.indexOf(id) === index);
}

/** The pipelines of the daily schedules, in order. A job the catalog does not show is left out. */
export function schedulePipelines(source: SyncSource | null | undefined): Pipeline[] {
  const byId = catalog(source);
  return scheduleJobIds(source).flatMap((id) => {
    const pipeline = byId.get(id);
    return pipeline ? [pipeline] : [];
  });
}

/** Minutes after midnight of a schedule that runs at one time of day ("m h * * *", "m h * * 1-5"), else null. */
export function dailyMinutes(schedule: string | null | undefined): number | null {
  const parts = (schedule || "").trim().split(/\s+/);
  if (parts.length !== 5 || parts[2] !== "*" || parts[3] !== "*") return null;
  if (!/^\d+$/.test(parts[0]) || !/^\d+$/.test(parts[1])) return null;
  if (parts[4] !== "*" && parts[4] !== "1-5") return null;
  const minute = Number(parts[0]);
  const hour = Number(parts[1]);
  return hour < 24 && minute < 60 ? hour * 60 + minute : null;
}

/** "07:05" for 425 minutes. */
export function clock(minutes: number): string {
  return `${String(Math.floor(minutes / 60)).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;
}

type Timed = Pick<Pipeline, "id" | "enabled" | "schedule" | "schedule_enabled">;

function timeOf(pipeline: Timed | undefined): number | null {
  if (!pipeline || !pipeline.enabled || !pipeline.schedule_enabled) return null;
  return dailyMinutes(pipeline.schedule);
}

/** Jobs that read the code Code and branches brings in. */
export const READS_CODE = ["release-notes", "feature-discovery"];

/** A short warning for each job whose daily time is not after Code and branches' time (it would read older code).
 * Only daily or weekday schedules at one time are compared; a hint never blocks anything. */
export function orderHints(pipelines: Timed[]): Record<string, string> {
  const byId = new Map(pipelines.map((pipeline) => [pipeline.id, pipeline]));
  const code = timeOf(byId.get("codebase"));
  if (code === null) return {};
  const hints: Record<string, string> = {};
  for (const id of READS_CODE) {
    const at = timeOf(byId.get(id));
    if (at === null || at > code) continue;
    hints[id] = `${at === code ? "Starts at the same time as" : "Starts before"} Code and branches (${clock(code)}), so it may read yesterday's code. Set a time after ${clock(code)}.`;
  }
  return hints;
}

