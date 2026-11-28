import { httpJson } from "./http";

/** One part of Loop's built-in PMM prompt, as this workspace's PMM reads it (read only). */
export type BuiltInSection = { id: string; title: string; text: string };
/** How strict the PMM is when it decides whether a change is worth marketing. */
export type PolicyBar = { id: "strict" | "balanced" | "broad"; label: string; rule: string };
export type BuiltInPolicy = { sections: BuiltInSection[]; bars: PolicyBar[]; default_bar: PolicyBar["id"] };

export const marketingPolicyApi = {
  builtIn: () => httpJson<BuiltInPolicy>("/api/workspace/marketing-policy/built-in", { cache: "no-store" }),
};
