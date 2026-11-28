import { httpJson } from "./http";

/** A Market watch topic (AC-4640): plain words, never regular expressions. */
export type MarketTopic = { label: string; core: boolean; weight: number; words: string[]; core_with: string[] };

export type MarketSettings = {
  focus: string;
  topics: MarketTopic[];
  /** What a workspace without topics is scored against (its product profile). */
  profile_topics: MarketTopic[];
  ambiguous_names: string[];
  news_terms: string[];
  news_region: string;
  /** The region used when `news_region` is empty (from the workspace time zone). */
  timezone_region: string;
  limits: { topics: number; words: number };
  can_edit: boolean;
};

export type MarketSettingsBody = Pick<MarketSettings, "focus" | "topics" | "ambiguous_names" | "news_terms" | "news_region">;

export const marketWatchApi = {
  settings: () => httpJson<MarketSettings>("/api/competitors/settings", { cache: "no-store" }),
  save: (body: MarketSettingsBody) =>
    httpJson<MarketSettings>("/api/competitors/settings", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
};
