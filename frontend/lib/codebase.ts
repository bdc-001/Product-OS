import { clearHttpCache, httpJson } from "./http";

/** Codebase questions (`/api/codebase/home|questions|indexes`) and their setup in Settings → Repositories. */

export type IndexStatus = "queued" | "indexing" | "ready" | "failed";

export type CodeIndex = {
  id: number;
  repository_id: number;
  branch: string;
  /** Re-indexed whenever the branch moves (set in Settings); the product branch always is. */
  keep_fresh: boolean;
  product: boolean;
  status: IndexStatus;
  step: string;
  sha: string;
  file_count: number;
  module_count: number;
  /** On a failed index the reason; on a ready one a warning (e.g. the remote could not be reached). */
  error: string;
  indexed_at: string | null;
  updated_at: string | null;
};

export type CodeProject = { id: number; repository_id: number; name: string; path: string; description: string; position: number };

export type CodeRepository = {
  id: number;
  name: string;
  product_branch: string;
  last_fetch_status: string;
  projects: CodeProject[];
  indexes: CodeIndex[];
};

export type CodebaseHome = { repositories: CodeRepository[]; can_index: boolean; can_setup: boolean; answers_ready: boolean };

export type CodeSource = { path: string; note: string };

export type CodeQuestion = {
  id: number;
  question: string;
  answer: string;
  branch: string;
  commit_sha: string;
  repository_id: number | null;
  repository: string;
  project_id: number | null;
  project: string;
  parent_id: number | null;
  llm_used: boolean;
  feedback: "" | "up" | "down";
  steps: string[];
  where: string[];
  limits: string;
  follow_ups: string[];
  sources: CodeSource[];
  created_by_user_id: number | null;
  created_at: string | null;
};

export type AskSetup = { repository_id: number; product_branch: string; projects: CodeProject[]; indexes: CodeIndex[] };

const json = (body: unknown) => ({ body: JSON.stringify(body), headers: { "Content-Type": "application/json" } });

export const codebaseApi = {
  home: () => httpJson<CodebaseHome>("/api/codebase/home", { cache: "no-store" }),
  ask: (body: { question: string; repository_id: number; branch?: string; project_id?: number | null; parent_id?: number | null }) =>
    httpJson<CodeQuestion>("/api/codebase/questions", { method: "POST", ...json(body) }),
  questions: (offset: number, limit: number, repositoryId: number | null, mine: boolean) => {
    const params = new URLSearchParams({ offset: String(offset), limit: String(limit), mine: mine ? "true" : "false" });
    if (repositoryId) params.set("repository_id", String(repositoryId));
    return httpJson<{ questions: CodeQuestion[]; next_offset: number | null }>(`/api/codebase/questions?${params}`, { cache: "no-store" });
  },
  thread: (id: number) => httpJson<{ thread: CodeQuestion[] }>(`/api/codebase/questions/${id}`, { cache: "no-store" }),
  feedback: (id: number, value: "" | "up" | "down") =>
    httpJson<{ id: number; feedback: string }>(`/api/codebase/questions/${id}/feedback`, { method: "POST", ...json({ value }) }),
  indexBranch: (repositoryId: number, branch: string) =>
    httpJson<CodeIndex>("/api/codebase/indexes", { method: "POST", ...json({ repository_id: repositoryId, branch }) }),
  index: (id: number) => httpJson<CodeIndex>(`/api/codebase/indexes/${id}`, { cache: "no-store" }),

  // Settings → Repositories (repos.manage)
  setup: (repositoryId: number) => httpJson<AskSetup>(`/api/repositories/${repositoryId}/ask-setup`, { cache: "no-store" }),
  folders: (repositoryId: number) => httpJson<{ folders: { name: string; files: number }[] }>(`/api/repositories/${repositoryId}/folders`, { cache: "no-store" }),
  addProject: async (repositoryId: number, body: { name: string; path: string; description?: string }) => {
    const out = await httpJson<AskSetup>(`/api/repositories/${repositoryId}/projects`, { method: "POST", ...json(body) });
    clearHttpCache();
    return out;
  },
  editProject: async (repositoryId: number, projectId: number, body: Partial<{ name: string; path: string; description: string; position: number }>) => {
    const out = await httpJson<AskSetup>(`/api/repositories/${repositoryId}/projects/${projectId}`, { method: "PATCH", ...json(body) });
    clearHttpCache();
    return out;
  },
  deleteProject: async (repositoryId: number, projectId: number) => {
    const out = await httpJson<AskSetup>(`/api/repositories/${repositoryId}/projects/${projectId}`, { method: "DELETE" });
    clearHttpCache();
    return out;
  },
  keepBranch: (repositoryId: number, branch: string, keepFresh = true) =>
    httpJson<AskSetup>(`/api/repositories/${repositoryId}/indexes`, { method: "POST", ...json({ branch, keep_fresh: keepFresh }) }),
  setKeepFresh: (repositoryId: number, indexId: number, keepFresh: boolean) =>
    httpJson<AskSetup>(`/api/repositories/${repositoryId}/indexes/${indexId}`, { method: "PATCH", ...json({ keep_fresh: keepFresh }) }),
  reindex: (repositoryId: number, indexId: number) =>
    httpJson<AskSetup>(`/api/repositories/${repositoryId}/indexes/${indexId}/reindex`, { method: "POST" }),
  removeIndex: (repositoryId: number, indexId: number) =>
    httpJson<AskSetup>(`/api/repositories/${repositoryId}/indexes/${indexId}`, { method: "DELETE" }),
};

/** "Ready", "Indexing · Reading every file", … for one branch's index. */
export function indexLabel(index: CodeIndex | undefined | null): string {
  if (!index) return "Not indexed";
  if (index.status === "ready") return "Ready";
  if (index.status === "failed") return "Index failed";
  if (index.status === "indexing") return index.step ? `Indexing · ${index.step}` : "Indexing";
  return "Waiting to index";
}
