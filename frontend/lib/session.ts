/**
 * How people sign in: `native` (our own sign-in: email + password, Google and Microsoft through authn;
 * AC-4587) or `local` (a laptop: one user, no sign-in). Set at build time with NEXT_PUBLIC_AUTH_MODE, the
 * same value as the API's AUTH_MODE.
 */
export const authMode: "native" | "local" = process.env.NEXT_PUBLIC_AUTH_MODE === "native" ? "native" : "local";
export const nativeAuth = authMode === "native";

/** The internal (operator) workspace's address: its members may open any workspace (support access). */
export const INTERNAL_SLUG = (process.env.NEXT_PUBLIC_INTERNAL_WORKSPACE_SLUG || "internal").toLowerCase();

/** Local mode keeps the chosen workspace in this cookie; the API proxy forwards it as `X-Workspace`. */
export const WORKSPACE_COOKIE = "pos_workspace";

/** Native mode: our session cookies (httpOnly, set by the API) and the entered workspace's address. */
export const ACCESS_COOKIE = "pos_access";
export const REFRESH_COOKIE = "pos_refresh";
export const WORKSPACE_HINT_COOKIE = "pos_ws";
/** Cookies the web proxy passes to the API (no other cookie of this site reaches it). */
export const API_COOKIES = new Set([ACCESS_COOKIE, REFRESH_COOKIE, "pos_sso"]);

/** Sent on every API request: a cross-site form cannot add it (CSRF). The API refuses changes without it. */
export const CSRF_HEADERS = { "X-Requested-With": "productos" } as const;

/** The workspace the page shows (AC-4628). The web proxy uses it, after the page's X-Workspace header and the
 * Referer, for requests the API client does not make: output files in <img>, <iframe> and <video>, and links
 * opened in a new tab. It only says which workspace a request is for; the API still decides access. */
export const VIEW_COOKIE = "pos_view";

export function setViewCookie(slug: string) {
  document.cookie = `${VIEW_COOKIE}=${encodeURIComponent(slug)}; path=/; samesite=lax`;
}

export function setWorkspaceCookie(slug: string) {
  const maxAge = 60 * 60 * 24 * 365;
  document.cookie = `${WORKSPACE_COOKIE}=${encodeURIComponent(slug)}; path=/; max-age=${maxAge}; samesite=lax`;
}

export function signInUrl(): string {
  const back = typeof window === "undefined" ? "/" : window.location.pathname + window.location.search;
  return `/sign-in?redirect_url=${encodeURIComponent(back)}`;
}

/** Only same-site page paths may follow a sign-in step. Browsers drop tabs and line breaks and read a backslash as
 * "/" in URLs ("/\t/evil.com" opens evil.com), so any control character, space or backslash is refused, and
 * the result must still resolve to this site. */
export function safeNext(next: string | null | undefined): string {
  if (!next || !next.startsWith("/") || next.startsWith("//") || /[\u0000-\u0020\u007f\\]/.test(next)) return "";
  try {
    const base = "https://same-site.invalid";
    return new URL(next, base).origin === base ? next : "";
  } catch {
    return "";
  }
}
