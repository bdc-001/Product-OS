import type { NextRequest } from "next/server";
import { API_COOKIES, VIEW_COOKIE, WORKSPACE_COOKIE, nativeAuth } from "@/lib/session";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";
export const maxDuration = 300;

const BACKEND = (process.env.BACKEND_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");

// Hop-by-hop headers, plus ones the runtime recomputes (fetch already decoded gzip bodies).
const DROP_REQUEST = new Set(["host", "connection", "keep-alive", "transfer-encoding", "te", "trailer", "upgrade", "proxy-authorization", "content-length", "cookie", "authorization", "x-workspace", "x-expected-workspace"]);
const DROP_RESPONSE = new Set(["connection", "keep-alive", "transfer-encoding", "te", "trailer", "upgrade", "content-encoding", "content-length"]);

type Context = { params: Promise<{ path: string[] }> };

/** Native mode: only our session cookies reach the API (never other cookies of this site). */
function apiCookies(request: NextRequest): string {
  if (!nativeAuth) return "";
  return request.cookies.getAll().filter((c) => API_COOKIES.has(c.name)).map((c) => `${c.name}=${c.value}`).join("; ");
}

/** `/workspace/<slug>/...` of a same-site Referer, else "". */
function refererWorkspace(request: NextRequest): string {
  const referer = request.headers.get("referer") || "";
  try {
    const url = new URL(referer);
    if (url.host !== (request.headers.get("host") || request.nextUrl.host)) return "";
    const match = url.pathname.match(/^\/workspace\/([a-z0-9][a-z0-9-]{0,79})(?:\/|$)/);
    return match ? match[1] : "";
  } catch {
    return "";
  }
}

function relativeLocation(location: string): string {
  if (location.startsWith(BACKEND)) return location.slice(BACKEND.length) || "/";
  return location;
}

async function forward(request: NextRequest, { params }: Context): Promise<Response> {
  const { path } = await params;
  const target = `${BACKEND}/api/${path.map(encodeURIComponent).join("/")}${request.nextUrl.search}`;
  const headers = new Headers();
  request.headers.forEach((value, key) => {
    if (!DROP_REQUEST.has(key.toLowerCase())) headers.set(key, value);
  });
  headers.set("x-forwarded-host", request.headers.get("host") || request.nextUrl.host);
  headers.set("x-forwarded-proto", request.nextUrl.protocol.replace(":", ""));
  // The workspace in the page's URL (sent by the UI): the API only uses it to refuse a request that would
  // land in another workspace than the tab shows (the session's workspace is shared by all tabs).
  // AC-4628: requests the API client does not make (output files in <img>/<iframe>/<video>, new tabs) carry no
  // X-Workspace; take the workspace from the page that asked (Referer), else from the viewed-workspace cookie.
  const pageWorkspace = (request.headers.get("x-workspace") || refererWorkspace(request) || (nativeAuth ? request.cookies.get(VIEW_COOKIE)?.value : "") || "").trim().toLowerCase();
  if (/^[a-z0-9][a-z0-9-]{0,79}$/.test(pageWorkspace)) headers.set("x-expected-workspace", pageWorkspace);
  const cookies = apiCookies(request);
  if (cookies) headers.set("cookie", cookies);
  if (!nativeAuth) {
    // Local mode has no sign-in: the page's workspace (else the last one chosen) selects it.
    const workspace = pageWorkspace || request.cookies.get(WORKSPACE_COOKIE)?.value;
    if (workspace) headers.set("x-workspace", workspace);
  }

  const method = request.method.toUpperCase();
  const hasBody = method !== "GET" && method !== "HEAD";
  let upstream: Response;
  try {
    upstream = await fetch(target, {
      method,
      headers,
      body: hasBody ? request.body : undefined,
      redirect: "manual",
      cache: "no-store",
      signal: request.signal,
      ...(hasBody ? { duplex: "half" } : {}),
    } as RequestInit);
  } catch (error) {
    if (request.signal.aborted) return new Response(null, { status: 499 });
    const reason = error instanceof Error ? error.message : String(error);
    return Response.json({ detail: `The API is not reachable (${reason}).` }, { status: 502 });
  }

  const out = new Headers();
  upstream.headers.forEach((value, key) => {
    const name = key.toLowerCase();
    if (DROP_RESPONSE.has(name) || name === "set-cookie") return;
    out.append(key, name === "location" ? relativeLocation(value) : value);
  });
  // Each Set-Cookie on its own (sign-in sets several; joined with commas they would break).
  for (const cookie of upstream.headers.getSetCookie()) out.append("set-cookie", cookie);
  return new Response(method === "HEAD" ? null : upstream.body, { status: upstream.status, statusText: upstream.statusText, headers: out });
}

export const GET = forward;
export const HEAD = forward;
export const POST = forward;
export const PUT = forward;
export const PATCH = forward;
export const DELETE = forward;
export const OPTIONS = forward;
