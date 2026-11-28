import { httpJson } from "./http";
import type { BackgroundJob } from "./api";

/** One product area of the Launches table (AC-4640). Miscellaneous is never a row: the app adds it last. */
export type LaunchArea = { id?: number; name: string; covers: string };

export type LaunchAreas = {
  areas: LaunchArea[];
  /** seed, generated or person (the latest edit wins); "" without areas. */
  source: "" | "seed" | "generated" | "person";
  fallback: string;
  limits: { min: number; max: number };
  active_run: BackgroundJob | null;
  can_edit: boolean;
};

const json = (body: unknown): RequestInit => ({ headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export const launchAreasApi = {
  get: () => httpJson<LaunchAreas>("/api/workspace/launch-areas", { cache: "no-store" }),
  save: (areas: LaunchArea[]) => httpJson<LaunchAreas>("/api/workspace/launch-areas", { method: "PUT", ...json({ areas }) }),
  regenerate: () => httpJson<LaunchAreas>("/api/workspace/launch-areas/regenerate", { method: "POST" }),
};
