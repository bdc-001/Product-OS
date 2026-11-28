import { currentWorkspaceSlug } from "@/lib/paths";
import { CSRF_HEADERS, nativeAuth, signInUrl } from "@/lib/session";

const TTL_MS = 45_000;

type Entry = { at: number; data: unknown };

const cache = new Map<string, Entry>();
const inflight = new Map<string, Promise<unknown>>();

function cacheKey(path: string, method: string) {
  return `${method.toUpperCase()} ${path}`;
}

function cacheableGet(path: string, method: string) {
  if (method !== "GET") return false;
  if (/\/jobs\/\d+(?:\?|$)/.test(path)) return false;
  return true;
}

function shouldInvalidate(path: string, method: string) {
  if (method === "GET" || method === "HEAD") return false;
  if (/\/codebase\/branches(?:\?|$)/.test(path)) return false;
  return true;
}

export function clearHttpCache() {
  cache.clear();
  inflight.clear();
}

let scope = "";

/** Cached responses belong to one workspace; switching workspaces starts from an empty cache. */
export function setHttpScope(workspace: string) {
  if (workspace === scope) return;
  if (scope) clearHttpCache();
  scope = workspace;
}

// The repository the Codebase, PRD and Prototypes pages work on (their repository selector). Their API calls
// carry `?repository=<id>`; the API then reads that repository's index, checkout and settings.
const REPOSITORY_PAGES = /^\/api\/(?:codebase|prd|prototypes)(?:[/?]|$)/;
let repositoryChoice = 0;

function choiceKey() {
  return `pos-repository:${currentWorkspaceSlug() || ""}`;
}

export function getRepositoryChoice(): number {
  if (!repositoryChoice && typeof window !== "undefined") repositoryChoice = Number(window.localStorage.getItem(choiceKey()) || 0);
  return repositoryChoice;
}

export function setRepositoryChoice(id: number) {
  repositoryChoice = id;
  if (typeof window !== "undefined") window.localStorage.setItem(choiceKey(), String(id || ""));
  clearHttpCache();
}

/** `path` with the chosen repository, for the pages that work on one repository. */
export function withRepository(path: string): string {
  const id = getRepositoryChoice();
  if (!id || !REPOSITORY_PAGES.test(path) || /[?&]repository=/.test(path)) return path;
  return `${path}${path.includes("?") ? "&" : "?"}repository=${id}`;
}

export function peekGet<T>(path: string): T | undefined {
  const hit = cache.get(cacheKey(path, "GET"));
  return hit ? (hit.data as T) : undefined;
}

export async function httpJson<T>(raw: string, init?: RequestInit): Promise<T> {
  const path = withRepository(raw);
  const method = (init?.method || "GET").toUpperCase();
  const key = cacheKey(path, method);
  // Live dashboards and explicit retries must observe the server, not stale cache.
  if (init?.cache === "no-store") return loadJson<T>(path, init, method);
  if (cacheableGet(path, method)) {
    const hit = cache.get(key);
    if (hit && Date.now() - hit.at < TTL_MS) return hit.data as T;
    const pending = inflight.get(key);
    if (pending) return pending as Promise<T>;
    if (hit) {
      if (!inflight.has(key)) {
        const refresh = loadJson<T>(path, init, method)
          .catch(() => hit.data as T)
          .finally(() => inflight.delete(key));
        inflight.set(key, refresh);
      }
      return hit.data as T;
    }
  }
  const run = loadJson<T>(path, init, method);
  if (cacheableGet(path, method)) {
    const tracked = run.finally(() => inflight.delete(key));
    inflight.set(key, tracked);
    return tracked;
  }
  return run;
}

const AUTH_PAGES = /^\/(sign-in|sign-up|verify-email|forgot-password|reset-password|accept-invite|sso-callback)(\/|$)/;
function onAuthPage() {
  return AUTH_PAGES.test(window.location.pathname);
}

/** One refresh at a time per tab: requests that hit 401 together wait for the same refresh. */
let refreshing: Promise<boolean> | null = null;
export function refreshSession(): Promise<boolean> {
  refreshing ??= fetch("/api/auth/refresh", { method: "POST", headers: { ...CSRF_HEADERS }, credentials: "same-origin", cache: "no-store" })
    .then((r) => r.ok || r.status === 409, () => false) // 409: another tab renewed it; the cookies are new
    .finally(() => { refreshing = null; });
  return refreshing;
}

/**
 * fetch() for our API: adds the tab's workspace (`X-Workspace`) and the CSRF header, and in native mode
 * renews an expired access cookie once (then retries) or sends the person to sign in.
 */
export async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const headers: Record<string, string> = { ...(init.headers as Record<string, string> | undefined) };
  // The workspace this tab shows (`/<workspace>/...`): the API refuses a request for another one.
  const workspace = currentWorkspaceSlug();
  if (workspace && !headers["X-Workspace"]) headers["X-Workspace"] = workspace;
  Object.assign(headers, CSRF_HEADERS);
  const send = () => fetch(path, { cache: "no-store", ...init, headers, credentials: "same-origin" });
  // A request still waiting after SLOW_MS tells the shell, which says "Still working…" until it ends.
  const slow = typeof window !== "undefined" ? window.setTimeout(() => slowRequest(+1), SLOW_MS) : undefined;
  let fired = false;
  const done = () => {
    if (slow === undefined) return;
    window.clearTimeout(slow);
    if (fired) slowRequest(-1);
  };
  const slowRequest = (delta: number) => {
    if (delta > 0) fired = true;
    window.dispatchEvent(new CustomEvent(SLOW_REQUEST_EVENT, { detail: delta }));
  };
  let response: Response;
  try {
    response = await send();
  } finally {
    done();
  }
  if (response.status === 401 && nativeAuth && typeof window !== "undefined" && !onAuthPage()) {
    // The 15-minute access cookie ran out: renew it once with the refresh cookie, then retry.
    if (await refreshSession()) response = await send();
    if (response.status === 401) {
      window.location.assign(signInUrl());
      throw new Error("Sign in to continue.");
    }
  }
  return response;
}

/** A field the API refused (FastAPI's list of validation errors): its own words, never the raw list. */
export function validationMessage(errors: { msg?: string; loc?: (string | number)[] }[]): string {
  const messages = errors
    .map((e) => String(e?.msg || "").replace(/^Value error, /, "").trim())
    .filter(Boolean);
  return messages.length ? Array.from(new Set(messages)).join(" ") : "Some fields are not valid. Check them and try again.";
}

/** Requests slower than this make the shell show "Still working…" (one event +1 when slow, -1 when it ends). */
export const SLOW_MS = 8000;
export const SLOW_REQUEST_EVENT = "loop:slow-request";

/** The API refuses AI work in a workspace without AI models with this code (backend: AiNotConfigured, 409). */
export const AI_NOT_CONFIGURED = "ai_not_configured";
export const AI_NOT_CONFIGURED_EVENT = "loop:ai-not-configured";

async function loadJson<T>(path: string, init: RequestInit | undefined, method: string): Promise<T> {
  const headers: Record<string, string> = { ...(init?.headers as Record<string, string> | undefined) };
  const multipart = typeof FormData !== "undefined" && init?.body instanceof FormData;
  if (method !== "GET" && method !== "HEAD" && !multipart && !headers["Content-Type"] && !headers["content-type"]) {
    headers["Content-Type"] = "application/json";
  }
  const response = await apiFetch(path, { ...init, headers, cache: "no-store" });
  if (!response.ok) {
    const text = await response.text();
    let detail = text || response.statusText;
    let code = "";
    try {
      const parsed = JSON.parse(text);
      // A refusal may carry an object ({message, readiness} when a pipeline is not ready): show its message.
      if (parsed?.detail) detail = typeof parsed.detail === "string" ? parsed.detail : Array.isArray(parsed.detail) ? validationMessage(parsed.detail) : parsed.detail.message || JSON.stringify(parsed.detail);
      code = typeof parsed?.code === "string" ? parsed.code : "";
      if (!code && Array.isArray(parsed?.detail?.readiness?.missing) && parsed.detail.readiness.missing.includes("llm")) code = AI_NOT_CONFIGURED;
    } catch {
      if (/internal server error/i.test(text) || response.status >= 500) {
        detail = "This request could not be completed. Please retry.";
      }
    }
    if (code === AI_NOT_CONFIGURED && typeof window !== "undefined") {
      // One app-wide prompt to set up AI models (the shell shows it), whatever page asked.
      window.dispatchEvent(new CustomEvent(AI_NOT_CONFIGURED_EVENT, { detail }));
    }
    throw Object.assign(new Error(detail), { status: response.status, code });
  }
  const data = (await response.json()) as T;
  if (shouldInvalidate(path, method)) clearHttpCache();
  else if (cacheableGet(path, method)) cache.set(cacheKey(path, "GET"), { at: Date.now(), data });
  return data;
}
